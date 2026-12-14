"""Interruption at the boundary between playback and the next microphone frame."""

import pytest

from .replay import signal, silence


def play(state, owner):
    clip = state.create_utterance("claude", "playing…", text="reply", agent=owner)
    state.set_playing_utterance_id(clip)
    state.set_paused(True)


def test_auto_keeps_open_turn_but_excludes_echo_even_with_a_key_lease(replay):
    def begin_echo(state):
        play(state, "agent1")
        state.refresh_ptt_hold()

    before, echo, after = signal(20), signal(10, seed=2), signal(20, seed=3)
    state = replay.run(before, begin_echo, echo, lambda s: s.set_paused(False), after, silence(75))

    replay.stop_playback.assert_not_called()
    assert replay.batches == [before.tobytes() + after.tobytes() + silence(67).tobytes()]
    assert [t.text for t in state.drain("agent1")] == ["heard"]


def test_echo_tail_without_a_clip_releases_first_frame_without_reporting_a_cut(replay):
    def hold(state):
        state.set_paused(True)
        state.set_detection_mode("ptt")
        state.refresh_ptt_hold()

    speech = signal(20)
    state = replay.run(hold, speech, lambda s: s.release_ptt(), silence(15))

    replay.stop_playback.assert_called_once_with()
    assert replay.batches[0].startswith(speech.tobytes())
    assert not any(e["kind"] == "barge_in" for e in state.events_since(0))


def test_mute_during_playback_stop_blocks_the_very_same_frame(replay):
    def hold(state):
        play(state, "agent1")
        state.set_detection_mode("ptt")
        state.refresh_ptt_hold()

    def unmute(state):
        assert state.user_muted
        assert state.mic_level == 0
        assert [u["role"] for u in state.utterances()] == ["claude"]
        state.set_user_muted(False)

    replay.stop_playback.side_effect = lambda: replay.state.set_user_muted(True)
    muted, speech = signal(1), signal(20, seed=2)
    replay.run(hold, muted, unmute, speech, lambda s: s.release_ptt(), silence(15), mode="live")

    # The muted frame must not leak into the next utterance through pre-roll.
    assert replay.streamed.startswith(speech.tobytes())


@pytest.mark.parametrize(("owner", "dictating", "resume"), [
    ("agent2", False, True),
    ("agent1", True, True),
    ("", True, False),  # A card without an owner has no conversation to resume.
])
def test_interrupted_clip_resumes_only_for_an_identified_non_addressee(replay, owner, dictating, resume):
    def hold(state):
        play(state, owner)
        if dictating:
            state.set_dictation_session(1)
        else:
            state.set_detection_mode("ptt")
        state.refresh_ptt_hold()

    def release(state):
        state.release_ptt()
        state.set_dictation_session(0)

    speech = signal(20)
    state = replay.run(hold, speech, release, silence(15))

    replay.stop_playback.assert_called_once_with()
    assert replay.batches[0].startswith(speech.tobytes())
    clip = state.utterances()[0]
    if resume:
        assert clip["status"] == "unheard — waiting — you were speaking"
        replay.submit_speech.assert_called_once_with(
            state, "reply", agent=owner, card=False, source_id=clip["id"], automatic_resume=True,
        )
    else:
        assert clip["status"] == "unheard — interrupted by push-to-talk"
        replay.submit_speech.assert_not_called()
