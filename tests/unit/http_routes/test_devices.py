"""Microphones, macOS permissions and the dictation overlay."""

import json
import sys
from types import SimpleNamespace

import pytest

from noisy_studio.listener import http_api


@pytest.mark.parametrize(
    "probe, expected_devices",
    [
        pytest.param(
            [sys.executable, "-c", f"print({json.dumps([{'name': 'Desk mic', 'default': True}])!r})"],
            [{"name": "Desk mic", "default": True}],
            id="microphones_found",
        ),
        pytest.param([sys.executable, "-c", "print('PortAudio failed')"], [], id="unreadable_answer"),
        pytest.param(["/nonexistent/probe"], [], id="probe_cannot_start"),
    ],
)
def test_the_microphone_list_comes_with_the_users_pick(get, state, monkeypatch, probe, expected_devices):
    state.set_input_device("Desk mic")
    monkeypatch.setattr(http_api, "_device_probe_command", lambda: probe)

    assert get("/devices") == (200, {"devices": expected_devices, "selected": "Desk mic"})


class _MacPermission:
    def request_permission(self) -> dict:
        return {"permission": "denied"}


@pytest.mark.parametrize(
    "route, owner",
    [
        pytest.param("/hotkeys/permission", "hotkey_listener", id="input_monitoring_for_hotkeys"),
        pytest.param("/dictation/permission", "dictation", id="accessibility_for_dictation"),
    ],
)
def test_grant_asks_macos_and_reports_its_answer(post, state, route, owner):
    setattr(state, owner, _MacPermission())

    assert post(route) == (200, {"permission": "denied"})


@pytest.mark.parametrize("route", ["/hotkeys/permission", "/dictation/permission"])
def test_grant_without_the_native_listener_changes_nothing(post, route):
    assert post(route) == (200, {})


def test_the_overlay_is_idle_until_dictation_is_available(get):
    assert get("/dictation") == (200, {
        "permission": "unknown", "active": False, "session": 0, "anchor": None, "pending": False})


def test_the_overlay_shows_the_running_dictation(get, state):
    running = {"permission": "granted", "active": True, "session": 3, "anchor": None, "pending": True}
    state.dictation = SimpleNamespace(snapshot=lambda: running)

    assert get("/dictation") == (200, running)
