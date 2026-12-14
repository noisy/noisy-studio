import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from noisy_studio.listener import daemon
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def history(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", tmp_path / "pending.json")
    state = ListenerState()
    card = state.create_utterance("user", "transcribing", agent="agent1")
    state.add_transcript("first", card)
    return state


def test_quiet_conversation_retries_until_saved_and_warns_once(history, monkeypatch):
    timer = Mock()
    timer.wait.side_effect = [False, False, False, False, StopIteration]
    monkeypatch.setattr(daemon, "threading", Mock(Event=Mock(return_value=timer)))
    attempts = []
    replace = Path.replace

    def recover_after_two_failures(source, target):
        if target == daemon.HISTORY_FILE:
            attempts.append(target)
            if len(attempts) <= 2:
                raise OSError("disk full")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", recover_after_two_failures)
    with pytest.raises(StopIteration):
        daemon._history_saver(history)

    restored = ListenerState()
    daemon._load_history(restored)
    warnings = [e for e in history.events_since(0) if e["kind"] == "history_save_error"]
    assert (len(attempts), len(warnings), [t.text for t in restored.drain("agent1")]) == (3, 1, ["first"])


def test_stale_pending_file_cannot_replay_a_delivered_message(history, monkeypatch):
    daemon._save_history(history)
    history.drain("agent1")
    replace = Path.replace

    def interrupt_legacy_write(source, target):
        if target == daemon.PENDING_FILE:
            raise OSError("interrupted")
        return replace(source, target)

    monkeypatch.setattr(Path, "replace", interrupt_legacy_write)
    daemon._save_history(history)
    restored = ListenerState()
    daemon._load_history(restored)

    assert restored.drain("agent1") == []
    assert restored.utterances()[0]["status"].startswith("delivered")


def test_old_two_file_save_still_recovers_pending_speech(history):
    daemon.HISTORY_FILE.write_text(json.dumps(history.snapshot_history()))
    daemon.PENDING_FILE.write_text(json.dumps(history.snapshot_transcripts()))

    restored = ListenerState()
    daemon._load_history(restored)

    assert [t.text for t in restored.drain("agent1")] == ["first"]


def test_speech_arriving_during_write_waits_for_the_next_snapshot(history, monkeypatch):
    replace = Path.replace

    def add_speech_after_history_write(source, target):
        result = replace(source, target)
        if target == daemon.HISTORY_FILE:
            card = history.create_utterance("user", "transcribing", agent="agent1")
            history.add_transcript("second", card)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", add_speech_after_history_write)
        saved = daemon._save_history(history)
    first = ListenerState()
    daemon._load_history(first)
    assert [t.text for t in first.drain("agent1")] == ["first"]
    assert [t["text"] for t in json.loads(daemon.PENDING_FILE.read_text())] == ["first"]

    daemon._save_history(history, saved)
    second = ListenerState()
    daemon._load_history(second)
    assert [t.text for t in second.drain("agent1")] == ["first", "second"]
