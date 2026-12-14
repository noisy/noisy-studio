"""Audio setting normalization shared by HTTP changes and startup setters."""

import math

from noisy_studio.listener import vad

MIN_SPEED, MAX_SPEED = 0.7, 1.5
MAX_KEYTERMS, MAX_KEYTERM_CHARS = 100, 50
REALTIME_DELIVERY_OFF = "off"
REALTIME_DELIVERY_PAUSES = "pauses"
REALTIME_DELIVERY_MODES = (REALTIME_DELIVERY_OFF, REALTIME_DELIVERY_PAUSES)


def max_utterance_ms(value):
    return max(vad.MIN_MAX_UTTERANCE_MS, min(vad.MAX_MAX_UTTERANCE_MS, int(value)))


def end_silence_ms(value):
    # Shorter pauses chop automatic recording into one-word messages.
    return max(500, min(10_000, int(value)))


def realtime_end_silence_ms(value):
    return max(0, min(10_000, int(value)))


def default_speed(value):
    return round(max(MIN_SPEED, min(MAX_SPEED, float(value))), 2)


def mic_sensitivity(value):
    return max(vad.MIN_MIC_SENSITIVITY, min(vad.MAX_MIC_SENSITIVITY, int(value)))


def smart_turn(value):
    return max(0.0, min(1.0, float(value)))


def realtime_idle_minutes(value):
    return max(1, min(60, int(value)))


def keyterms(values: object) -> list[str]:
    """Grok accepts unique terms up to 50 characters. Drop longer terms
    rather than cutting them in the middle of a word."""
    kept: list[str] = []
    seen: set[str] = set()
    for value in values if isinstance(values, list) else []:
        term = " ".join(str(value).split()) if isinstance(value, str) else ""
        if term and len(term) <= MAX_KEYTERM_CHARS and term.casefold() not in seen:
            seen.add(term.casefold())
            kept.append(term)
    return kept[:MAX_KEYTERMS]


def input_device(name: str) -> str:
    return "" if name == "browser" else str(name)


_NUMBERS = {
    "max_utterance_ms": max_utterance_ms,
    "end_silence_ms": end_silence_ms,
    "realtime_end_silence_ms": realtime_end_silence_ms,
    "default_speed": default_speed,
    "mic_sensitivity": mic_sensitivity,
    "smart_turn": smart_turn,
    "realtime_idle_minutes": realtime_idle_minutes,
}
_MODES = {
    "tts_mode": ("batch", "live"),
    "smart_turn_mode": ("soft", "hard"),
    "detection_mode": ("auto", "ptt"),
    "realtime_delivery": REALTIME_DELIVERY_MODES,
}
FIELDS = (*_NUMBERS, *_MODES, "language", "input_device", "keyterms")


def parse_patch(body: dict) -> dict:
    patch = {}
    for name, normalize in _NUMBERS.items():
        if name in body:
            value = body[name]
            try:
                if isinstance(value, bool) or not math.isfinite(float(value)):
                    raise ValueError
                patch[name] = normalize(value)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{name} must be a finite number") from None
    for name, choices in _MODES.items():
        if name in body:
            if body[name] not in choices:
                raise ValueError(f"{name} must be one of {', '.join(choices)}")
            patch[name] = body[name]
    for name in ("language", "input_device"):
        if name in body:
            if not isinstance(body[name], str):
                raise ValueError(f"{name} must be a string")
            patch[name] = input_device(body[name]) if name == "input_device" else body[name]
    if "keyterms" in body:
        if not isinstance(body["keyterms"], list):
            raise ValueError("keyterms must be a list")
        patch["keyterms"] = keyterms(body["keyterms"])
    return patch
