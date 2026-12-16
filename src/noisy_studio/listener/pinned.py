"""Pinned conversations: the ones you hear in Pinned mode, beside the mic's.

The pins are a list kept through mode changes and daemon restarts (saved with
the other preferences). They are heard only while Pinned mode is on; Focus and
ADHD keep them, unused. A pin may name a conversation that has not registered
yet: after a restart the sessions return one by one. Settling or snoozing a
conversation takes its pin off, as it takes its mute off (dismiss_agent).
"""

import threading
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from noisy_studio.listener.state import ListenerState

NOT_PINNED = "not pinned"
KEEP_PLACE = object()  # a pin that says nothing about its place
MUTED_REFUSAL = "A muted conversation cannot be pinned. Unmute it first."
STORAGE_FAILURE = "Could not save the pinned conversations. Check storage and retry."


class PinnedSet:
    """The pins, oldest first. One immutable tuple swapped whole, so the mute
    rule reads it without a lock. Writers go through `apply`, which holds a
    small lock of its own: two changes at once never lose one."""

    def __init__(self) -> None:
        self._names: tuple[str, ...] = ()
        self._write = threading.Lock()

    def __contains__(self, name: object) -> bool:
        return name in self._names

    def snapshot(self) -> list[str]:
        return list(self._names)

    def changed(self, name: str, pinned: bool, before: object = KEEP_PLACE) -> list[str]:
        """The list after pinning or unpinning `name`, without applying it.
        `before` puts it in front of that pin, or last when there is no such
        pin (None); left out, a new pin goes last and an old one stays put."""
        others = [kept for kept in self._names if kept != name]
        if not pinned:
            return others
        if before is KEEP_PLACE and name in self._names:
            return [*self._names]
        at = others.index(before) if before in others else len(others)
        return [*others[:at], name, *others[at:]]

    def apply(self, name: str, pinned: bool, before: object = KEEP_PLACE) -> list[str]:
        """Pin, move or unpin one conversation: read, change and swap as one step."""
        with self._write:
            self._names = tuple(self.changed(name, pinned, before))
            return list(self._names)

    def replace(self, names: object) -> None:
        if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
            raise ValueError("pinned_agents must be a list of conversation names")
        with self._write:
            self._names = tuple(dict.fromkeys(names))


def set_pinned(state: "ListenerState", name: str, pinned: bool, before: object = KEEP_PLACE) -> list[str]:
    """Pin or unpin in memory. Unpinning the conversation on the speakers
    while Pinned mode is on cuts its clip, which parks as unheard - the same
    as leaving it in Focus."""
    names = state.pins.apply(name, pinned, before)
    if not pinned and state.agent_mute_reason(name) == NOT_PINNED and state.interrupt_playing_as_unheard(NOT_PINNED, agent=name):
        state.stop_playback()
    return names


def pin_agent(state: "ListenerState", settings_file: Path, body: object) -> tuple[dict, int]:
    """POST /pin-agent {agent, pinned, before}. Idempotent; saved before it
    applies. `pinned` is a JSON boolean, true when absent. `before` names the
    pin this one goes in front of, null puts it last; absent leaves its place."""
    from noisy_studio.listener import settings

    presented = str(body.get("agent", "")).strip() if isinstance(body, dict) else ""
    if not presented:
        return {"error": "agent required"}, 400
    name = state.conversations.resolve(presented) or presented
    pinned = body.get("pinned", True)
    if not isinstance(pinned, bool):
        return {"error": "pinned must be true or false"}, 400
    before = body.get("before", KEEP_PLACE)
    if before is not KEEP_PLACE and before is not None:
        if not isinstance(before, str):
            return {"error": "before must be a conversation or null"}, 400
        before = state.conversations.resolve(before) or before
    if pinned and name not in state.agents:
        return {"error": "unknown conversation"}, 404
    if pinned and name in state.muted_agents:
        return {"error": MUTED_REFUSAL}, 409
    try:
        names = settings.update_pinned(state, settings_file, name, pinned, before)
    except OSError:
        state.add_event("settings_error", STORAGE_FAILURE)
        return {"error": STORAGE_FAILURE}, 503
    state.add_event("agent", f"'{name}' {'pinned' if pinned else 'unpinned'}")
    return {"pinned_agents": names}, 200
