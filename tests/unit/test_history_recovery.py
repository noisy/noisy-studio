import json
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

from noisy_studio.harness.provider import Receipt, Speech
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


# --- a long message cut off by the exit (#38) ---------------------------------
CLOSING = ("(part 2, final) [Noisy Studio: this part was lost in a restart. "
           "The message ends with the parts before it.]")


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(daemon, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", tmp_path / "pending.json")


def long_message(last_status: str, last_code: str, *, final: bool | None, started_ago: float = 0.0,
                 first: str = "delivered"):
    """Part 1 said "continues" - delivered, still queued, or still being
    transcribed - and part 2 is in the given state at exit."""
    state = ListenerState()
    one = state.create_utterance("user", "recording…", status_code="recording", agent="agent1")
    state.update_utterance(one, message_id=one, part=1, final=False)
    if first == "transcribing":
        state.update_utterance(one, status="transcribing (Grok)…", status_code="transcribing")
    else:
        state.add_transcript("first half", one)
    if first == "delivered":
        state.drain("agent1")
    two = state.create_utterance("user", last_status, status_code=last_code, agent="agent1", message_id=one, part=2)
    if final is not None:
        state.update_utterance(two, final=final)
    if started_ago:
        state.update_utterance(two, started_at=time.time() - started_ago)
    return state, two


def restart(state: ListenerState, journaled: list[Speech] = ()) -> ListenerState:
    """Save, then boot as _run does: history and waiting transcripts, the
    providers' journals restored, then the cut-off messages closed."""
    daemon._save_history(state)
    restored = ListenerState()
    cut_off = daemon._load_history(restored)
    for speech in journaled:
        restored.restore_delivery(speech, Receipt(speech.utterance_id, speech.conversation, "queued"))
    daemon._close_cut_off_messages(restored, cut_off)
    return restored


@pytest.mark.parametrize(("status", "code", "final"), [
    ("recording…", "recording", None),
    ("transcribing (Grok)…", "transcribing", True),
], ids=["exit while the last part was recorded", "exit while the last part was transcribed"])
def test_a_long_message_cut_off_by_the_exit_is_closed_on_the_next_boot(files, status, code, final):
    state, last = long_message(status, code, final=final)

    restored = restart(state)

    card = next(u for u in restored.utterances() if u["id"] == last)
    assert ([t.text for t in restored.drain("agent1")], card["final"], card["status"]) == (
        [CLOSING], True, "dropped — daemon restart")


def test_a_queued_final_part_comes_back_instead_of_a_closing_note(files):
    state, last = long_message("transcribing (Grok)…", "transcribing", final=True)
    state.add_transcript("second half", last)

    restored = restart(state)

    assert [t.text for t in restored.drain("agent1")] == ["(part 2, final) second half"]


def test_a_final_part_a_journal_brings_back_comes_instead_of_a_closing_note(files):
    # It finished transcribing after the exit's save: the saved card still
    # says transcribing, but the provider journal has the part.
    state, last = long_message("transcribing (Grok)…", "transcribing", final=True)
    journaled = Speech(last, "agent1", "(part 2, final) second half", time.time())

    restored = restart(state, [journaled])

    assert [t.text for t in restored.drain("agent1")] == ["(part 2, final) second half"]


@pytest.mark.parametrize("first", ["delivered", "queued"])
def test_the_closing_note_is_sent_once_across_restarts(files, first):
    state, _last = long_message("recording…", "recording", final=None, first=first)

    second_boot = restart(restart(state))

    part_one = [] if first == "delivered" else ["(part 1 of a longer message, continues) first half"]
    assert [t.text for t in second_boot.drain("agent1")] == [*part_one, CLOSING]


def test_no_note_when_no_part_reached_the_agent(files):
    state, last = long_message("recording…", "recording", final=None, first="transcribing")

    restored = restart(state)

    card = next(u for u in restored.utterances() if u["id"] == last)
    assert (restored.drain("agent1"), card["final"]) == ([], True)


def test_a_day_old_cut_off_message_settles_without_a_note(files):
    state, last = long_message("recording…", "recording", final=None, started_ago=2 * 24 * 3600)

    restored = restart(state)

    card = next(u for u in restored.utterances() if u["id"] == last)
    assert (restored.drain("agent1"), card["final"]) == ([], True)


def test_a_malformed_part_in_the_saved_history_never_stops_the_boot(files):
    saved = {"version": 2, "sequence": 2, "conversations": {"agent1": [
        {"id": 1, "role": "user", "status": "recording…", "text": "", "agent": "agent1", "part": "two", "message_id": "x"},
        {"id": 2, "role": "user", "status": "recording…", "text": "", "agent": "agent1", "part": 2, "message_id": None},
    ]}}
    daemon.HISTORY_FILE.write_text(json.dumps(saved))

    restored = ListenerState()
    daemon._close_cut_off_messages(restored, daemon._load_history(restored))

    assert ([u["status"] for u in restored.utterances()], restored.drain("agent1")) == (
        ["dropped — daemon restart"] * 2, [])
