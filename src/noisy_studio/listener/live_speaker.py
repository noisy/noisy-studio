"""The speaker a live session talks through: a PCM stream on the default
output, the same device the daemon's own players use.

Not routed through the daemon's playback queue on purpose: that queue pauses
the microphone while a clip plays (echo muting), and a live session must
keep hearing the user to be interrupted. A headset is assumed, as with the
proof of concept; echo cancellation for speakers is a later step.
"""

from __future__ import annotations

import threading

import sounddevice as sd

BYTES_PER_SAMPLE = 2


class LiveSpeaker:
    def __init__(self, sample_rate: int) -> None:
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._stream = sd.RawOutputStream(samplerate=sample_rate, channels=1, dtype="int16", callback=self._fill)
        self._stream.start()

    def _fill(self, outdata, frames, _time, _status) -> None:
        need = frames * BYTES_PER_SAMPLE
        with self._lock:
            chunk = bytes(self._buffer[:need])
            del self._buffer[:need]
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

    def close(self) -> None:
        try:
            self._stream.stop()
            self._stream.close()
        except sd.PortAudioError:
            pass  # the device went away first
