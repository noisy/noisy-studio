import json
from pathlib import Path

import pytest

from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.utterance_status import stored_code

CASES = json.loads((Path(__file__).parents[1] / "fixtures/utterance-status.json").read_text())


@pytest.mark.parametrize("case", CASES)
def test_client_status_contract(case):
    assert stored_code(case) == case["expected"]


def test_recovery_uses_codes_and_keeps_transport_receipts_separate():
    state = ListenerState()
    state.load_utterances([
        {"id": 1, "role": "user", "status": "ready", "status_coded_text": "ready", "status_code": "delivered", "delivery_state": "sent"},
        {"id": 2, "role": "user", "status": "opaque", "status_coded_text": "opaque", "status_code": "transcribing"},
        {"id": 3, "role": "claude", "status": "opaque", "status_coded_text": "opaque", "status_code": "playing", "agent": "a1"},
        {"id": 4, "role": "claude", "status": "unheard", "status_coded_text": "unheard", "status_code": "played", "agent": "a1"},
    ])
    delivered, dropped, interrupted, played = state.utterances()
    assert (delivered["status"], delivered["status_code"], delivered["delivery_state"]) == ("ready", "delivered", "sent")
    assert dropped["status_code"] == "dropped"
    assert interrupted["status_code"] == "unheard"
    assert played["status_code"] == "played"
    assert state.queued_by_agent == {"a1": 1}
    assert not state.utterance_is_unheard(4)
    assert state.skip_unheard("a1") == 1


def test_replay_preserves_original_code_across_failure_and_restart():
    state = ListenerState()
    ref = state.create_utterance("claude", "heard once", status_code="played")
    state.begin_replay(ref)
    restored = ListenerState()
    restored.load_utterances(state.snapshot_utterances())
    state.update_utterance(ref, status="audio lost", status_code="error")
    for listener in (state, restored):
        card = listener.utterances()[0]
        assert (card["status"], card["status_code"]) == ("heard once", "played")


def test_uncoded_update_replaces_or_clears_previous_code():
    state = ListenerState()
    ref = state.create_utterance("user", "opaque", status_code="recording")
    state.update_utterance(ref, status="transcribing")
    assert state.utterances()[0]["status_code"] == "transcribing"
    state.update_utterance(ref, status="custom extension")
    assert "status_code" not in state.utterances()[0]


def test_old_daemon_editing_only_text_cannot_reopen_delivered_or_played_cards():
    state = ListenerState()
    state.create_utterance("user", "undelivered", agent="a1")
    state.create_utterance("claude", "queued", agent="a1")
    saved = state.snapshot_for_restart()
    user, reply = saved["conversations"]["a1"]
    # A downgrade edits text but carries all unknown fields through unchanged.
    user["status"] = "delivered to Claude"
    reply["status"] = "played"
    restored = ListenerState()
    restored.load_history(saved)
    assert [u["status_code"] for u in restored.utterances()] == ["delivered", "played"]
    assert restored.queued_by_agent == {}
    assert restored.skip_unheard("a1") == 0


def test_public_transitions_keep_the_code_bound_to_current_legacy_wording():
    state = ListenerState()

    def check(code):
        card = state.utterances()[-1]
        assert card["status"] == card["status_coded_text"]
        assert card["status_code"] == code == stored_code({"role": card["role"], "status": card["status"]})

    ref = state.create_utterance("user", "recording…")
    check("recording")
    state.update_transcription_partial(ref, "hello")
    check("transcribing")
    state.add_transcript("hello", ref)
    check("ready")
    state.drain()
    check("delivered")
    clip = state.create_utterance("claude", "queued", agent="a1")
    check("queued")
    state.set_playing_utterance_id(clip)
    assert state.begin_playback(clip, "a1")
    check("playing")
    state.interrupt_playing_as_unheard("interrupted")
    check("unheard")
    state.skip_unheard("a1")
    check("skipped")
    state.begin_replay(clip)
    check("queued")
    state.update_utterance(clip, status="error")
    check("skipped")


def test_a_stored_replay_whose_code_belongs_to_other_wording_settles_by_its_legacy_text():
    # An older daemon rewrote the settled wording and carried the old wording's code along (#200).
    state = ListenerState()
    state.load_utterances([{
        "id": 1, "role": "claude", "agent": "a1", "status": "queued — replay requested",
        "status_coded_text": "queued — replay requested", "status_code": "queued",
        "replay_settled_status": "played", "replay_settled_code": "skipped",
        "replay_coded_text": "skipped — dismissed by you",
    }])

    card = state.utterances()[0]

    assert (card["status"], card["status_code"]) == ("played", "played")
