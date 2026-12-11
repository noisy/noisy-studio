import importlib
import json
from pathlib import Path

from noisy_studio.harness import delivery_log, hook_gateway
from noisy_studio.listener.state import ListenerState


def _hook_log(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "hooks"))
    log = importlib.import_module("_hook_log")
    path = tmp_path / "hooks.jsonl"
    monkeypatch.setenv("NOISY_STUDIO_HOOK_LOG", str(path))
    return log, path


def test_a_hook_leaves_each_step_it_reached_with_ids_but_no_words(monkeypatch, tmp_path):
    log, path = _hook_log(monkeypatch, tmp_path)
    log.begin({"hook_event_name": "PostToolUse", "tool_name": "Bash", "session_id": "0b6d8f67-7ffa-4d9b", "tool_input": {"command": "secret"}})
    log.note("drained", utterances=[16401])

    steps = [json.loads(line) for line in path.read_text().splitlines()]

    assert [(s["step"], s["event"], s["session"], s.get("utterances")) for s in steps] == [
        ("start", "PostToolUse", "0b6d8f67", None), ("drained", "PostToolUse", "0b6d8f67", [16401])]
    assert "secret" not in path.read_text()


def test_the_hook_trail_never_raises(monkeypatch, tmp_path):
    log, _ = _hook_log(monkeypatch, tmp_path)
    (tmp_path / "a-file").write_text("")
    monkeypatch.setenv("NOISY_STUDIO_HOOK_LOG", str(tmp_path / "a-file" / "hooks.jsonl"))

    log.note("start")  # a folder that cannot exist is swallowed


def test_the_daemon_trail_never_raises(monkeypatch):
    monkeypatch.setattr(delivery_log, "_get_logger", lambda: (_ for _ in ()).throw(OSError("disk full")))

    delivery_log.record("drain_handout", utterances=[1])


def test_the_daemon_records_a_stand_down_and_why(monkeypatch):
    recorded = []
    monkeypatch.setattr(delivery_log, "record", lambda kind, **fields: recorded.append((kind, fields["reason"])))
    state = ListenerState()

    hook_gateway.drain(state, "conversation-1", "listener-gone")

    assert recorded == [("drain_stand_down", "listener replaced or gone")]
