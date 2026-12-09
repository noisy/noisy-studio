"""The speaker a live session talks through: a PCM stream on the default
output, the same device the daemon's own players use.

Not routed through the daemon's playback queue on purpose: that queue pauses
the microphone while a clip plays (echo muting), and a live session must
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
from collections.abc import Callable

import sounddevice as sd

BYTES_PER_SAMPLE = 2


def _open_output(sample_rate: int, callback: Callable) -> sd.RawOutputStream:
    return sd.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16", callback=callback)


class LiveSpeaker:
    def __init__(self, sample_rate: int, open_stream: Callable[[int, Callable], sd.RawOutputStream] = _open_output) -> None:
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._played = 0
        stream = open_stream(sample_rate, self._fill)
        try:
            stream.start()
        except BaseException:
            stream.close(ignore_errors=True)  # never leave an orphaned stream behind
            raise
        self._stream = stream  # held until close(): CoreAudio calls back into it

    def _fill(self, outdata, frames, _time, _status) -> None:
        need = frames * BYTES_PER_SAMPLE
        with self._lock:
            chunk = bytes(self._buffer[:need])
            del self._buffer[:need]
            self._played += len(chunk)
        outdata[:len(chunk)] = chunk
        outdata[len(chunk):] = b"\x00" * (need - len(chunk))

    def play(self, pcm: bytes) -> None:
        with self._lock:
            self._buffer.extend(pcm)

    def flush(self) -> None:
        with self._lock:
            self._buffer.clear()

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
