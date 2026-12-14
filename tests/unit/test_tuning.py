import pytest

from noisy_studio.listener.tuning import parse_patch


@pytest.mark.parametrize("field,value", [
    ("default_speed", "NaN"), ("smart_turn", float("inf")), ("mic_sensitivity", True),
    ("end_silence_ms", None), ("realtime_end_silence_ms", []), ("max_utterance_ms", {}),
    ("realtime_idle_minutes", "never"), ("detection_mode", "other"), ("tts_mode", False),
    ("language", None), ("input_device", []), ("keyterms", "one term"),
])
def test_bad_value_reports_the_field_before_applying_anything(field, value):
    with pytest.raises(ValueError, match=field):
        parse_patch({field: value})


def test_valid_patch_normalizes_known_fields_and_ignores_unknown_ones():
    assert parse_patch({
        "end_silence_ms": 0, "realtime_end_silence_ms": 0, "default_speed": "1.235",
        "input_device": "browser", "keyterms": ["  New  York ", "new york"], "extra": 1,
    }) == {
        "end_silence_ms": 500, "realtime_end_silence_ms": 0, "default_speed": 1.24,
        "input_device": "", "keyterms": ["New York"],
    }
