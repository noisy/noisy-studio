"""Every way the daemon ends saves the conversation first and then really exits.

A step that fails must not keep the process alive with admission closed
(#217), and a desktop quit must not lose an answer accepted since the last
periodic save (#218).
"""

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from noisy_studio import tts
from noisy_studio.listener import audio_cache, daemon, speech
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


# Threads that may reach os._exit: the steps thread and the callers a test starts.
EXIT_THREADS = ("daemon-exit", "exit-caller")


@pytest.fixture
def exits(monkeypatch):
    codes = []
    real_os = daemon.os
    daemon.os = SimpleNamespace(_exit=codes.append)
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _: pytest.fail("idle shutdown stalled")))
    yield codes
    # Wedges are released by now. No exit thread may outlive the fake os._exit:
    # one that reached the real os._exit would end pytest with status 0.
    lingering = [thread for thread in threading.enumerate() if thread.name in EXIT_THREADS]
    for thread in lingering:
        thread.join(timeout=5)
    stuck = [thread.name for thread in lingering if thread.is_alive()]
    if stuck:
        pytest.fail(f"exit threads still running, os._exit stays faked: {stuck}")
    daemon.os = real_os


@pytest.fixture
def wedge(exits):
    """Events a wedged step waits on; all are released before exit threads are joined."""
    events = []

    def make() -> threading.Event:
        events.append(threading.Event())
        return events[-1]

    yield make
    for event in events:
        event.set()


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


def _in_exit_thread(target, *args) -> threading.Thread:
    thread = threading.Thread(target=target, args=args, name="exit-caller", daemon=True)
    thread.start()
    return thread


def _restored_cards() -> list[tuple[str, str]]:
    restored = ListenerState()
    daemon._load_history(restored)
    return [(card["text"], card["status"]) for card in restored.utterances()]


@pytest.fixture
def catch_up_audio(monkeypatch):
    """Catch-up's real pipeline with nothing audible; collects the card ids it played."""
    played = []

    async def synthesize(_text, _voice, _language, _speed):
        return tts.SynthesizedAudio(b"mp3-bytes", "audio/mpeg", 0.0)

    async def play(_state, _audio, _cached, utterance_id):
        played.append(utterance_id)

    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)
    monkeypatch.setattr(speech, "ECHO_TAIL_SECONDS", 0)
    monkeypatch.setattr(speech.tts, "synthesize", synthesize)
    monkeypatch.setattr(speech, "_play_audio", play)
    return played


def _restart_and_catch_up_twice(played: list[int]) -> tuple[list[tuple[str, str]], list[str]]:
    """Restore the saved history, then catch up twice as the dashboard does:
    every unheard card is replayed once, without a card of its own. The
    second pass must find nothing left. Returns the cards and what played."""
    restored = ListenerState()
    restored.speech.cache = audio_cache.AudioCache(directory=None)
    daemon._load_history(restored)
    for _ in range(2):
        for card in restored.utterances():
            if card["role"] == "claude" and card["status_code"] == "unheard":
                speech.submit(
                    restored, card["text"], agent=card.get("agent"), card=False, source_id=card["id"],
                ).result(timeout=5)
    restored.shutdown_speech()
    texts = {card["id"]: card["text"] for card in restored.utterances()}
    return [(card["text"], card["status"]) for card in restored.utterances()], [texts[id_] for id_ in played]


def test_failing_shutdown_log_still_saves_tears_down_audio_and_exits(
    monkeypatch, history_file, exits, state, audio_teardowns,
):
    monkeypatch.setattr(daemon, "_log", _fail)

    daemon._shutdown_watcher(state)

    assert (exits, audio_teardowns, _restored_cards()) == ([0], ["audio"], RECOVERABLE_REPLY)


