"""Render waiting messages ahead of time, so catching up starts at once.

A message that cannot play now parks as UNHEARD: its conversation is muted
by hand, Focus is on another one, Mute all agents is on, or a real-time
session has the speaker or never voiced it. Rendering it then, in the
background, means the later replay plays from the audio cache instead of
waiting for TTS.

Only rendering happens here; nothing touches the speaker or the card's
status. Playback stays exactly as it was: a muted conversation stays silent.

Cost rules:
- one background render at a time, started only while the speech pipeline
  is idle (nothing queued, rendering or playing), so live speech never
  waits behind it;
- every paid batch render, live or background, goes through Renders: a clip
  in the cache or already being rendered is never paid for again;
- a conversation left unheard for PRESYNTH_IDLE_CUTOFF_SECONDS is no longer
  rendered ahead (see AheadWorker.hold_reason); it renders on demand.

The freshest messages matter most, so each conversation keeps the clips of
its newest PRESYNTH_MAX_WAITING_PER_CONVERSATION waiting messages: a new one
takes the place of its own oldest, which renders on demand if catch-up
reaches it.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from collections.abc import Callable, Collection, Mapping
from concurrent.futures import Future

from noisy_studio.listener.audio_cache import AudioCache
from noisy_studio.providers.base import SynthesizedAudio

# A conversation unheard this long stops being rendered ahead: an agent
# working for a month in a thread nobody listens to must not keep paying for
# TTS. Code only, no setting: an owner decision.
PRESYNTH_IDLE_CUTOFF_SECONDS = 24 * 3600
# How many waiting messages of one conversation keep a clip ready: its newest
# ones, because those are what gets listened to first. The audio cache keeps
# 100 clips on disk for everyone, so a longer backlog gives up its own oldest
# clip, never another conversation's.
PRESYNTH_MAX_WAITING_PER_CONVERSATION = 10
# Only a parked card still needs audio. A card waiting for its real-time
# session ("holding") is voiced by the real-time model; it gets audio only if
# it comes back unheard.
WAITING_CODES = ("unheard",)
# Parked, or on its way to the speaker (catch-up queues every card at once):
# not heard yet, so its clip is still needed.
NOT_HEARD_CODES = (*WAITING_CODES, "queued", "holding", "synthesizing", "ready", "playing")
SPOKEN_ROLES = ("claude", "daemon")
# A user card with no words in it (yet): the microphone heard something, a
# cough perhaps, which is not the owner speaking to the conversation.
NO_WORDS_CODES = ("recording", "transcribing", "empty", "dropped")
# What a replay strips from a card's text: a voice tag and outer quotes. The
# same rule as replaySpeechText (dashboard) and message_actions.dart (mobile).
REPLAY_TEXT = re.compile(r'(?:\[[^\]]+\]\s*)?[„"]?(.*?)[”"]?', re.DOTALL)
# How often a waiting job checks again whether the pipeline has gone idle.
IDLE_POLL_SECONDS = 0.2


def replay_text(card_text: str) -> str:
    """The text a replay of this card asks for; a clip of any other text
    would miss the cache and be paid for again."""
    match = REPLAY_TEXT.fullmatch(card_text)
    return (match.group(1) if match else card_text).strip()


def last_listened(rows: list[dict]) -> float:
    """When the owner last heard or spoke to this conversation (0 = never).

    `rows` are the conversation's cards, which the history keeps across
    daemon restarts: a message of it that played is "played" (spoken aloud,
    replayed, or voiced by its real-time session); a user card is the owner
    speaking or typing to it, unless no words came of it.
    """
    latest = 0.0
    for row in rows:
        if row.get("role") == "user" and row.get("status_code") not in NO_WORDS_CODES:
            latest = max(latest, row.get("committed_at") or row.get("started_at") or 0.0)
        elif row.get("role") in SPOKEN_ROLES and row.get("status_code") == "played":
            latest = max(latest, row.get("updated_at") or 0.0)
    return latest


def unheard_since(rows: list[dict]) -> float | None:
    """When the current unheard stretch began: the first message this
    conversation sent after the owner last listened. None when it sent none.

    History keeps only the newest 200 cards per conversation, so each card
    also carries the start known when it parked ("unheard_since"): a thread
    sending more than that in a day still reaches the cutoff."""
    listened = last_listened(rows)
    starts = (row.get(field) or 0.0 for row in rows if row.get("role") in SPOKEN_ROLES
              for field in ("started_at", "unheard_since"))
    return min((start for start in starts if start > listened), default=None)


def waiting_ids(rows: list[dict]) -> list[int]:
    """The conversation's parked messages, oldest first."""
    return sorted(row["id"] for row in rows
                  if row.get("role") in SPOKEN_ROLES and row.get("status_code") in WAITING_CODES)


def giving_way(rows: list[dict], card_id: int, cached: Collection[int]) -> list[int]:
    """The waiting messages whose clips make room for this card's: the
    conversation's own oldest, so that with it the cap is kept."""
    kept = [waiting for waiting in waiting_ids(rows) if waiting != card_id and waiting in cached]
    return kept[:max(0, len(kept) + 1 - PRESYNTH_MAX_WAITING_PER_CONVERSATION)]


def not_heard_yet(rows: list[dict], now: float) -> dict[int, str]:
    """Card id -> conversation of every message whose clip is still needed
    (AudioCache.put_audio). After the cutoff a message counts as abandoned:
    its clip stays only while there is room, or the backlogs of dead
    conversations would fill the cache for good."""
    return {row["id"]: str(row.get("agent") or "") for row in rows
            if row.get("role") in SPOKEN_ROLES and row.get("status_code") in NOT_HEARD_CODES
            and now - (row.get("started_at") or 0.0) <= PRESYNTH_IDLE_CUTOFF_SECONDS}


