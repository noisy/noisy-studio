"""PCM16 mono helpers between the daemon's capture rate and a provider's."""

from __future__ import annotations

import numpy as np


def resample_pcm16(pcm: bytes, from_rate: int, to_rate: int) -> bytes:
    """Linear resampling - plenty for speech going to a recognizer."""
    if from_rate == to_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    count = max(1, round(len(samples) * to_rate / from_rate))
    positions = np.linspace(0, len(samples) - 1, count)
    return np.interp(positions, np.arange(len(samples)), samples).astype(np.int16).tobytes()