def test_graceful_exit_past_a_paused_clip_cuts_its_frozen_player_and_keeps_the_clip_unheard(
    history_file, exits, state,
):
    cuts = []
    state.stop_playback = lambda: cuts.append("cut")
    clip = state.create_utterance("claude", "queued", text="Paused answer", agent="agent-1")
    state.wait_for_user_silence(playback_id=clip)
    assert state.begin_playback(clip, "agent-1")
    state.set_playback_paused(lambda: True)

    daemon._shutdown_watcher(state)

    assert (exits, cuts, _restored_cards()) == (
        [0], ["cut"], [*RECOVERABLE_REPLY, ("Paused answer", "unheard — daemon restarted")],
    )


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


def test_wedged_audio_teardown_cannot_hold_the_exit_past_its_budget(monkeypatch, history_file, exits, wedge, state):
    monkeypatch.setattr(state, "shutdown_speech", wedge().wait)
    monkeypatch.setattr(daemon, "EXIT_BUDGET_SECONDS", 0.2)

    watcher = _in_exit_thread(daemon._shutdown_watcher, state)
    watcher.join(timeout=5)

    assert (watcher.is_alive(), exits, _restored_cards()) == (False, [0], RECOVERABLE_REPLY)


def test_stalled_history_save_cannot_hold_the_exit_past_its_budget(monkeypatch, history_file, exits, wedge, state):
    stalled = wedge()

    def stalled_snapshot():
        stalled.wait()
        raise InjectedFailure("the disk came back too late")

    monkeypatch.setattr(state, "snapshot_for_restart", stalled_snapshot)
    monkeypatch.setattr(daemon, "EXIT_BUDGET_SECONDS", 0.2)

    watcher = _in_exit_thread(daemon._shutdown_watcher, state)
    watcher.join(timeout=5)

    assert (watcher.is_alive(), exits) == (False, [0])


def test_blocked_stdout_cannot_keep_the_save_from_running(monkeypatch, history_file, exits, wedge, state):
    stdout_blocked = wedge()
    monkeypatch.setattr(daemon, "_log", lambda _message: stdout_blocked.wait())
    monkeypatch.setattr(daemon, "EXIT_BUDGET_SECONDS", 0.2)

    watcher = _in_exit_thread(daemon._shutdown_watcher, state)
    watcher.join(timeout=5)

    assert (watcher.is_alive(), exits, _restored_cards()) == (False, [0], RECOVERABLE_REPLY)


def test_parent_loss_with_the_user_still_recording_saves_before_the_hard_stop(monkeypatch, history_file, exits, state):
    state.set_recording(True)
    monkeypatch.setattr(daemon, "_parent_alive", lambda _pid: False)
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _seconds: None))

    daemon._parent_watchdog(state, 4242)

    assert (exits, _restored_cards()) == ([0], RECOVERABLE_REPLY)


def test_parent_loss_keeps_a_heard_reply_settled_and_the_restored_one_plays_once(
    monkeypatch, history_file, exits, state, catch_up_audio,
):
    heard = state.create_utterance("claude", "played", status_code="played", text="An earlier reply")
    state.begin_replay(heard)  # the user asked to hear it again; it waits behind the recording
    state.set_recording(True)
    monkeypatch.setattr(daemon, "_parent_alive", lambda _pid: False)
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _seconds: None))

    daemon._parent_watchdog(state, 4242)

    assert (exits, _restart_and_catch_up_twice(catch_up_audio)) == (
        [0], ([("Keep this reply", "played"), ("An earlier reply", "played")], ["Keep this reply"]),
    )


def test_parent_loss_with_a_blocked_stdout_still_saves_and_stops(monkeypatch, history_file, exits, wedge, state):
    state.set_recording(True)
    stdout_blocked = wedge()
    monkeypatch.setattr(daemon, "_log", lambda _message: stdout_blocked.wait())
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _seconds: None))
    monkeypatch.setattr(daemon, "_parent_alive", lambda _pid: False)
    monkeypatch.setattr(daemon, "QUIT_EXIT_BUDGET_SECONDS", 0.2)

    watchdog = _in_exit_thread(daemon._parent_watchdog, state, 4242)
    watchdog.join(timeout=5)

    assert (watchdog.is_alive(), exits, _restored_cards()) == (False, [0], RECOVERABLE_REPLY)


