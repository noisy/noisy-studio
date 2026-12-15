import http.client
import json
import threading

import pytest

from noisy_studio.listener.http_api import start_http_api

from .replay import Replay, isolate


@pytest.fixture
def replay(monkeypatch, tmp_path):
    driver = Replay()
    isolate(driver, monkeypatch, tmp_path)
    return driver


@pytest.fixture
def connect(replay):
    """The dashboard and the phone: real connections to the replayed daemon's routes."""
    servers = []

    def _connect():
        if not servers:
            servers.append(start_http_api(replay.state, 0))
        return http.client.HTTPConnection("127.0.0.1", servers[0].server_address[1], timeout=5)

    yield _connect
    for server in servers:
        threading.Thread(target=server.shutdown, daemon=True).start()


@pytest.fixture
def post(connect):
    def _post(path, body=None):
        connection = connect()
        connection.request("POST", path, body=json.dumps(body or {}))
        response = connection.getresponse()
        assert response.status == 200
        return json.loads(response.read())

    return _post
