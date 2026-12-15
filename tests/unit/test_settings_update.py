import http.client
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from noisy_studio.listener import hotkey, http_api
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def settings(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(http_api, "SETTINGS_FILE", path)
    state = ListenerState()
    state.apply_tuning({"detection_mode": "ptt"})
    state.set_language("pl")
    state.hotkey_listener = Mock()
    http_api.save_settings(state)
    server = http_api.start_http_api(state, 0)

    def update(body, endpoint="/settings"):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=3)
        try:
            connection.request("POST", endpoint, json.dumps(body))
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


def test_bad_preference_cannot_prevent_restoring_the_recipient_and_legacy_shortcuts(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "max_utterance_ms": None, "language": "pl", "active_agent": "a1", "ptt_hold_key": "F8",
        "realtime_end_silence_ms": 1250, "input_device": "browser",
    }))
    state = ListenerState()
    default = state.max_utterance_ms
    http_api.settings.restore(state, path)
    assert (state.max_utterance_ms, state.language, state.active_agent) == (default, "pl", "a1")
    assert (state.ptt_hold_key, state.realtime_end_silence_ms, state.input_device) == ("F8", 1250, "")


def test_audio_settings_round_trip_through_status(settings):
    _, path, update = settings
    patch = {
        "tts_mode": "batch", "detection_mode": "ptt", "end_silence_ms": 1350,
        "max_utterance_ms": 90000, "default_speed": 1.2, "keyterms": ["Noisy"],
        "mic_sensitivity": 67, "smart_turn": 0.6, "smart_turn_mode": "hard",
        "realtime_end_silence_ms": 850, "realtime_idle_minutes": 17, "realtime_delivery": "pauses",
        "input_device": "Mic 1", "language": "pl",
    }
    assert update(patch) == (200, patch)
    assert update({"mode": "batch"}, "/mode") == (200, {"mode": "batch"})
    restored = ListenerState()
    http_api.settings.restore(restored, path)
    status = http_api.status_payload(restored)
    assert {key: status[key] for key in patch} == patch
    assert status["mode"] == "batch"


@pytest.mark.parametrize("endpoint, mode", [("/mode", "batch"), ("/listening-mode", "focus")])
def test_failed_mode_change_keeps_playback_and_preferences(settings, monkeypatch, endpoint, mode):
    state, path, update = settings
    state.set_mode("live")
    state.set_active_agent("a1")
    clip = state.create_utterance("claude", "playing", agent="a2")
    state.set_playing_utterance_id(clip)
    before = path.read_bytes()
    monkeypatch.setattr(http_api.settings, "_store", Mock(side_effect=OSError("disk full")))

    assert update({"mode": mode}, endpoint)[0] == 503
    assert (state.mode, state.listening_mode, state.playing_utterance_id) == ("live", "adhd", clip)
    assert path.read_bytes() == before


def test_malformed_modes_and_bindings_are_reported_without_enabling_shortcuts(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({
        "mode": ["live"], "listening_mode": "bad", "hotkeys": {"hold": 5, "toggle": "F8"},
    }))
    state = ListenerState()
    defaults = state.mode, state.listening_mode
    http_api.settings.restore(state, path)
    assert (state.mode, state.listening_mode) == defaults
    assert state.hotkeys == {"hold": "", "toggle": "F8"}
    assert len([e for e in state.events_since(0) if e["kind"] == "settings_error"]) == 3


@pytest.mark.parametrize("saved, unreadable", [
    ({"hotkeys": {"hold": 5, "tab1": None, "toggle": "F8", "tab2": ""}}, ["hold", "tab1"]),
    ({"hotkeys": "F8", "ptt_hold_key": "F8", "ptt_toggle_key": "", "ptt_cancel_key": "escape"},
     ["tab1", "tab2", "tab3", "tab4", "dictate"]),
], ids=["unreadable actions", "an unreadable map"])
def test_an_unreadable_saved_shortcut_stays_off_and_is_reported_beside_its_field(tmp_path, saved, unreadable):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(saved))
    state = ListenerState()

    http_api.settings.restore(state, path)
    state.fill_default_hotkeys(hotkey.DEFAULT_HOTKEYS)  # the boot's next step

    # Off, and never refilled by a default: a tab key would open the microphone (#202).
    assert {action: state.hotkeys[action] for action in unreadable} == dict.fromkeys(unreadable, "")
    problems = http_api.status_payload(state)["hotkeys"]["problems"]
    assert {action: problem["kind"] for action, problem in problems.items()} == dict.fromkeys(unreadable, "invalid")
    assert [e["detail"] for e in state.events_since(0) if e["kind"] == "settings_error"] == [
        "Ignored invalid saved shortcut" + ("s" if len(unreadable) > 1 else "") + ": " + ", ".join(unreadable)]


def test_an_intentional_opt_out_stays_off_without_a_problem_and_an_untouched_action_gets_its_default(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"hotkeys": {"tab1": "", "hold": "F8"}}))
    state = ListenerState()

    http_api.settings.restore(state, path)
    state.fill_default_hotkeys(hotkey.DEFAULT_HOTKEYS)

    assert (state.hotkeys["tab1"], state.hotkeys["tab2"]) == ("", hotkey.DEFAULT_HOTKEYS["tab2"])
    assert http_api.status_payload(state)["hotkeys"]["problems"] == {}


def test_an_unreadable_shortcut_stays_named_across_saves_until_a_key_is_picked_for_it(settings):
    state, path, update = settings
    path.write_text(json.dumps({"hotkeys": {"hold": 5, "toggle": [], "scratch": "escape"}}))
    http_api.settings.restore(state, path)
    state.hotkey_listener.snapshot.return_value = {"problems": {}}

    update({"language": "en"})  # an unrelated save stores both as "", like a cleared key
    status, _ = update({"hotkeys": {"hold": "F8"}})
    after_restart = ListenerState()
    http_api.settings.restore(after_restart, path)

    assert (status, list(http_api.status_payload(state)["hotkeys"]["problems"])) == (200, ["toggle"])
    assert list(http_api.status_payload(after_restart)["hotkeys"]["problems"]) == ["toggle"]
    # Reported once, when it was found; after that it is shown beside the field.
    assert [e for e in after_restart.events_since(0) if e["kind"] == "settings_error"] == []