class NoLongerWaiting(Exception):
    """The card was dismissed, played or replayed before its background
    render began: nothing to prepare."""


class Renders:
    """Every paid batch render of a clip, keyed by its cache key: a clip
    already cached is not rendered, and a clip being rendered is waited for,
    never started a second time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._flights: dict[str, Future] = {}

    def in_flight(self, key: str | None) -> bool:
        with self._lock:
            return key is not None and key in self._flights

    def run(
        self,
        key: str | None,
        cache: AudioCache,
        render: Callable[[], SynthesizedAudio],
        not_heard: Callable[[], Mapping[int, str]],
    ) -> SynthesizedAudio:
        """The clip for `key`: from the cache, from a render already in
        flight, or from `render()` (which is then the only render of it).
        If the render in flight fails, the waiter tries once itself.
        `not_heard`: whose clips the cache keeps longest (not_heard_yet)."""
        if key is None:
            return render()
        while True:
            with self._lock:
                flight = self._flights.get(key)
                mine = flight is None
                if mine:
                    flight = self._flights[key] = Future()
            if not mine:
                try:
                    return flight.result()
                except Exception:
                    continue  # that render failed: try again, as the owner this time
            try:
                audio = cache.get_audio(key)
                if audio is None:
                    audio = render()
                    cache.put_audio(key, audio, not_heard())
                flight.set_result(audio)
                return audio
            except BaseException as error:
                flight.set_exception(error)
                raise
            finally:
                with self._lock:
                    self._flights.pop(key, None)


class AheadWorker:
    """One background thread rendering parked cards, newest first, one at a
    time, only while `is_idle()` says the live pipeline has nothing to do.
    After a burst the freshest message is therefore ready first. No thread
    until the first job."""

    def __init__(
        self,
        is_idle: Callable[[], bool],
        clock: Callable[[], float] = time.time,
        poll_seconds: float = IDLE_POLL_SECONDS,
    ) -> None:
        self.clock = clock
        self._is_idle = is_idle
        self._poll_seconds = poll_seconds
        self._cond = threading.Condition()
        self._jobs: deque[tuple[int, Callable[[], None]]] = deque()
        self._queued: set[int] = set()
        self._busy = False
        self._stopping = False
        self._thread: threading.Thread | None = None
        self._reported: set[tuple[str, float, str]] = set()

    # -- the cutoff clock -----------------------------------------------------

    def hold_reason(
        self, rows: list[dict], card_id: int, conversation: str, since: float | None,
    ) -> tuple[str, bool] | None:
        """Why this card must not be rendered ahead, and whether this is the
        first hold of its kind in the stretch (worth one event row); None
        when it may be rendered.

        The clock, `since` (unheard_since): the conversation's unheard
        stretch begins with the first message it sent after the owner last
        heard anything from it (a clip played, replayed, or voiced by its
        real-time session) or spoke to it.
        Once that stretch is older than PRESYNTH_IDLE_CUTOFF_SECONDS, nothing
        more of it is rendered ahead. Listening to it or speaking to it ends
        the stretch, and the next message starts a new one.

        A card that a full cap of newer messages overtook while its job
        waited is not paid for either: its clip would give way at once.
        """
        if since is not None and self.clock() - since > PRESYNTH_IDLE_CUTOFF_SECONDS:
            return self._report(conversation, since, "unheard for over 24 h")
        if card_id not in waiting_ids(rows)[-PRESYNTH_MAX_WAITING_PER_CONVERSATION:]:
            return self._report(conversation, since or 0.0, f"{PRESYNTH_MAX_WAITING_PER_CONVERSATION} newer messages are waiting")
        return None

    def _report(self, conversation: str, since: float, reason: str) -> tuple[str, bool]:
        key = (conversation, since, reason)
        with self._cond:
            first = key not in self._reported
            self._reported.add(key)
        return reason, first

    # -- the queue ------------------------------------------------------------

    def schedule(self, card_id: int, job: Callable[[], None]) -> bool:
        """Queue `job` for this card unless it is already queued or running."""
        with self._cond:
            if self._stopping or card_id in self._queued:
                return False
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="tts-ahead", daemon=True)
                self._thread.start()
            self._queued.add(card_id)
            self._jobs.append((card_id, job))
            self._cond.notify_all()
            return True

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._jobs and not self._stopping:
                    self._cond.wait()
                if self._stopping:
                    return
            # Asked outside our lock: is_idle takes the live workers' locks.
            if not self._is_idle():
                with self._cond:
                    self._cond.wait(self._poll_seconds)
                continue
            with self._cond:
                if self._stopping:
                    return
                if not self._jobs:
                    continue
                card_id, job = self._jobs.pop()
                self._busy = True
            try:
                job()
            except Exception:
                pass  # a background render is best effort: the replay renders on demand
            finally:
                with self._cond:
                    self._queued.discard(card_id)
                    self._busy = False
                    self._cond.notify_all()

    def drain(self, timeout: float) -> bool:
        """Wait until nothing is queued or rendering; False on timeout."""
        deadline = time.monotonic() + timeout
        with self._cond:
            while self._jobs or self._busy:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(remaining)
            return True

    def stop(self) -> None:
        with self._cond:
            self._stopping = True
            self._jobs.clear()
            self._queued.clear()
            self._cond.notify_all()

    def join(self, deadline: float) -> None:
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(max(0, deadline - time.monotonic()))
