"""The conversation registry: what the user sees as tabs, kept honest.

One entry per conversation, keyed by the harness-chosen key, with every
other id the harness ever presented for it as an alias - so a rotated
session id, a resumed session or a subagent's tool call all land on the
same tab instead of conjuring a new one. Liveness is derived from
lifecycle events and the listener lease, not from guessing at heartbeats;
the heuristic survives only for harnesses that declare it.

The registry knows nothing about HTTP, speech or the dashboard. The daemon
feeds it `Interpretation`s from a harness adapter and asks it questions.
"""

from __future__ import annotations

import functools
import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from noisy_studio.harness.base import Capabilities, Observation
from noisy_studio.harness import hook_runtime
from noisy_studio.harness.agent_provider import AgentProviders
from noisy_studio.harness.provider import provider_name
from noisy_studio.harness.hook_runtime import Listener
from noisy_studio.listener.conversation_labels import (
    UNNAMED_CONVERSATION,
    conversation_label,
    conversation_title,
)
from noisy_studio.listener.identity import canonical_identity

__all__ = ["Conversation", "ConversationRegistry", "Listener", "Status"]

Status = Literal["live", "idle", "deaf", "ended", "unknown"]

# For harnesses with heuristic liveness only: activity newer than this
# means the agent is mid-turn even though no turn event told us so.
HEURISTIC_LIVE_SECONDS = 180.0
MAX_REPOS = 12  # repositories kept per conversation; the oldest goes first


@dataclass
class Conversation:
    key: str
    harness: str
    created_at: float
    position: int
    title: str = ""
    short_id: str = ""
    aliases: list[str] = field(default_factory=list)
    last_event_at: float = 0.0
    last_event_kind: str = ""
    last_activity: str = ""
    turn_open: bool = False
    ended: bool = False
    hidden: bool = False
    participants: dict[str, float] = field(default_factory=dict)
    listener: Listener | None = None
    deaf_reason: str = ""
    cwd: str = ""  # the directory it is in now (follows the session's cd)
    start_cwd: str = ""  # where it started: its project is resolved from here
    project: str = ""  # resolved once from start_cwd, then kept (see workspace.py)
    repos: list[dict] = field(default_factory=list)  # [{"name", "root"}], first seen first

    # What a tab is called before its session has any name of its own. A
    # tab never shows an id or a path (Krzysztof, 2026-09-13): the newest
    # real name wins, and until one exists this neutral text stands in.
    UNNAMED = UNNAMED_CONVERSATION

    def label(self) -> str:
        return conversation_label(self.title, self.key, self.short_id, *self.aliases)

    def addressee(self) -> str:
        """The label a delivered message names as its addressee (#40); "" while unnamed."""
        label = self.label()
        return "" if label == self.UNNAMED else label


