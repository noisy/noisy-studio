"""PCM16 mono helpers between the daemon's capture rate and a provider's."""

from __future__ import annotations

import numpy as np


CHIME_TONES_HZ = (880.0, 660.0)  # down a fourth: "closing soon", not an alarm
CHIME_TONE_SECONDS = 0.16
CHIME_LEVEL = 0.22  # of full scale: clearly heard, never startling


CLOSED_TONES_HZ = (523.0, 392.0)  # lower: "the real-time session has ended"


def chime_pcm(sample_rate: int, tones_hz: tuple[float, float] = CHIME_TONES_HZ) -> bytes:
    """Two soft falling tones (PCM16 mono): the live-session closing warning,
    or with CLOSED_TONES_HZ the cue that a session ended by itself."""
    count = int(sample_rate * CHIME_TONE_SECONDS)
    t = np.arange(count) / sample_rate
    fade = np.minimum(1.0, np.minimum(t, t[::-1]) / 0.02)  # 20 ms ramps, no clicks
    tones = [np.sin(2 * np.pi * hz * t) * fade for hz in tones_hz]
    gap = np.zeros(int(sample_rate * 0.06))
    wave = np.concatenate([tones[0], gap, tones[1]]) * CHIME_LEVEL * 32767
    return wave.astype(np.int16).tobytes()


def resample_pcm16(pcm: bytes, from_rate: int, to_rate: int) -> bytes:
    """Linear resampling - plenty for speech going to a recognizer."""
    if from_rate == to_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    count = max(1, round(len(samples) * to_rate / from_rate))
    positions = np.linspace(0, len(samples) - 1, count)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.int16).tobytes()