CLAIM_THREAD = "shutdown-claim"


class AdmissionProbe:
    """The speech admission lock, noting whether the claim asked for it while holding the state lock."""

    def __init__(self, admission, state_lock) -> None:
        self._admission = admission
        self._state_lock = state_lock
        self.claim_asked = threading.Event()
        self.state_lock_held_when_claim_asked: bool | None = None

    def __enter__(self):
        if threading.current_thread().name == CLAIM_THREAD and not self.claim_asked.is_set():
            # The test's ListenerState has no other threads: a held lock is the claim's own.
            self.state_lock_held_when_claim_asked = self._state_lock.locked()
            self.claim_asked.set()
        self._admission.acquire()
        return self

    def __exit__(self, *_exc) -> None:
        self._admission.release()


@pytest.fixture
def silent_speech(monkeypatch):
    """Speech is admitted and gets its card; nothing is synthesized or played."""
    monkeypatch.setattr(speech, "_prepare_audio", lambda *_args: None)
    monkeypatch.setattr(speech, "_play_prepared", lambda *_args: None)


def test_submit_and_shutdown_claim_racing_both_take_admission_before_the_state_lock(monkeypatch, silent_speech):
    state = ListenerState()
    state.schedule_shutdown(0)
    probe = AdmissionProbe(state.speech.admission, state._lock)
    monkeypatch.setattr(state.speech, "admission", probe)
    submit_admitted = threading.Event()
    create_card = state.create_utterance

    def create_card_once_the_claim_waits(*args, **kwargs):
        # The submit holds admission and is about to take the state lock.
        submit_admitted.set()
        probe.claim_asked.wait(timeout=5)
        return create_card(*args, **kwargs)

    monkeypatch.setattr(state, "create_utterance", create_card_once_the_claim_waits)
    claimed = []
    submitter = threading.Thread(target=speech.submit, args=(state, "Accepted before the claim"), daemon=True)
    claimant = threading.Thread(
        target=lambda: claimed.append(state.claim_scheduled_shutdown()), name=CLAIM_THREAD, daemon=True,
    )

    submitter.start()
    assert submit_admitted.wait(5)
    claimant.start()
    submitter.join(timeout=5)
    claimant.join(timeout=5)

    finished = not submitter.is_alive() and not claimant.is_alive()
    cards = None
    if finished:  # deadlocked threads hold both locks: reading or closing would wait forever
        cards = [card["text"] for card in state.utterances()]
        state.shutdown_speech()
    assert (probe.state_lock_held_when_claim_asked, finished, claimed, cards) == (
        False, True, [True], ["Accepted before the claim"],
    )


def test_watchdog_hard_stop_during_a_stalled_graceful_exit_exits_on_its_own_budget_without_saving_twice(
    monkeypatch, history_file, exits, wedge, state,
):
    saving, stalled, saves = threading.Event(), wedge(), []

    def stalled_snapshot():
        saves.append("save")
        saving.set()
        stalled.wait()
        raise InjectedFailure("the disk came back too late")

    monkeypatch.setattr(state, "snapshot_for_restart", stalled_snapshot)
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _seconds: None))
    monkeypatch.setattr(daemon, "_parent_alive", lambda _pid: False)
    monkeypatch.setattr(daemon, "QUIT_EXIT_BUDGET_SECONDS", 0.2)
    _in_exit_thread(daemon._shutdown_watcher, state)
    assert saving.wait(5)

    watchdog = _in_exit_thread(daemon._parent_watchdog, state, 4242)
    watchdog.join(timeout=5)

    assert (watchdog.is_alive(), exits, saves) == (False, [0], ["save"])


# The real daemon in a child process, with everything that would reach the
# microphone, the speakers, global hotkeys or the network replaced. The
# periodic saver is slowed down so only the exit itself can save.
_CHILD_STUBS = """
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
daemon._open_input_stream = lambda _state, _config, _on_audio, wanted: daemon.OpenedInput(None, "", wanted, "")
daemon._reinitialize_portaudio = lambda: None
hotkey.HotkeyListener = NoHotkeys
speech._prepare_audio = lambda *_args: threading.Event().wait()
"""
_CHILD = _CHILD_STUBS + "daemon.run()\n"


