import json
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from noisy_studio.listener import daemon, settings
from noisy_studio.listener.attention import CODES
from noisy_studio.listener.hotkey import DEFAULT_HOTKEYS
from noisy_studio.listener.state import ListenerState

GRANTED = {"permission": "granted"}
MISSING = {"permission": "missing"}


@pytest.fixture
def state() -> ListenerState:
    return ListenerState()


def needs(state: ListenerState) -> list[str]:
    """What the footer would show, with every permission granted."""
    return state.attention.codes(GRANTED, GRANTED)


def refuse_writes(monkeypatch, refused: bool = True) -> None:
    monkeypatch.setattr(Path, "replace", Mock(side_effect=OSError("disk full")) if refused else REPLACE)


REPLACE = Path.replace


# -- an API key ---------------------------------------------------------------


@pytest.mark.parametrize(("kind", "text", "rejected"), [
    ("stt_error", "Grok STT request failed with HTTP 401: …", True),
    ("speak_error", "Grok TTS request failed with HTTP 403: no credits", True),
    ("speak_error", "Grok TTS request failed with HTTP 400: Incorrect API key provided", True),
    ("stt_error", "Grok STT request failed with HTTP 503: …", False),
    ("stt_error", "Grok STT request failed with HTTP 429: …", False),
    ("speak_retry", "Grok TTS request failed with HTTP 401: …", False),  # the retry decides
    ("command_error", "Replay · HTTP 403", False),
])
def test_only_a_speech_call_that_refused_the_key_asks_for_another(state, kind, text, rejected):
    state.add_event(kind, text)

    assert needs(state) == (["api_key_rejected"] if rejected else [])


def test_a_refused_key_is_forgotten_once_that_direction_works_again(state):
    state.add_event("stt_error", "HTTP 401")
    state.add_event("speak_error", "HTTP 401")

    seen = [needs(state)]
    for direction in ("stt", "tts"):
        state.set_latency(direction, 400)
        seen.append(needs(state))

    assert seen == [["api_key_rejected"], ["api_key_rejected"], []]


@pytest.mark.parametrize(("key_ok", "left"), [(True, []), (False, ["api_key_rejected"])])
def test_a_key_that_passed_the_live_checks_needs_no_first_call(state, key_ok, left):
    state.add_event("stt_error", "HTTP 401")

    state.set_diagnostic_checks({"api_key": {"ok": key_ok}, "stt_batch": {"ok": True}, "tts_batch": {"pending": True}})

    assert needs(state) == left


# -- settings and history -----------------------------------------------------


def test_unsaved_settings_are_retried_until_the_disk_takes_them(state, tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    refuse_writes(monkeypatch)
    state.set_language("pl")
    with pytest.raises(OSError):
        settings.save(state, path)
    settings.retry_unsaved(state, path)
    while_full = needs(state)

    refuse_writes(monkeypatch, refused=False)
    settings.retry_unsaved(state, path)

    assert (while_full, needs(state), json.loads(path.read_text())["language"]) == (["settings_unsaved"], [], "pl")


def test_saved_settings_are_not_written_again(state, tmp_path):
    settings.retry_unsaved(state, tmp_path / "settings.json")

    assert list(tmp_path.iterdir()) == []


def test_unsaved_history_is_open_until_a_save_succeeds(state, tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", tmp_path / "pending.json")
    refuse_writes(monkeypatch)
    daemon._save_history(state)
    while_full = needs(state)

    refuse_writes(monkeypatch, refused=False)
    daemon._save_history(state, None)

    assert (while_full, needs(state)) == (["history_unsaved"], [])


# -- shortcuts and permissions ------------------------------------------------


@pytest.mark.parametrize(("stored", "talk_keys", "expected"), [
    (DEFAULT_HOTKEYS, {}, []),  # nobody picked these; no nagging for a permission
    ({**DEFAULT_HOTKEYS, "hold": "F8"}, {}, ["input_monitoring_missing"]),
    (DEFAULT_HOTKEYS, {"conversation-1": "F9"}, ["input_monitoring_missing"]),
    ({**DEFAULT_HOTKEYS, "tab1": ""}, {}, []),  # cleared, not picked
])
def test_input_monitoring_is_asked_for_only_by_a_key_you_picked(state, stored, talk_keys, expected):
    assert state.attention.codes({**MISSING, "stored": stored, "talk_keys": talk_keys}, GRANTED) == expected


@pytest.mark.parametrize(("dictate", "expected"), [("F6", ["accessibility_missing"]), ("", [])])
def test_accessibility_is_asked_for_only_by_a_dictation_key(state, dictate, expected):
    assert state.attention.codes({**GRANTED, "stored": {"dictate": dictate}}, MISSING) == expected


def test_shortcuts_that_would_not_start_are_open_until_they_do(state, tmp_path):
    state.hotkey_listener = Mock()
    state.hotkey_listener.configure_bindings.side_effect = [OSError("tap unavailable"), None]
    seen = []
    for chord in ("F8", "F9"):
        settings.update(state, tmp_path / "settings.json", {"hotkeys": {"hold": chord}})
        seen.append(needs(state))

    assert seen == [["shortcuts_off"], []]


def test_what_stops_the_microphone_comes_first(state):
    state.attention.open("settings", "settings_unsaved")
    state.attention.open("microphone", "microphone_stuck")
    state.attention.open("microphone", "no_microphone")  # one microphone, one problem

    assert state.attention.codes({**MISSING, "stored": {"hold": "F8"}}, GRANTED, unreadable=True) == [
        "no_microphone", "settings_unsaved", "input_monitoring_missing", "shortcut_unreadable"]


def test_the_dashboard_has_words_for_every_problem_and_no_others():
    source = (Path(__file__).resolve().parents[2] / "dashboard" / "src" / "attention.ts").read_text()

    assert tuple(re.findall(r"^  (\w+): \{ label: ", source, re.M)) == CODES


def test_the_status_carries_what_is_open(state):
    from noisy_studio.listener.http_api import status_payload

    before = status_payload(state)["attention"]
    state.attention.open("history", "history_unsaved")
    state.unreadable_hotkeys = {"hold": settings.UNREADABLE_SHORTCUT}

    assert (before, status_payload(state)["attention"]) == ([], ["history_unsaved", "shortcut_unreadable"])