def _locked(method):
    """Run a registry method under the registry lock (see ConversationRegistry)."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return wrapper


class ConversationRegistry:
    def __init__(
        self,
        clock: Callable[[], float] = time.time,
        path: Path | None = None,
    ) -> None:
        self._clock = clock
        self._path = path
        # Hook, HTTP, hotkey and saver threads all change the registry. Every
        # change and every save runs under this lock, so a save never copies
        # a row mid-change and two saves never write the same .tmp at once (a
        # torn file loads as empty: every order, key and snooze gone). Readers
        # take copies instead, and nothing that calls out - provider
        # readiness, status - runs under it, so it cannot deadlock.
        self._lock = threading.RLock()
        self.providers = AgentProviders(self)
        self._readiness = {}
        self._by_key: dict[str, Conversation] = {}
        self._alias: dict[str, str] = {}
        self._capabilities: dict[str, Capabilities] = {}
        self._usage_providers: dict[str, str] = {}
        # Per-conversation talk keys: conversation key -> canonical chord.
        # Kept beside the rows, not on Conversation, for the same rollback
        # reason as usage providers: an older daemon rejects a row with a
        # field it does not know and would drop the whole conversation.
        self._talk_keys: dict[str, str] = {}
        # Ended conversations the user restored from Settled: they stay in
        # their project as ended rows instead of folding away. Beside the
        # rows for the same rollback reason as talk keys.
        self._kept: set[str] = set()
        # Settled conversations that come back by themselves: key -> epoch s.
        self._snoozed: dict[str, float] = {}
        if path is not None:
            self._load()
            self.providers.restore_connections()

    # -- identity -----------------------------------------------------

    @_locked
    def set_usage_provider(self, key: str, provider: str | None) -> None:
        # Presentation metadata must never reclassify a conversation's delivery
        # transport or lifecycle. Kept outside row data for rollback compatibility.
        if key in self._by_key and provider in ("claude", "codex", "grok"):
            self._usage_providers[key] = provider
            self._save()

    def resolve(self, presented: str) -> str | None:
        """The conversation key an id refers to, or None if unknown."""
        if not presented:
            return None
        if presented in self._by_key:
            return presented
        return self._alias.get(presented)

    def get(self, key: str) -> Conversation | None:
        return self._by_key.get(key)

    def keys(self) -> list[str]:
        return [c.key for c in sorted(self._by_key.values(), key=lambda c: c.position)]

    def visible_keys(self) -> list[str]:
        return [k for k in self.keys() if not self._by_key[k].hidden]

    # -- events -------------------------------------------------------

    def observe(self, provider, observation: Observation) -> Conversation:
        """Apply provider-normalized events without any host protocol fields."""
        self._readiness[provider.name] = provider.availability
        return self.apply(provider.name, observation, provider.capabilities)

    @_locked
    def apply(
        self, harness: str, result: Observation, capabilities: Capabilities
    ) -> Conversation:
        now = self._clock()
        harness = provider_name(harness)
        self._capabilities[harness] = capabilities
        conversation = self._by_key.get(result.conversation)
        if conversation is None:
            conversation = Conversation(
                key=result.conversation,
                harness=harness,
                created_at=now,
                position=self._next_position(),
                short_id=result.short_id,
            )
            self._by_key[conversation.key] = conversation
        conversation.harness = harness
        if result.short_id and not conversation.short_id:
            conversation.short_id = result.short_id
        if result.cwd:
            conversation.cwd = result.cwd
            if not conversation.start_cwd:
                conversation.start_cwd = result.cwd
        for event in result.events:
            for alias in event.aliases:
                if alias and alias != conversation.key:
                    self._alias[alias] = conversation.key
                    if alias not in conversation.aliases:
                        conversation.aliases.append(alias)
            conversation.last_event_at = now
            conversation.last_event_kind = event.kind
            if event.kind == "session_started":
                conversation.ended = False
                conversation.hidden = False
                self._kept.discard(conversation.key)
                self._snoozed.pop(conversation.key, None)
                if title := conversation_title(event.title, conversation.key, conversation.short_id, *conversation.aliases):
                    conversation.title = title
            elif event.kind == "session_ended":
                conversation.ended = True
                conversation.turn_open = False
                conversation.listener = None
            elif event.kind == "turn_started":
                conversation.turn_open = True
                conversation.ended = False
                self._kept.discard(conversation.key)
                conversation.hidden = False  # the user is talking there again
                self._snoozed.pop(conversation.key, None)
            elif event.kind == "turn_ended":
                conversation.turn_open = False
            elif event.kind == "activity":
                conversation.last_activity = event.detail
                if event.participant:
                    conversation.participants[event.participant] = now
            elif event.kind == "title_changed":
                if title := conversation_title(event.title, conversation.key, conversation.short_id, *conversation.aliases):
                    conversation.title = title
            elif event.kind == "participant_started" and event.participant:
                conversation.participants[event.participant] = now
            elif event.kind == "participant_ended" and event.participant:
                conversation.participants.pop(event.participant, None)
        self._save()
        return conversation

    @_locked
    def adopt(
        self, key: str, title: str = "", harness: str = "legacy", unhide: bool = True
    ) -> Conversation:
        """Register a conversation that arrived outside the harness contract
        (the legacy /register endpoint used by old hook scripts), so it is
        persisted like any other and survives a daemon restart. A real title
        updates the name; a fallback label (the key or its prefix) does not."""
        conversation = self._by_key.get(key)
        if conversation is None:
            conversation = Conversation(
                key=key, harness=harness, created_at=self._clock(),
                position=self._next_position(), short_id=key[:8],
            )
            self._by_key[conversation.key] = conversation
        title = conversation_title(title, conversation.key, conversation.short_id, *conversation.aliases)
        if title and title != key and title != key[:8]:
            conversation.title = title
        if unhide:
            conversation.hidden = False
        conversation.last_event_at = self._clock()
        self._save()
        return conversation

    # -- listener lease -----------------------------------------------

    @_locked
    def listener_started(
        self, key: str, listener_id: str | None = None, window: float | None = None
    ) -> str:
        """A new listener takes over; whoever listened before is stale.

        `window` overrides the harness default lease (a hook may shorten it)."""
        conversation = self._require(key)
        capabilities = self._capabilities.get(conversation.harness)
        identifier = hook_runtime.start(conversation, capabilities, self._clock(), listener_id, window)
        self._save()
        return identifier

    def listener_alive(self, key: str, listener_id: str) -> bool:
        return hook_runtime.alive(self._by_key.get(key), listener_id, self._clock())

    @_locked
    def listener_stopped(self, key: str, listener_id: str, reason: str = "") -> None:
        conversation = self._by_key.get(key)
        if conversation is None or conversation.listener is None:
            return
        if conversation.listener.id == listener_id:
            conversation.listener = None
            conversation.deaf_reason = reason
            self._save()

    # -- status -------------------------------------------------------

    def status(self, key: str) -> Status:
        conversation = self._by_key.get(key)
        if conversation is None:
            return "unknown"
        if conversation.ended:
            return "ended"
        now = self._clock()
        if conversation.turn_open:
            return "live"
        capabilities = self._capabilities.get(conversation.harness)
        if capabilities and capabilities.liveness == "heuristic":
            if conversation.last_activity and now - conversation.last_event_at <= HEURISTIC_LIVE_SECONDS:
                return "live"
        readiness = self.availability(key)
        return "idle" if readiness.ready else "deaf"

    def availability(self, key: str):
        conversation = self._by_key.get(key)
        if conversation and conversation.harness in self._readiness:
            return self._readiness[conversation.harness](key)
        capabilities = self._capabilities.get(conversation.harness) if conversation else None
        return hook_runtime.availability(conversation, capabilities, self._clock())

    def deaf_reason(self, key: str) -> str:
        conversation = self._by_key.get(key)
        if conversation is None:
            return ""
        if self.status(key) != "deaf":
            return ""
        return self.availability(key).reason or conversation.deaf_reason or "not available"

    # -- order and visibility ----------------------------------------

    @_locked
    def reorder(self, keys: list[str]) -> None:
        """User-chosen order for the given keys; others keep relative order after them."""
        known = [k for k in keys if k in self._by_key]
        rest = [k for k in self.keys() if k not in known]
        for position, key in enumerate(known + rest):
            self._by_key[key].position = position
        self._save()

    @_locked
    def hide(self, key: str) -> bool:
        conversation = self._by_key.get(key)
        if conversation is None:
            return False
        conversation.hidden = True
        self._kept.discard(key)
        self._save()
        return True

    @_locked
    def unhide(self, key: str) -> bool:
        conversation = self._by_key.get(key)
        if conversation is None:
            return False
        conversation.hidden = False
        conversation.position = self._next_position()
        self._snoozed.pop(key, None)  # back early: the snooze has done its job
        self._save()
        return True

    def settled_keys(self) -> list[str]:
        """Hidden (settled) conversations, most recently active first."""
        hidden = [c for c in list(self._by_key.values()) if c.hidden]
        return [c.key for c in sorted(hidden, key=lambda c: c.last_event_at, reverse=True)]

    @_locked
    def keep_in_project(self, key: str) -> None:
        """The user restored this conversation: if its session has ended it
        stays in its project as an ended row, until the session starts again
        (then it folds normally when it next ends) or the user settles it."""
        conversation = self._require(key)
        if conversation.ended:
            self._kept.add(key)
            self._save()

    def kept_in_project(self, key: str) -> bool:
        return key in self._kept

    # -- snooze -------------------------------------------------------

    @_locked
    def snooze(self, key: str, until: float | None) -> None:
        """Wake a settled conversation at `until` (epoch s); None cancels.
        Hiding it is the caller's job; any way back clears the snooze."""
        self._require(key)
        if until is None:
            self._snoozed.pop(key, None)
        else:
            self._snoozed[key] = until
        self._save()

    def snoozed_until(self, key: str) -> float | None:
        return self._snoozed.get(key)

    def due_snoozes(self, now: float | None = None) -> list[str]:
        """Snoozed conversations whose wake time has come."""
        now = self._clock() if now is None else now
        return [key for key, until in list(self._snoozed.items()) if until <= now]

    # -- talk keys ----------------------------------------------------

    def talk_keys(self) -> dict[str, str]:
        """conversation key -> the chord that hands it the mic."""
        return dict(self._talk_keys)

    def talk_key(self, key: str) -> str:
        return self._talk_keys.get(key, "")

    # -- where it works (resolved by workspace.PlaceTracker) -------------

    @_locked
    def set_project(self, key: str, name: str) -> None:
        """Name its project, once: a project, once known, is kept."""
        conversation = self._by_key.get(key)
        if conversation is None or conversation.project or not name:
            return
        conversation.project = name
        self._save()

    @_locked
    def add_repo(self, key: str, name: str, root: str) -> None:
        """Remember a repository (one worktree) it entered; already known: no-op."""
        conversation = self._by_key.get(key)
        if conversation is None or any(repo["root"] == root for repo in conversation.repos):
            return
        conversation.repos.append({"name": name, "root": root})
        del conversation.repos[:-MAX_REPOS]
        self._save()

    @_locked
    def set_talk_key(self, key: str, chord: str) -> str | None:
        """Give a known conversation its own talk key ("" clears it).

        A chord belongs to one conversation at most: assigning one that
        another conversation holds MOVES it here. Returns the conversation
        that lost the chord, if any. Validation against the other hotkeys
        is the caller's job; the registry only keeps chords unique."""
        self._require(key)
        lost = None
        if chord:
            lost = next((k for k, c in self._talk_keys.items() if c == chord and k != key), None)
            if lost is not None:
                del self._talk_keys[lost]
            self._talk_keys[key] = chord
        else:
            self._talk_keys.pop(key, None)
        self._save()
        return lost

    # -- snapshot -----------------------------------------------------

    def snapshot(self) -> dict:
        """Dashboard shape: everything a tab needs, keyed by conversation."""
        out = {}
        for key in self.keys():
            c = self._by_key[key]
            out[key] = {
                "label": c.label(),
                "title": conversation_title(c.title),
                "short_id": c.short_id,
                "harness": c.harness,
                "usage_provider": self._usage_providers.get(key),
                "status": self.status(key),
                "deaf_reason": self.deaf_reason(key),
                "position": c.position,
                "hidden": c.hidden,
                "aliases": list(c.aliases),
                "participants": sorted(c.participants),
                "last_activity": c.last_activity,
                "last_event_at": c.last_event_at,
                "created_at": c.created_at,
                "listening_until": c.listener.expires_at if c.listener else None,
                "talk_key": self._talk_keys.get(key),
            }
        return out

    # -- internals ----------------------------------------------------

    def _require(self, key: str) -> Conversation:
        conversation = self._by_key.get(key)
        if conversation is None:
            raise KeyError(f"unknown conversation {key!r}")
        return conversation

    def _next_position(self) -> int:
        return max((c.position for c in self._by_key.values()), default=-1) + 1

    @_locked
    def _save(self) -> None:
        if self._path is None:
            return
        data = {
            "conversations": [
                {**asdict(c), "listener": None} for c in self._by_key.values()
            ],
            "usage_providers": dict(self._usage_providers),
            "talk_keys": dict(self._talk_keys),
            "kept": sorted(self._kept),
            "snoozed_until": dict(self._snoozed),
            "capabilities": {name: asdict(caps) for name, caps in self._capabilities.items()},
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data))
            tmp.replace(self._path)
        except OSError:
            pass

    def _load(self) -> None:
        try:
            data = json.loads(self._path.read_text())  # type: ignore[union-attr]
        except (OSError, ValueError):
            return
        for row in data.get("conversations", []):
            row = dict(row)
            row.pop("listener", None)
            try:
                conversation = Conversation(**row)
            except TypeError:
                continue
            conversation.harness = provider_name(conversation.harness)
            conversation.title = conversation_title(conversation.title, conversation.key, conversation.short_id, *conversation.aliases)
            # A listener from a previous daemon life is gone with it: the
            # tab starts deaf until its session's next hook says otherwise.
            conversation.deaf_reason = "daemon restarted"
            # Saved before the start was kept: its directory is the best guess.
            if conversation.cwd and not conversation.start_cwd:
                conversation.start_cwd = conversation.cwd
            conversation.turn_open = False
            # Fold a path-keyed tab onto its session id (#107). Saved before
            # the adapter was fixed, such a tab has no title of its own, so
            # its key IS its label - which put an absolute path on screen
            # during a stream. The path stays as an alias so hooks that
            # still send it keep finding the same tab.
            identity = canonical_identity(conversation.key)
            if identity != conversation.key:
                if conversation.key not in conversation.aliases:
                    conversation.aliases.append(conversation.key)
                conversation.key = identity
            existing = self._by_key.get(conversation.key)
            if existing is not None:
                # Same session under both spellings: keep the one already
                # restored and inherit the twin's aliases rather than
                # letting one silently replace the other.
                for alias in conversation.aliases:
                    if alias not in existing.aliases:
                        existing.aliases.append(alias)
                    self._alias[alias] = existing.key
                continue
            self._by_key[conversation.key] = conversation
            for alias in conversation.aliases:
                self._alias[alias] = conversation.key
        self._usage_providers = {
            key: provider for key, provider in data.get("usage_providers", {}).items()
            if key in self._by_key and provider in ("claude", "codex", "grok")
        } if isinstance(data.get("usage_providers", {}), dict) else {}
        self._talk_keys = self._restored_talk_keys(data.get("talk_keys"))
        kept = data.get("kept")
        self._kept = {key for key in (self.resolve(str(k)) for k in (kept if isinstance(kept, list) else [])) if key}
        self._snoozed = self._restored_snoozes(data.get("snoozed_until"))
        for name, caps in data.get("capabilities", {}).items():
            try:
                self._capabilities[provider_name(name)] = Capabilities(**caps)
            except TypeError:
                continue

    def _restored_snoozes(self, saved: object) -> dict[str, float]:
        """Saved wake times, re-pointed through the alias table; a malformed
        one, or one whose conversation is gone, is dropped."""
        if not isinstance(saved, dict):
            return {}
        restored: dict[str, float] = {}
        for presented, until in saved.items():
            key = self.resolve(str(presented))
            if key is not None and isinstance(until, (int, float)) and not isinstance(until, bool):
                restored[key] = float(until)
        return restored

    def _restored_talk_keys(self, saved: object) -> dict[str, str]:
        """Saved talk keys, re-pointed through the alias table: a key folded
        onto its canonical identity at load keeps its chord. A chord whose
        conversation is gone is dropped; a duplicate keeps its first owner."""
        if not isinstance(saved, dict):
            return {}
        restored: dict[str, str] = {}
        for presented, chord in saved.items():
            key = self.resolve(str(presented))
            if key is None or not isinstance(chord, str) or not chord:
                continue
            if key in restored or chord in restored.values():
                continue
            restored[key] = chord
        return restored
