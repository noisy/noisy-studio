"""The speaker a real-time session talks through: a PCM stream on the default
output, the same device the daemon's own players use.

Not routed through the daemon's playback queue on purpose: that queue pauses
the microphone while a clip plays (echo muting), and a real-time session must
keep hearing the user to be interrupted. A headset is assumed, as with the
proof of concept; echo cancellation for speakers is a later step.

A PortAudio stream must be closed before it is dropped: sounddevice streams
have no finalizer, so one that opened but failed to start would stay
registered with CoreAudio after its Python callback was freed - and the
next audio callback crashes the whole daemon (seen 2026-12-09, SIGSEGV in
AdaptingOutputOnlyProcess while the audio system was failing).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

import sounddevice as sd

BYTES_PER_SAMPLE = 2
# The Jabra's "high" output latency is ~14 ms: the callback - Python, sharing
# the GIL with the whole daemon - had to deliver every 14 ms, and a late one
# is a click in the headset (reported 2026-12-10). A 200 ms device buffer
# makes that rare; barge-in still stops at once (flush empties our buffer).
OUTPUT_LATENCY_SECONDS = 0.2
# A reply starts playing once this much has arrived (or the first chunk has
# waited PRIME_MAX_WAIT_SECONDS), so its first syllables don't stutter while
# the rest is still coming in.
PRIME_SECONDS = 0.12
PRIME_MAX_WAIT_SECONDS = 0.15


def _open_output(sample_rate: int, callback: Callable) -> sd.RawOutputStream:
    return sd.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16", callback=callback,
                              latency=OUTPUT_LATENCY_SECONDS)


class LiveSpeaker:
    def __init__(self, sample_rate: int, open_stream: Callable[[int, Callable], sd.RawOutputStream] = _open_output,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._played = 0
        self._clock = clock
        self._prime_bytes = int(sample_rate * PRIME_SECONDS) * BYTES_PER_SAMPLE
        self._priming = True
        self._first_queued_at: float | None = None
        self.underflows = 0  # the device asked and the callback was late (PortAudio's flag)
        stream = open_stream(sample_rate, self._fill)
        try:
            stream.start()
        except BaseException:
            stream.close(ignore_errors=True)  # never leave an orphaned stream behind
            raise
        self._stream = stream  # held until close(): CoreAudio calls back into it

    def _fill(self, outdata, frames, _time, status) -> None:
        need = frames * BYTES_PER_SAMPLE
        with self._lock:
            if status is not None and getattr(status, "output_underflow", False):
                self.underflows += 1
            if self._priming and self._buffer:
                waited = self._clock() - (self._first_queued_at or self._clock())
                self._priming = len(self._buffer) < self._prime_bytes and waited < PRIME_MAX_WAIT_SECONDS
            chunk = b"" if self._priming else bytes(self._buffer[:need])
            del self._buffer[:len(chunk)]
            self._played += len(chunk)
            if not self._buffer:
                self._priming, self._first_queued_at = True, None
        outdata[:len(chunk)] = chunk
        outdata[len(chunk):] = b"\x00" * (need - len(chunk))

    def play(self, pcm: bytes) -> None:
        with self._lock:
            if not self._buffer:
                self._first_queued_at = self._clock()
            self._buffer.extend(pcm)

    def flush(self) -> None:
        with self._lock:
            self._buffer.clear()
            self._priming, self._first_queued_at = True, None

    @property
    def busy(self) -> bool:
        with self._lock:
            return bool(self._buffer)

    @property
    def played_bytes(self) -> int:
        with self._lock:
            return self._played

    def close(self) -> None:
        try:
            self._stream.stop(ignore_errors=True)
        finally:
            self._stream.close(ignore_errors=True)
