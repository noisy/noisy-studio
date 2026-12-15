from unittest.mock import call

import pytest

from noisy_studio.listener.vad import UtteranceSegmenter

from .replay import CONFIG, signal, silence


def hold_during_playback(state):
    state.apply_tuning({"detection_mode": "ptt"})
    clip = state.create_utterance("claude", "playing…", text="reply", agent="agent1")
    state.set_playing_utterance_id(clip)
    state.set_paused(True)
    state.refresh_ptt_hold()


def test_push_to_talk_interrupts_playback_and_keeps_first_frame(replay):
    speech = signal(20)
    state = replay.run(hold_during_playback, speech, lambda s: s.release_ptt(), silence(15))

    replay.stop_playback.assert_called_once_with()
    assert state.utterances()[0]["status"] == "unheard — interrupted by push-to-talk"
    assert not state.recording
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert replay.batches[0].startswith(speech.tobytes())


def test_push_to_talk_never_overrides_explicit_mute(replay):
    state = replay.run(hold_during_playback, lambda s: s.set_user_muted(True), signal(20), mode="live")

    replay.stop_playback.assert_not_called()
    replay.provider.open_stream.assert_not_called()
    assert not state.recording
    assert [u["role"] for u in state.utterances()] == ["claude"]


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_cancel_discards_audio_and_aborts_an_open_stream(replay, mode):
    state = replay.run(signal(20), lambda s: s.request_recording_abort(), silence(75), mode=mode)

    assert not state.recording
    assert [u["status"] for u in state.utterances()] == ["cancelled by you"]
    assert not state.drain("agent1")
    assert replay.batches == []
    replay.stream.finish.assert_not_called()
    if mode == "live":
        replay.stream.abort.assert_called_once_with()


def test_dictation_boundaries_keep_both_audio_and_text_separate(replay):
    def begin(state):
        state.set_dictation_session(1)
        state.refresh_ptt_hold()

    def end(state):
        state.set_dictation_session(0)
        state.release_ptt()

    question, note = signal(20), signal(20, seed=2)
    replay.provider.transcribe.side_effect = ["to agent", "to editor"]
    state = replay.run(question, begin, silence(1), note, end, silence(1))

    assert replay.batches == [question.tobytes(), note.tobytes()]
    assert [t.text for t in state.drain("agent1")] == ["to agent"]
    replay.dictation.deliver.assert_called_once_with("to editor", 2, 1)
    assert not state.recording


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_realtime_takes_only_new_frames_and_finishes_previous_turn(replay, mode):
    question, realtime = signal(20), signal(5, seed=2)
    state = replay.run(question, lambda s: s.route_to_realtime("agent1"), realtime, mode=mode)

    assert not state.recording
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert replay.realtime.feed.call_args_list == [call(frame.tobytes(), CONFIG.sample_rate) for frame in realtime]
    if mode == "live":
        replay.stream.finish.assert_called_once()
        assert replay.streamed == question.tobytes()
    else:
        assert replay.batches == [question.tobytes()]


def test_mic_change_keeps_open_turn_and_starts_fresh_on_new_device(replay):
    first, stale, second = signal(20), signal(1, seed=2), signal(20, seed=3)
    replay.provider.transcribe.side_effect = ["first", "second"]

    state = replay.run(first, lambda s: s.set_input_device("mic2"), stale, second, silence(75))

    assert replay.batches == [first.tobytes(), second.tobytes() + silence(67).tobytes()]
    assert [t.text for t in state.drain("agent1")] == ["first", "second"]
    assert not state.recording


@pytest.mark.parametrize("consumed", ["on the next frame", "as the turn closes on silence"])
def test_a_discard_from_the_phone_is_logged_as_a_discard_not_as_the_cancel_hotkey(
    replay, post, monkeypatch, capsys, consumed,
):
    if consumed == "as the turn closes on silence":
        feed = UtteranceSegmenter.feed

        def discard_as_the_turn_ends(segmenter, frame):
            audio = feed(segmenter, frame)
            if audio is not None:
                post("/abort-recording")
            return audio

        monkeypatch.setattr(UtteranceSegmenter, "feed", discard_as_the_turn_ends)
        steps = (signal(20), silence(75))
    else:
        steps = (signal(20), lambda s: post("/abort-recording"), silence(75))

    state = replay.run(*steps, mode="live")

    assert [u["status"] for u in state.utterances()] == ["cancelled by you"]
    assert [e["detail"] for e in state.events_since(0) if e["kind"] in ("cancelled", "recording_done")] == [
        "utterance 1 scratched — discard request", "scratched — discard request"]
    assert "[recording] scratched — discard request" in capsys.readouterr().out
