"""A real daemon HTTP server with every side door shut.

Routes reach speech engines, model downloads, PortAudio, the players and the
config folder. Here each of those is replaced: files go to tmp_path, and an
entry point that would make a sound, call a provider or download weights
raises. A test that needs one replaces it itself, so a wrong patch target
shows up as a dropped connection instead of a paid call or a quiet pass.
"""

import http.client
import json
import threading

import pytest

from noisy_studio import providers
from noisy_studio.listener import http_api, stt_lab
from noisy_studio.listener.http_api import start_http_api
from noisy_studio.listener.state import ListenerState
from noisy_studio.providers import config as provider_config
from noisy_studio.providers import local as local_provider


def _forbidden(name: str):
    def refuse(*args, **kwargs):
        raise AssertionError(f"the test reached {name} without replacing it")

    return refuse


@pytest.fixture(autouse=True)
def sealed_daemon(tmp_path, monkeypatch):
    monkeypatch.setattr(http_api, "DIST_DIR", tmp_path / "dist")
    for name in ("CHARACTER_FILE", "SPEAKER_COLORS_FILE", "VOICE_CLAIMS_FILE", "SETTINGS_FILE"):
        monkeypatch.setattr(http_api, name, tmp_path / getattr(http_api, name).name)
    monkeypatch.setattr(stt_lab, "AUDIO_DIR", tmp_path / "speech_tests")
    monkeypatch.setattr(stt_lab, "EXPECTATIONS_FILE", tmp_path / "speech_tests" / "expected.json")
    monkeypatch.setattr(provider_config, "PROVIDERS_FILE", tmp_path / "providers.json")
    monkeypatch.setattr(local_provider, "_whisper_cached", lambda model: False)  # not this Mac's cache

    for owner, name in (
        (http_api.playback, "stop_all_players"),
        (http_api.speech, "submit"),
        (http_api, "_device_probe_command"),
        (http_api, "_maybe_refresh_latest_version"),
        (providers, "active_stt"),
        (providers, "active_tts"),
        (providers, "stt_provider"),
        (providers, "tts_provider"),
        (local_provider, "prefetch_models"),
        (local_provider, "models_present"),
    ):
        monkeypatch.setattr(owner, name, _forbidden(name))


@pytest.fixture
def state():
    return ListenerState()


@pytest.fixture
def request_daemon(state):
    """Send one request; a route that crashes drops the connection and fails the test."""
    server = start_http_api(state, 0)
    port = server.server_address[1]

    def _request(method: str, path: str, body: dict | None = None) -> tuple[int, http.client.HTTPMessage, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            connection.request(method, path, body=None if body is None else json.dumps(body))
            response = connection.getresponse()
            return response.status, response.headers, response.read()
        finally:
            connection.close()

    yield _request
    # serve_forever notices a shutdown only at its next 0.5 s poll; do not wait for it.
    threading.Thread(target=server.shutdown, daemon=True).start()


@pytest.fixture
def get(request_daemon):
    def _get(path: str) -> tuple[int, dict]:
        status, _headers, payload = request_daemon("GET", path)
        return status, json.loads(payload)

    return _get


@pytest.fixture
def post(request_daemon):
    def _post(path: str, body: dict | None = None) -> tuple[int, dict]:
        status, _headers, payload = request_daemon("POST", path, body)
        return status, json.loads(payload)

    return _post


@pytest.fixture
def stopped_players(monkeypatch):
    stops = []
    monkeypatch.setattr(http_api.playback, "stop_all_players", lambda: stops.append("stop"))
    return stops
