"""The one microphone stream the daemon may have open.

The capture loop's thread owns it and makes every decision. An open that
overruns its deadline is abandoned, but its result is not: after the Mac
wakes, a Bluetooth headset can need longer than the deadline, and closing
the stream it delivers in the end only sends the next attempt into the same
wait. So the guard's worker thread leaves a late stream here, and the owner
adopts it or closes it.

There is never a second stream, because the order is fixed. The worker
leaves its stream before its thread ends, and the guard starts nothing new
until that thread has ended. The owner therefore settles a late stream
(`adopt_late`) once the guard is free and before its next audio call.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any, NamedTuple

from noisy_studio.listener.audio_guard import AudioCallGuard


class OpenedInput(NamedTuple):
    stream: Any  # None: no microphone could be opened
    device: str  # the device in use, "" for the system default
    wanted: str  # the user's pick this was opened for
    hardware: str  # the name of the hardware behind it


class MicrophoneInput:
    def __init__(
        self,
        guard: AudioCallGuard,
        log: Callable[[str], None],
        open_input: Callable[[str], OpenedInput],
        close_stream: Callable[[Any], None],
    ):
        self._guard = guard
        self._log = log
        self._open_input = open_input
        self._close_stream = close_stream
        self.current: OpenedInput | None = None
        self._lock = threading.Lock()  # the two fields below are shared with the worker
        self._late: OpenedInput | None = None
        self._retired = False

    @property
    def device(self) -> str:
        return self.current.device if self.current is not None else ""

    def open(self, wanted: str) -> bool:
        """Open the wanted microphone as `current`. False when the audio
        system did not answer in time; the stream may still arrive late."""
        if self._guard.wedged:
            return False
        if self.adopt_late(wanted):
            return True
        answered, opened = self._guard.run(
            "opening the input stream", lambda: self._open_input(wanted), on_late_result=self._leave_late,
        )
        self.current = opened if opened is not None and opened.stream is not None else None
        return answered

    def close(self) -> bool:
        """Close `current`. False when closing it hangs."""
        if self.current is None:
            return True
        stream, self.current = self.current.stream, None
        return self._guard.run("closing the old input stream", lambda: self._close_stream(stream))[0]

    def adopt_late(self, wanted: str) -> bool:
        """Settle an abandoned open that has returned. True when its stream
        is now `current`; one nobody wants anymore is closed instead."""
        if self._guard.wedged:
            return False  # still opening, or just about to leave its stream here
        late = self._take_late()
        if late is None:
            return False
        if self.current is None and late.wanted == wanted:
            self._log("[mic] using the input stream that opened late")
            self.current = late
            return True
        self._log("[mic] closing an input stream that opened late and is no longer wanted")
        self._guard.run("closing the late input stream", lambda: self._close_stream(late.stream))
        return False

    def retire(self) -> list[Any]:
        """The owner is done: the streams it still has to close. One that
        arrives after this is closed by the worker that opened it."""
        with self._lock:
            self._retired = True
        left = [opened.stream for opened in (self._take_late(), self.current) if opened is not None]
        self.current = None
        return left

    def _take_late(self) -> OpenedInput | None:
        with self._lock:
            late, self._late = self._late, None
        return late

    def _leave_late(self, opened: OpenedInput) -> None:
        """Runs on the abandoned worker thread."""
        if opened.stream is None:
            return  # it failed late; the owner retries as after any failure
        with self._lock:
            if not self._retired:
                self._late = opened
                return
        self._close_stream(opened.stream)
