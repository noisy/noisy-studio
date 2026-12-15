"""Transport pause (POST /playback-pause) against a clip that is cut and
handed over (#214). The player and the listener each keep a pause; the next
clip must start unpaused whenever its predecessor's release arrives."""

import threading

import pytest

from noisy_studio.listener.state import ListenerState


def _start(state: ListenerState, agent: str, text: str) -> int:
    clip = state.create_utterance("claude", "queued", text=text, agent=agent)
    state.wait_for_user_silence(playback_id=clip)
    assert state.begin_playback(clip, agent)
    return clip


def _floor(state: ListenerState) -> dict:
    snapshot = state.turn_snapshot()
    return {key: snapshot[key] for key in ("turn", "listening", "playing_utterance_id", "playback_paused")}


@pytest.mark.parametrize("release", ["before the handoff", "before the start", "after the start"])
def test_the_clip_after_a_paused_one_plays_unpaused_whenever_the_old_one_releases(release):
    state = ListenerState()
    first = _start(state, "a1", "First")
    state.set_playback_paused(lambda: True)
    state.interrupt_playing_as_unheard("stopped by you", label="skipped")
    second = state.create_utterance("claude", "queued", text="Second", agent="a2")

    if release == "before the handoff":
        state.release_playback(first, "a1")
    state.wait_for_user_silence(playback_id=second)
    if release == "before the start":
        state.release_playback(first, "a1")
    assert state.begin_playback(second, "a2")
    if release == "after the start":
        state.release_playback(first, "a1")
    state.schedule_shutdown(0)

    assert (_floor(state), state.claim_scheduled_shutdown()) == (
        {"turn": {"state": "agent_speaking", "playback_active": True, "owner": "a2"},
         "listening": False, "playing_utterance_id": second, "playback_paused": False},
        False,
    )


def test_a_clip_that_takes_over_while_the_player_pauses_is_not_marked_paused():
    state = ListenerState()
    first = _start(state, "a1", "First")
    second = state.create_utterance("claude", "queued", text="Second", agent="a2")

    def cut_and_hand_over():
        state.interrupt_playing_as_unheard("stopped by you", label="skipped")
        state.release_playback(first, "a1")
        state.wait_for_user_silence(playback_id=second)
        state.begin_playback(second, "a2")

    successor = threading.Thread(target=cut_and_hand_over, daemon=True)

    def freeze_while_the_next_clip_races():
        successor.start()
        successor.join(0.2)  # it must wait for the record, not slip in before it
        return True

    state.set_playback_paused(freeze_while_the_next_clip_races)
    successor.join(5)

    assert _floor(state) == {
        "turn": {"state": "agent_speaking", "playback_active": True, "owner": "a2"},
        "listening": False, "playing_utterance_id": second, "playback_paused": False,
    }


def test_a_late_release_from_the_old_clip_leaves_the_next_clips_pause_alone():
    state = ListenerState()
    first = _start(state, "a1", "First")
    state.interrupt_playing_as_unheard("stopped by you", label="skipped")
    second = _start(state, "a2", "Second")
    state.set_playback_paused(lambda: True)

    state.release_playback(first, "a1")
    state.schedule_shutdown(0)

    assert (_floor(state), state.claim_scheduled_shutdown()) == (
        {"turn": {"state": "idle", "playback_active": False, "owner": None},
         "listening": True, "playing_utterance_id": second, "playback_paused": True},
        True,
    )
