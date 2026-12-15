"""A web page the user happens to open must not reach the daemon; our own
pages and programs must."""

import http.client
import json
import threading

import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect
from websockets.sync.server import serve

from noisy_studio.listener import http_api, state_stream, web_guard
from noisy_studio.listener.state import ListenerState

EVIL = "https://evil.example"


@pytest.fixture
def daemon():
    state = ListenerState()
    state.register_agent("a1")
    server = http_api.start_http_api(state, 0)
    yield state, server.server_port
    server.shutdown()
    server.server_close()


def ask(port, method, path, body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(method, path, body=None if body is None else json.dumps(body),
                       headers={name.replace("_", "-"): value for name, value in headers.items()})
    response = connection.getresponse()
    response.read()
    connection.close()
    return response.status


@pytest.mark.parametrize("headers", [
    {"Origin": EVIL},
    {"Origin": EVIL, "Content_Type": "text/plain", "Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "no-cors"},
    {"Origin": "null"},  # a sandboxed frame or a local file
    {"Origin": "http://127.0.0.1.evil.example"},
    {"Origin": "http://203.0.113.9"},  # an address, but not one this daemon is reached under
    {"Host": "evil.example:7765", "Origin": "http://evil.example:7765"},  # DNS rebinding: same origin to the browser
    {"Host": "evil.example:7765"},
], ids=lambda headers: " ".join(headers.values()))
def test_a_foreign_page_changes_nothing(daemon, headers):
    state, port = daemon

    assert ask(port, "POST", "/mute", {"muted": True}, **headers) == 403
    assert not state.user_muted


@pytest.mark.parametrize("headers", [
    {},  # hooks, the MCP server, the desktop shell, the phone app
    {"Origin": "http://127.0.0.1:{port}", "Sec_Fetch_Site": "same-origin"},  # the dashboard
    {"Origin": "http://localhost:5173", "Host": "localhost:5173"},  # the dashboard in development, through its proxy
    {"Origin": "http://[::1]:{port}", "Host": "[::1]:{port}"},
    {"Origin": "http://192.168.1.20:9765", "Host": "192.168.1.20:9765"},  # bound to the local network on purpose
    {"Host": "192.168.1.20:9765"},
], ids=lambda headers: " ".join(headers.values()) or "a program")
def test_our_own_pages_and_programs_get_through(daemon, headers):
    state, port = daemon

    assert ask(port, "POST", "/mute", {"muted": True}, **{k: v.format(port=port) for k, v in headers.items()}) == 200
    assert state.user_muted


def test_a_foreign_page_cannot_make_a_get_do_anything_but_a_link_may_open_the_dashboard(daemon):
    _, port = daemon
    link = {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "navigate", "Sec_Fetch_Dest": "document"}
    image = {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "no-cors", "Sec_Fetch_Dest": "image"}
    frame = {**link, "Sec_Fetch_Dest": "iframe"}

    assert [ask(port, "GET", path, **headers) for path, headers in (
        ("/drain?agent=a1", image), ("/drain?agent=a1", link), ("/utterances", image), ("/", frame), ("/legacy", link),
        ("/drain?agent=a1", {"Sec_Fetch_Site": "same-origin"}), ("/utterances", {"Sec_Fetch_Site": "none"}),
    )] == [403, 403, 403, 403, 200, 200, 200]


def test_a_name_the_owner_listed_is_accepted(daemon, monkeypatch):
    _, port = daemon
    proxied = {"Host": "machine.tailnet.ts.net", "Origin": "https://machine.tailnet.ts.net"}
    before = ask(port, "POST", "/mute", {"muted": True}, **proxied)
    monkeypatch.setenv(web_guard.ALLOWED_HOSTS_ENV_VAR, "studio.lan, Machine.tailnet.ts.net")

    assert (before, ask(port, "POST", "/mute", {"muted": True}, **proxied)) == (403, 200)


def test_a_foreign_page_cannot_open_the_state_stream():
    stream = state_stream.StateStream(lambda: {})
    with serve(stream._handle, "127.0.0.1", 0, process_request=state_stream._refuse_foreign_pages) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"ws://127.0.0.1:{server.socket.getsockname()[1]}/state?protocol=2"
        with pytest.raises(InvalidStatus) as refused:
            connect(url, origin=EVIL)
        with connect(url, origin="http://127.0.0.1:7765") as ours:
            first = ours.recv(timeout=5)
        server.shutdown()

    assert (refused.value.response.status_code, json.loads(first)["type"]) == (403, "snapshot")
