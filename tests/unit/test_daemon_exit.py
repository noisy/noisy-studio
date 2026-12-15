"""Every way the daemon ends saves the conversation first and then really exits.

A step that fails must not keep the process alive with admission closed
(#217), and a desktop quit must not lose an answer accepted since the last
periodic save (#218).
"""

import http.client
import json
import signal
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from noisy_studio.listener import daemon
from noisy_studio.listener.state import ListenerState


# The accepted answer comes back once, as a card the user can still replay.
RECOVERABLE_REPLY = [("Keep this reply", "unheard — daemon restarted")]


class InjectedFailure(Exception):
    pass


def _fail(*_args, **_kwargs):
    raise InjectedFailure("injected")


@pytest.fixture
def history_file(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", tmp_path / "pending.json")
    return tmp_path / "history.json"


@pytest.fixture
def exits(monkeypatch):
    codes = []
    monkeypatch.setattr(daemon, "os", SimpleNamespace(_exit=codes.append))
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _: pytest.fail("idle shutdown stalled")))
    return codes


@pytest.fixture
def state():
    state = ListenerState()
    state.create_utterance("claude", "queued", status_code="queued", text="Keep this reply")
    state.schedule_shutdown(0)
    return state


@pytest.fixture
def audio_teardowns(monkeypatch, state):
    calls = []
    teardown = state.shutdown_speech

    def record_teardown():
        calls.append("audio")
        teardown()

    monkeypatch.setattr(state, "shutdown_speech", record_teardown)
    return calls


def _restored_cards() -> list[tuple[str, str]]:
    restored = ListenerState()
    daemon._load_history(restored)
    return [(card["text"], card["status"]) for card in restored.utterances()]


def test_failing_shutdown_log_still_saves_tears_down_audio_and_exits(
    monkeypatch, history_file, exits, state, audio_teardowns,
):
    monkeypatch.setattr(daemon, "_log", _fail)

    daemon._shutdown_watcher(state)

    assert (exits, audio_teardowns, _restored_cards()) == ([0], ["audio"], RECOVERABLE_REPLY)


def test_failing_history_save_still_tears_down_audio_and_exits(
    monkeypatch, history_file, exits, state, audio_teardowns,
):
    monkeypatch.setattr(state, "snapshot_for_restart", _fail)

    daemon._shutdown_watcher(state)

    assert (exits, audio_teardowns) == ([0], ["audio"])


def test_failing_audio_teardown_still_exits_after_saving(monkeypatch, history_file, exits, state):
    monkeypatch.setattr(state, "shutdown_speech", _fail)

    daemon._shutdown_watcher(state)

    assert (exits, _restored_cards()) == ([0], RECOVERABLE_REPLY)


def test_wedged_audio_teardown_cannot_hold_the_exit_past_its_budget(monkeypatch, history_file, exits, state):
    wedged = threading.Event()
    monkeypatch.setattr(state, "shutdown_speech", wedged.wait)
    monkeypatch.setattr(daemon, "EXIT_BUDGET_SECONDS", 0.2)
    watcher = threading.Thread(target=daemon._shutdown_watcher, args=(state,), daemon=True)

    watcher.start()
    watcher.join(timeout=5)
    exited_while_wedged = not watcher.is_alive()
    wedged.set()

    assert (exited_while_wedged, exits, _restored_cards()) == (True, [0], RECOVERABLE_REPLY)


def test_stalled_history_save_cannot_hold_the_exit_past_its_budget(monkeypatch, history_file, exits, state):
    stalled = threading.Event()

    def stalled_snapshot():
        stalled.wait()
        raise InjectedFailure("the disk came back too late")

    monkeypatch.setattr(state, "snapshot_for_restart", stalled_snapshot)
    monkeypatch.setattr(daemon, "EXIT_BUDGET_SECONDS", 0.2)
    watcher = threading.Thread(target=daemon._shutdown_watcher, args=(state,), daemon=True)

    watcher.start()
    watcher.join(timeout=5)
    exited_while_stalled = not watcher.is_alive()
    stalled.set()

    assert (exited_while_stalled, exits) == (True, [0])


