"""Deadlines for PortAudio calls that can block forever.

On macOS, stopping, closing or re-initializing an input stream while
CoreAudio is mid-change (a USB headset dongle vanishing and reappearing,
sleep/wake) can block inside PortAudio indefinitely. The capture loop made
those calls inline, so one stuck call froze microphone capture for the rest
of the run: no log line, no error event, no further recordings, while
playback kept working.

The guard runs each call on a worker thread and waits a bounded time. A
call that overruns is abandoned and reported; until it returns, further
calls are refused instead of piling onto a wedged audio system, and the
capture loop keeps running and retrying.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable, Generic, TypeVar

T = TypeVar("T")

# Healthy stop/close/open/reinit calls finish in well under a second. This is
# how long the capture loop waits, not how long a microphone may take: an open
# that overruns is adopted when it returns (microphone_input.py).
AUDIO_CALL_TIMEOUT_SECONDS = 5.0
# A stream that keeps delivering nothing (the fallback device is dead too,
# or the machine sleeps) used to be torn down and reopened every two seconds
# for as long as it lasted - hundreds of PortAudio reinits that flood the
# log and churn CoreAudio. Back off instead.
STALL_RETRY_MAX_SECONDS = 60.0


class StampedFrames(Generic[T]):
    """Microphone frames, stamped when the audio callback delivered them.

    How long the microphone was quiet is measured between capture stamps,
    never between dequeues. A capture loop held up elsewhere (a network
    send stuck in a stall) dequeues late although the microphone kept
    delivering; measured by dequeue time that read as a 5 s "audio gap"
    and the utterance being spoken was thrown away as a mic change.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._queue: queue.Queue[tuple[float, T]] = queue.Queue()
        self._clock = clock
        self._latest = clock()

    def put(self, frame: T) -> None:
        self._queue.put((self._clock(), frame))

    def get(self, timeout: float) -> tuple[T, float]:
        """The next frame and how long the microphone was quiet before it.

        Raises queue.Empty when nothing arrives within `timeout`.
        """
        captured_at, frame = self._queue.get(timeout=timeout)
        quiet = captured_at - self._latest
        self._latest = max(self._latest, captured_at)
        return frame, quiet

    def restart(self) -> None:
        """Count a reopened stream from now; frames still queued from the
        old stream never read as a gap."""
        self._latest = self._clock()


def stall_retry_seconds(streak: int, base: float) -> float:
    """Wait before the next reopen after `streak` consecutive silent reopens."""
    return min(base * 2 ** min(streak, 16), STALL_RETRY_MAX_SECONDS)


def _display_asleep() -> bool:
    """Whether the main display is off; False when it cannot be told."""
    try:
        import Quartz  # noqa: PLC0415 - macOS only, already a dependency for the hotkeys

        return bool(Quartz.CGDisplayIsAsleep(Quartz.CGMainDisplayID()))
    except Exception:  # noqa: BLE001 - off macOS, or no window server: never a reason to stop listening
        return False


class SleepWatch:
    """Tells that the Mac slept: the wall clock went on, the monotonic clock
    stood still (mach_absolute_time stops during sleep).

    No microphone opens while the Mac sleeps. It wakes by itself for a moment
    dozens of times a night, every open then fails (CoreAudio error 35), and
    the backoff grows to its maximum although nothing is broken.

    Such a moment (a dark wake, display off) can run straight into the wake
    the user asked for, with no sleep between: the clocks do not jump then,
    but the display comes on. That counts as waking too, or the backoff the
    dark wake built up kept the microphone off for up to a minute after the
    lid was opened (37 s on 2026-12-24, when the open itself took 0.1 s).
    """

    JUMP_SECONDS = 5.0  # more than a clock correction, less than any real sleep
    DISPLAY_CHECK_SECONDS = 1.0  # the capture loop asks per frame; the display is asked at most this often

    def __init__(self, wall: Callable[[], float] = time.time, monotonic: Callable[[], float] = time.monotonic,
                 display_asleep: Callable[[], bool] = _display_asleep) -> None:
        self._wall, self._monotonic, self._display_asleep = wall, monotonic, display_asleep
        self._offset = wall() - monotonic()
        self._dark, self._display_checked = display_asleep(), monotonic()

    def woke(self) -> bool:
        """True once after each sleep, and once each time the display comes on."""
        offset = self._wall() - self._monotonic()
        jumped = offset - self._offset > self.JUMP_SECONDS
        self._offset = offset
        return self._display_came_on() or jumped

    def _display_came_on(self) -> bool:
        now = self._monotonic()
        if now - self._display_checked < self.DISPLAY_CHECK_SECONDS:
            return False
        self._display_checked = now
        was_dark, self._dark = self._dark, self._display_asleep()
        return was_dark and not self._dark


class AudioCallGuard:
    def __init__(
        self,
        log: Callable[[str], None],
        timeout: float = AUDIO_CALL_TIMEOUT_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._log = log
        self._timeout = timeout
        self._clock = clock
        self._stuck: threading.Thread | None = None
        self._stuck_label = ""
        self._stuck_outcome: dict[str, object] = {}

    @property
    def wedged(self) -> bool:
        """True while an abandoned call is still blocked inside PortAudio."""
        if self._stuck is not None and not self._stuck.is_alive():
            # Noticed only now, maybe long after: say how long the call took.
            seconds = self._stuck_outcome["seconds"]
            self._log(f"[mic] {self._stuck_label} finally returned after {seconds:.1f} s — audio calls resume")
            self._stuck = None
        return self._stuck is not None

    def run(
        self,
        label: str,
        call: Callable[[], T],
        *,
        on_late_result: Callable[[T], None] | None = None,
    ) -> tuple[bool, T | None]:
        """Run `call` with a deadline.

        Returns (True, value) when it finished in time; exceptions it raised
        are re-raised here. Returns (False, None) when it overran or another
        call is still stuck. A value produced after the deadline goes to
        `on_late_result` (e.g. to close a stream nobody holds anymore).
        """
        if self.wedged:
            return False, None
        outcome: dict[str, object] = {}
        lock = threading.Lock()
        started = self._clock()

        def target() -> None:
            try:
                value = call()
            except BaseException as error:  # noqa: BLE001 - handed back to the caller
                with lock:
                    outcome["error"] = error
                return
            finally:
                outcome["seconds"] = self._clock() - started
            with lock:
                if not outcome.get("abandoned"):
                    outcome["value"] = value
                    return
            if on_late_result is not None:
                try:
                    on_late_result(value)
                except Exception:  # noqa: BLE001 - nobody is waiting for this thread
                    pass

        worker = threading.Thread(target=target, name=f"audio-call: {label}", daemon=True)
        worker.start()
        worker.join(self._timeout)
        with lock:
            if worker.is_alive() and "value" not in outcome and "error" not in outcome:
                outcome["abandoned"] = True
                self._stuck = worker
                self._stuck_label = label
                self._stuck_outcome = outcome
                self._log(
                    f"[mic] {label} did not return within {self._timeout:.0f}s — "
                    "abandoning it; the audio system is not responding"
                )
                return False, None
        if "error" in outcome:
            raise outcome["error"]  # type: ignore[misc]
        return True, outcome.get("value")  # type: ignore[return-value]
