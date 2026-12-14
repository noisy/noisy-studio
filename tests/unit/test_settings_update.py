import http.client
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from noisy_studio.listener import http_api
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(http_api, "SETTINGS_FILE", path)
    state = ListenerState()
    state.set_detection_mode("ptt")
    state.set_language("pl")
    state.hotkey_listener = Mock()
    http_api.save_settings(state)
    server = http_api.start_http_api(state, 0)

    def update(body):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=3)
        try:
            connection.request("POST", "/settings", json.dumps(body))
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    try:
        yield state, path, update
    finally:
        server.shutdown()
        server.server_close()


def test_rejected_patch_cannot_leak_into_a_later_save(settings):
    state, path, update = settings
    original = state.end_silence_ms

    status, _ = update({"end_silence_ms": 1234, "default_speed": "not numeric"})
    update({"language": "en"})

    assert (status, state.end_silence_ms, json.loads(path.read_text())["end_silence_ms"]) == (400, original, original)


def test_late_validation_error_does_not_rearm_keys_or_release_push_to_talk(settings, monkeypatch):
    state, _, update = settings
    monkeypatch.setattr(state, "release_ptt", Mock())

    status, _ = update({"hotkeys": {"hold": "F8"}, "detection_mode": "auto", "realtime_idle_minutes": None})

    assert (status, state.detection_mode, state.hotkeys) == (400, "ptt", {})
    state.release_ptt.assert_not_called()
    state.hotkey_listener.configure_bindings.assert_not_called()


def test_failed_replacement_preserves_file_and_live_settings(settings, monkeypatch):
    state, path, update = settings
    before = path.read_bytes()
    monkeypatch.setattr(Path, "replace", Mock(side_effect=OSError("disk full")))

    status, _ = update({"language": "en", "hotkeys": {"hold": "F8"}})

    assert (status, path.read_bytes(), state.language, state.hotkeys) == (503, before, "pl", {})
    state.hotkey_listener.configure_bindings.assert_not_called()


def test_saved_settings_match_normalized_response_and_legacy_keys(settings):
    state, path, update = settings

    status, result = update({"ptt_hold_key": "F8", "keyterms": [" hello ", "Hello"], "default_speed": 5})

    expected = {"hotkeys": {"hold": "F8"}, "ptt_hold_key": "F8", "keyterms": ["hello"], "default_speed": 1.5}
    assert status == 200
    assert {key: getattr(state, key) for key in expected} == expected
    for actual in (result, json.loads(path.read_text())):
        assert {k: actual[k] for k in expected} == expected
    state.hotkey_listener.configure_bindings.assert_called_once_with({"hold": "F8"}, may_prompt=True)


def test_hotkey_activation_failure_is_reported_separately_from_saving(settings):
    state, path, update = settings
    state.hotkey_listener.configure_bindings.side_effect = OSError("tap unavailable")

    status, _ = update({"hotkeys": {"hold": "F8"}})

    assert (status, json.loads(path.read_text())["hotkeys"], state.events_since(0)[-1]["kind"]) == (
        200, {"hold": "F8"}, "hotkey_error",
    )
