"""The speaker a real-time session talks through: a PCM stream on the Mac's
default output - the device the daemon's own players use - which follows a
change of that default within a second, as every ordinary reply does (each
starts a new player). The stream moves with what is queued; the stream it
leaves plays silence while it closes, so no reply is split between devices.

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

from noisy_studio.listener.default_output import default_output_index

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
# How often the Mac's default output is checked (a CoreAudio read and a lookup).
FOLLOW_OUTPUT_SECONDS = 1.0

OpenStream = Callable[[int, Callable, "int | None"], sd.RawOutputStream]


def _open_output(sample_rate: int, callback: Callable, device: int | None) -> sd.RawOutputStream:
    return sd.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16", callback=callback,
                              latency=OUTPUT_LATENCY_SECONDS, device=device)


def _close_stream(stream: sd.RawOutputStream) -> None:
    try:
        stream.stop(ignore_errors=True)
    finally:
        stream.close(ignore_errors=True)


class LiveSpeaker:
    def __init__(self, sample_rate: int, open_stream: OpenStream = _open_output,
                 clock: Callable[[], float] = time.monotonic,
                 find_output: Callable[[], int | None] = default_output_index) -> None:
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._played = 0
        self._clock = clock
        self._sample_rate = sample_rate
        self._open_stream = open_stream
        self._find_output = find_output
        self._prime_bytes = int(sample_rate * PRIME_SECONDS) * BYTES_PER_SAMPLE
        self._priming = True
        self._first_queued_at: float | None = None
        self._closed = False
        self.underflows = 0  # the device asked and the callback was late (PortAudio's flag)
        self._generation = 0  # which stream plays; a replaced one fills silence
        self._device = find_output()
        self._checked_at = clock()
        self._stream = self._start_stream(self._device, self._generation)  # held until close(): CoreAudio calls back

    def _start_stream(self, device: int | None, generation: int) -> sd.RawOutputStream:
        stream = self._open_stream(self._sample_rate,
                                   lambda outdata, frames, when, status: self._fill(outdata, frames, when, status, generation),
                                   device)
        try:
            stream.start()
        except BaseException:
            stream.close(ignore_errors=True)  # never leave an orphaned stream behind
            raise
        return stream

    def follow_default_output(self) -> bool:
        """Move to the Mac's default output if it changed (checked at most once
        a second). True when it moved; an error leaves it where it was."""
        now = self._clock()
        if now - self._checked_at < FOLLOW_OUTPUT_SECONDS:
            return False
        self._checked_at = now
        device = self._find_output()
        if device is None or device == self._device:
            return False
        stream = self._start_stream(device, self._generation + 1)
        with self._lock:
            if self._closed:  # closed meanwhile: the new stream must not outlive it
                old = stream
            else:
                old, self._stream = self._stream, stream
                self._generation += 1
                self._device = device
        _close_stream(old)  # outside the lock: stopping waits for its callback, which takes the lock
        return old is not stream

    def _fill(self, outdata, frames, _time, status, generation: int = 0) -> None:
        need = frames * BYTES_PER_SAMPLE
        with self._lock:
            if generation != self._generation:  # a replaced stream winding down
                outdata[:need] = b"\x00" * need
                return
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
        with self._lock:
            self._closed = True
            stream = self._stream
        _close_stream(stream)