def test_parent_loss_with_the_user_still_recording_saves_before_the_hard_stop(monkeypatch, history_file, exits, state):
    state.set_recording(True)
    monkeypatch.setattr(daemon, "_parent_alive", lambda _pid: False)
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _seconds: None))

    daemon._parent_watchdog(state, 4242)

    assert (exits, _restored_cards()) == ([0], RECOVERABLE_REPLY)


# The real daemon in a child process, with everything that would reach the
# microphone, the speakers, global hotkeys or the network replaced. The
# periodic saver is slowed down so only the exit itself can save.
_CHILD = """
import threading

from noisy_studio.listener import daemon, hotkey, speech


class NoHotkeys:
    def __init__(self, *_args, **_kwargs):
        pass

    def configure_bindings(self, *_args, **_kwargs):
        pass

    def snapshot(self):
        return {
            "configured": False, "permission": "unknown", "armed": False,
            "bindings": {}, "problems": {}, "talk_keys": {}, "talk_key_problems": {},
        }


daemon.HISTORY_SAVE_SECONDS = 3600
daemon._open_input_stream = lambda *_args, **_kwargs: (None, "")
daemon._reinitialize_portaudio = lambda: None
hotkey.HotkeyListener = NoHotkeys
speech._prepare_audio = lambda *_args: threading.Event().wait()
daemon.run()
"""


def _free_port_pair() -> int:
    """An HTTP port whose WebSocket neighbour (port + 1) is free too."""
    for _ in range(50):
        with socket.socket() as http_socket, socket.socket() as stream_socket:
            http_socket.bind(("127.0.0.1", 0))
            port = http_socket.getsockname()[1]
            try:
                stream_socket.bind(("127.0.0.1", port + 1))
            except OSError:
                continue
            return port
    raise RuntimeError("no free port pair")


def _request(port: int, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request(method, path, body=None if body is None else json.dumps(body))
    response = connection.getresponse()
    return response.status, json.loads(response.read())


def _wait_until_serving(child: subprocess.Popen, port: int, log_path) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if child.poll() is not None:
            pytest.fail(f"daemon exited during boot:\n{log_path.read_text()[-2000:]}")
        try:
            if _request(port, "GET", "/status")[0] == 200:
                return
        except OSError:
            pass
        time.sleep(0.1)
    pytest.fail(f"daemon did not start serving:\n{log_path.read_text()[-2000:]}")


@pytest.fixture
def child_daemon(tmp_path):
    config = tmp_path / "config"
    home = tmp_path / "home"
    config.mkdir()
    home.mkdir()
    port = _free_port_pair()
    log_path = tmp_path / "daemon.log"
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "NOISY_STUDIO_CONFIG_DIR": str(config),
        "NOISY_STUDIO_HOOK_LOG": str(config / "hooks.jsonl"),
        "NOISY_STUDIO_LISTENER_PORT": str(port),
    }
    with log_path.open("wb") as log:
        child = subprocess.Popen([sys.executable, "-c", _CHILD], env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        _wait_until_serving(child, port, log_path)
        yield SimpleNamespace(process=child, port=port, config=config)
    finally:
        child.kill()
        child.wait(timeout=10)


def test_sigterm_right_after_an_answer_was_accepted_saves_it_before_exiting(monkeypatch, child_daemon):
    assert _request(child_daemon.port, "POST", "/speak", {"text": "Keep this reply", "wait": False}) == (
        200, {"queued": True},
    )
    signalled_at = time.monotonic()

    child_daemon.process.send_signal(signal.SIGTERM)
    returncode = child_daemon.process.wait(timeout=10)

    monkeypatch.setattr(daemon, "HISTORY_FILE", child_daemon.config / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", child_daemon.config / "pending.json")
    assert _restored_cards() == RECOVERABLE_REPLY
    assert returncode == 0
    assert time.monotonic() - signalled_at < 3.5