def _child_loading_history(marker) -> str:
    """The same daemon, held inside _load_history once it has touched `marker`."""
    return _CHILD_STUBS + f"""
import pathlib


def load_history_slowly(_state):
    pathlib.Path({str(marker)!r}).touch()
    threading.Event().wait()


daemon._load_history = load_history_slowly
daemon.run()
"""


def _child_interrupted_with_a_late_submission(in_loop, outcome) -> str:
    """The same daemon stopped by Ctrl+C. Its capture loop touches `in_loop`;
    its final save first tries one more submission, then records whether
    that was refused in `outcome`."""
    return _CHILD_STUBS + f"""
import pathlib
import signal

from noisy_studio.listener.audio_guard import StampedFrames

signal.signal(signal.SIGINT, signal.default_int_handler)  # as in a terminal


class LoopFrames(StampedFrames):
    def get(self, timeout):
        pathlib.Path({str(in_loop)!r}).touch()
        return super().get(timeout)


final_save = daemon._save_history


def save_after_a_late_submission(state, last_saved=""):
    try:
        speech.submit(state, "Too late")
        late = "accepted"
    except speech.SpeechClosed:
        late = "refused"
    saved = final_save(state, last_saved)
    pathlib.Path({str(outcome)!r}).write_text(late)
    return saved


daemon.StampedFrames = LoopFrames
daemon._save_history = save_after_a_late_submission
daemon.run()
"""


def _wait_for_file(path, child: SimpleNamespace) -> None:
    deadline = time.monotonic() + 30
    while not path.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert path.exists(), child.log_path.read_text()[-2000:]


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
def child_config(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    return config


@pytest.fixture
def spawn_daemon(tmp_path, child_config):
    children = []

    def spawn(script: str) -> SimpleNamespace:
        children.append(_spawn(script, tmp_path, child_config))
        return children[-1]

    yield spawn
    for child in children:
        child.process.kill()
        child.process.wait(timeout=10)


@pytest.fixture
def child_daemon(spawn_daemon):
    child = spawn_daemon(_CHILD)
    _wait_until_serving(child.process, child.port, child.log_path)
    return child


def _spawn(script: str, tmp_path, config) -> SimpleNamespace:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    port = _free_port_pair()
    log_path = tmp_path / "daemon.log"
    # Keep the platform's audio environment (XDG_RUNTIME_DIR on Linux), but
    # none of this machine's Noisy Studio settings or keys.
    inherited = {
        key: value for key, value in os.environ.items()
        if not key.startswith("NOISY_STUDIO_") and key != "OPENAI_API_KEY"
    }
    env = {
        **inherited,
        "HOME": str(home),
        "NOISY_STUDIO_CONFIG_DIR": str(config),
        "NOISY_STUDIO_HOOK_LOG": str(config / "hooks.jsonl"),
        "NOISY_STUDIO_LISTENER_PORT": str(port),
    }
    with log_path.open("wb") as log:
        child = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=log, stderr=subprocess.STDOUT)
    return SimpleNamespace(process=child, port=port, config=config, log_path=log_path)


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


