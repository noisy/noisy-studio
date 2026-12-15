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
  already cached or already being rendered is never paid for again.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future

from noisy_studio.listener.audio_cache import AudioCache
from noisy_studio.providers.base import SynthesizedAudio

# Only a parked card still needs audio. A card waiting for its real-time
# session ("holding") is voiced by the real-time model; it gets audio only if
# it comes back unheard.
WAITING_CODES = ("unheard",)
SPOKEN_ROLES = ("claude", "daemon")
# How often a waiting job checks again whether the pipeline has gone idle.
IDLE_POLL_SECONDS = 0.2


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

    def run(self, key: str | None, cache: AudioCache, render: Callable[[], SynthesizedAudio]) -> SynthesizedAudio:
        """The clip for `key`: from the cache, from a render already in
        flight, or from `render()` (which is then the only render of it).
        If the render in flight fails, the waiter tries once itself."""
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
                    cache.put_audio(key, audio)
                flight.set_result(audio)
                return audio
            except BaseException as error:
                flight.set_exception(error)
                raise
            finally:
                with self._lock:
                    self._flights.pop(key, None)


class AheadWorker:
    """One background thread rendering parked cards, oldest first, one at a
    time, only while `is_idle()` says the live pipeline has nothing to do.
    No thread until the first job."""

    def __init__(
        self,
        is_idle: Callable[[], bool],
        poll_seconds: float = IDLE_POLL_SECONDS,
    ) -> None:
        self._is_idle = is_idle
        self._poll_seconds = poll_seconds
        self._cond = threading.Condition()
        self._jobs: deque[tuple[int, Callable[[], None]]] = deque()
        self._queued: set[int] = set()
        self._busy = False
        self._stopping = False
        self._thread: threading.Thread | None = None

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
                card_id, job = self._jobs.popleft()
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
