"""The daemon starts and stops the Grok realtime front as a child process."""

import http.client
import json
import sys
import textwrap
import time

import pytest

from noisy_studio.listener import http_api, realtime_front
from noisy_studio.listener.realtime_front import RealtimeLauncher
from noisy_studio.listener.state import ListenerState

# Stands in for scripts/realtime_poc.py: runs until SIGTERM, then records
# that it got to clean up (the real one restores the mutes there).
FAKE_FRONT = textwrap.dedent("""
    import pathlib, signal, sys, time
    agent = sys.argv[sys.argv.index("--agent") + 1]
    def stop(*_):
        pathlib.Path(sys.argv[0]).with_name(f"restored-{agent}").touch()
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    pathlib.Path(sys.argv[0]).with_name(f"running-{agent}").touch()
    while True:
        time.sleep(0.05)
""")


@pytest.fixture
def launcher(tmp_path):
    script = tmp_path / "front.py"
    script.write_text(FAKE_FRONT)
    launcher = RealtimeLauncher(script=script, python=sys.executable, log_dir=tmp_path / "logs")
    yield launcher
    launcher.stop()


def wait_for(path):
    for _ in range(100):
        if path.exists():
            return True
        time.sleep(0.05)
    return False


def test_a_started_front_names_its_conversation_until_stopped_cleanly(launcher, tmp_path):
    launcher.start("mri", port=7765)
    assert wait_for(tmp_path / "running-mri")
    running = launcher.agent

    launcher.stop()

    assert (running, launcher.agent, (tmp_path / "restored-mri").exists()) == ("mri", "", True)


def test_starting_another_conversation_ends_the_first_front(launcher, tmp_path):
    launcher.start("mri", port=7765)
    assert wait_for(tmp_path / "running-mri")

    launcher.start("faktury", port=7765)

    assert (launcher.agent, (tmp_path / "restored-mri").exists()) == ("faktury", True)


def test_a_build_without_the_script_cannot_run_it(tmp_path):
    assert RealtimeLauncher(script=tmp_path / "missing.py").available is False


class FakeLauncher:
    def __init__(self, available=True):
        self.available = available
        self.calls = []
        self.agent = ""

    def start(self, agent, port):
        self.calls.append(("start", agent))

    def stop(self):
        self.calls.append(("stop",))


@pytest.fixture
def post(monkeypatch):
    def _post(body, launcher):
        monkeypatch.setattr(realtime_front, "LAUNCHER", launcher)
        server = http_api.start_http_api(ListenerState(), 0)
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
            connection.request("POST", "/realtime", body=json.dumps(body))
            return connection.getresponse().status
        finally:
            server.shutdown()

    return _post


@pytest.mark.parametrize(
    ("body", "available", "expected"),
    [
        pytest.param({"agent": "mri", "on": True}, True, (200, [("start", "mri")]), id="start"),
        pytest.param({"on": False}, True, (200, [("stop",)]), id="stop"),
        pytest.param({"agent": "mri"}, False, (409, []), id="no script in this build"),
        pytest.param({"on": True}, True, (400, []), id="no conversation"),
    ],
)
def test_the_dashboard_switch_drives_the_launcher(post, body, available, expected):
    launcher = FakeLauncher(available)

    assert (post(body, launcher), launcher.calls) == expected


def test_a_fresh_report_is_shown_and_a_stale_one_means_the_session_is_gone(tmp_path, monkeypatch):
    launcher = RealtimeLauncher(script=tmp_path / "front.py")
    launcher.report({"agent": "mri", "context_tokens": 23_000.0})
    fresh = launcher.stats

    monkeypatch.setattr(realtime_front, "STATS_FRESH_SECONDS", 0.0)

    assert (fresh, launcher.stats) == ({"agent": "mri", "context_tokens": 23_000.0}, None)


def test_the_report_keeps_only_known_numbers(monkeypatch):
    launcher = RealtimeLauncher()
    monkeypatch.setattr(realtime_front, "LAUNCHER", launcher)
    server = http_api.start_http_api(ListenerState(), 0)
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("POST", "/realtime/stats", body=json.dumps(
            {"agent": "mri", "context_tokens": 23000, "minutes": 4.2, "context_limit_tokens": "lots", "shell": "rm"}))
        connection.getresponse().read()
    finally:
        server.shutdown()

    assert launcher.stats == {"agent": "mri", "context_tokens": 23000.0, "minutes": 4.2}
