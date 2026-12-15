import http.client
import json

import pytest

from noisy_studio.listener import warning_log
from noisy_studio.listener.http_api import start_http_api
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def kept(monkeypatch) -> list[tuple]:
    records: list[tuple] = []
    monkeypatch.setattr(warning_log, "_reported", {})
    monkeypatch.setattr(warning_log, "record", lambda kind, text="", **where: records.append((kind, text, where)))
    monkeypatch.setattr(warning_log, "record_unhandled", lambda error: records.append((type(error).__name__,)))
    return records


@pytest.fixture
def server(kept):
    state = ListenerState()
    server = start_http_api(state, 0)
    yield state, server.server_address[1]
    server.shutdown()


def _post(port: int, path: str, body: dict) -> tuple[int, dict]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("POST", path, body=json.dumps(body))
    response = connection.getresponse()
    answer = (response.status, json.loads(response.read()))
    connection.close()
    return answer


def test_a_dashboard_report_goes_to_the_trail_and_nowhere_else(server, kept):
    state, port = server
    report = {"kind": "command_error", "detail": "Replay · No confirmation from the voice service."}

    answer = _post(port, "/warnings", report)

    assert (answer, kept, state.events_since(0)) == (
        (200, {"ok": True}), [("command_error", report["detail"], {"source": "dashboard"})], [])


def test_an_event_still_reaches_the_log_and_resets_the_silence_clock(server, kept, monkeypatch):
    state, port = server
    spoke = []
    monkeypatch.setattr(state, "note_agent_spoke", spoke.append)

    answer = _post(port, "/event", {"kind": "voice_identity_error", "detail": "Voice session identity is missing", "agent": "a1"})

    assert (answer, [(e["kind"], e["detail"]) for e in state.events_since(0)], spoke, [record[0] for record in kept]) == (
        (200, {"ok": True}), [("voice_identity_error", "Voice session identity is missing")], ["a1"], ["voice_identity_error"])


def test_a_request_that_breaks_the_handler_is_kept(server, kept, monkeypatch, capfd):
    state, port = server
    monkeypatch.setattr(ListenerState, "events_since", lambda *_: 1 / 0)

    with pytest.raises(http.client.RemoteDisconnected):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("GET", "/events?since=0")
        connection.getresponse()

    assert kept == [("ZeroDivisionError",)]