def test_restart_after_a_quit_keeps_settled_cards_settled_and_plays_the_restored_reply_once(
    monkeypatch, child_config, spawn_daemon, catch_up_audio,
):
    monkeypatch.setattr(daemon, "HISTORY_FILE", child_config / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", child_config / "pending.json")
    earlier = ListenerState()
    heard = earlier.create_utterance("claude", "played", status_code="played", text="An earlier reply")
    daemon._save_history(earlier)
    child = spawn_daemon(_CHILD)
    _wait_until_serving(child.process, child.port, child.log_path)

    def speak(body: dict) -> tuple[int, dict]:
        return _request(child.port, "POST", "/speak", {**body, "wait": False})

    # Dismissed in this run: only the exit save can keep it settled.
    assert speak({"text": "Dismiss me"}) == (200, {"queued": True})
    assert _request(child.port, "POST", "/skip-unheard", {}) == (200, {"skipped": 1})
    # The user replays a reply already heard; the quit comes before it plays.
    assert speak({"text": "An earlier reply", "card": False, "source_id": heard, "interrupt": False}) == (
        200, {"queued": True},
    )
    assert speak({"text": "Keep this reply"}) == (200, {"queued": True})
    child.process.send_signal(signal.SIGTERM)
    child.process.wait(timeout=10)
    restarted = spawn_daemon(_CHILD)
    _wait_until_serving(restarted.process, restarted.port, restarted.log_path)
    # Nothing plays at boot: in the child, a started playback never finishes synthesizing.
    after_boot = [(card["text"], card["status"]) for card in _request(restarted.port, "GET", "/utterances")[1]["utterances"]]
    restarted.process.send_signal(signal.SIGTERM)
    restarted.process.wait(timeout=10)

    settled = [("An earlier reply", "played"), ("Dismiss me", "skipped — dismissed by you")]
    assert (after_boot, _restart_and_catch_up_twice(catch_up_audio)) == (
        [*settled, ("Keep this reply", "unheard — daemon restarted")],
        ([*settled, ("Keep this reply", "played")], ["Keep this reply"]),
    )


def test_ctrl_c_refuses_a_late_submission_before_the_final_save_and_exits(
    monkeypatch, tmp_path, child_config, spawn_daemon,
):
    in_loop, outcome = tmp_path / "in-capture-loop", tmp_path / "late-submission"
    child = spawn_daemon(_child_interrupted_with_a_late_submission(in_loop, outcome))
    _wait_until_serving(child.process, child.port, child.log_path)
    assert _request(child.port, "POST", "/speak", {"text": "Keep this reply", "wait": False}) == (
        200, {"queued": True},
    )
    _wait_for_file(in_loop, child)

    child.process.send_signal(signal.SIGINT)
    _wait_for_file(outcome, child)
    returncode = child.process.wait(timeout=10)

    monkeypatch.setattr(daemon, "HISTORY_FILE", child_config / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", child_config / "pending.json")
    assert (outcome.read_text(), _restored_cards(), returncode) == ("refused", RECOVERABLE_REPLY, 0)


def test_sigterm_while_history_loads_leaves_the_saved_history_alone(
    monkeypatch, tmp_path, child_config, spawn_daemon,
):
    monkeypatch.setattr(daemon, "HISTORY_FILE", child_config / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", child_config / "pending.json")
    earlier = ListenerState()
    earlier.create_utterance("claude", "played", status_code="played", text="An earlier reply")
    daemon._save_history(earlier)
    marker = tmp_path / "loading-history"
    child = spawn_daemon(_child_loading_history(marker))
    deadline = time.monotonic() + 30
    while not marker.exists() and child.process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert marker.exists(), child.log_path.read_text()[-2000:]

    child.process.send_signal(signal.SIGTERM)
    child.process.wait(timeout=10)

    assert _restored_cards() == [("An earlier reply", "played")]


@pytest.fixture
def sigterm_disposition():
    original = signal.getsignal(signal.SIGTERM)
    yield
    signal.signal(signal.SIGTERM, original)


def test_run_puts_back_the_sigterm_handler_it_found(monkeypatch, sigterm_disposition):
    def handler_before_run(_signum, _frame):
        pass

    signal.signal(signal.SIGTERM, handler_before_run)
    during_run = []

    def run_loop(state, _config):
        daemon._install_quit_handler(state)
        during_run.append(signal.getsignal(signal.SIGTERM))

    monkeypatch.setattr(daemon, "_run", run_loop)

    daemon.run()

    assert (during_run[0] is handler_before_run, signal.getsignal(signal.SIGTERM) is handler_before_run) == (
        False, True,
    )
