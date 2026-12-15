from unittest.mock import Mock

import pytest

from noisy_studio import providers
from noisy_studio.listener.state import ListenerState

from .replay import short_phrase, signal, silence


@pytest.mark.parametrize("mode", ["batch", "live", "fallback"])
def test_silence_finishes_one_turn_with_the_original_audio(replay, mode):
    speech = signal(20)
    state = replay.run(silence(4), speech, silence(75), mode=mode)

    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert not state.recording
    if mode == "live":
        replay.stream.finish.assert_called_once()
        assert replay.batches == []
        # The closing frame is in the batch WAV but never sent to the live stream.
        assert replay.streamed == silence(4).tobytes() + speech.tobytes() + silence(66).tobytes()
    else:
        assert replay.batches == [silence(4).tobytes() + speech.tobytes() + silence(67).tobytes()]
        assert not replay.streamed
    if mode == "batch":
        replay.provider.open_stream.assert_not_called()
    else:
        replay.provider.open_stream.assert_called_once()


def mute(state):
    state.set_user_muted(True)


@pytest.mark.parametrize("mode", ["batch", "live", "fallback"])
def test_mute_finishes_once_without_sending_muted_audio(replay, mode):
    speech = signal(20)
    state = replay.run(speech, mute, signal(5, seed=2), mode=mode)

    assert not state.recording
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    if mode == "live":
        replay.stream.finish.assert_called_once()
        assert replay.streamed == speech.tobytes()
        assert replay.batches == []
    else:
        assert replay.batches == [speech.tobytes()]


@pytest.mark.parametrize("mode", ["batch", "live", "fallback"])
@pytest.mark.parametrize("ending", ["silence", "mute", "demo"])
def test_only_an_open_stream_can_deliver_a_short_turn(replay, mode, ending):
    if ending == "demo":
        steps = (short_phrase(),)
    elif ending == "mute":
        steps = (signal(8), mute, silence(1))
    else:
        steps = (signal(8), silence(75))

    state = replay.run(*steps, mode=mode)

    assert not state.recording
    assert replay.batches == []
    if mode == "live":
        replay.stream.finish.assert_called_once()
        assert replay.streamed
        assert [t.text for t in state.drain("agent1")] == ["heard"]
    else:
        replay.stream.finish.assert_not_called()
        assert [u["status"] for u in state.utterances()] == ["dropped — too short"]
        assert state.drain("agent1") == []


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_switch_while_recognizing_keeps_original_recipient(replay, mode):
    def switch_then_reply(*args, **kwargs):
        assert replay.state.set_active_agent("agent2") == "agent2"
        return "for the first tab"

    replay.provider.transcribe.side_effect = switch_then_reply
    replay.stream.finish.side_effect = switch_then_reply
    state = replay.run(signal(20), silence(75), mode=mode)

    assert state.drain("agent2") == []
    assert [(t.addressee, t.text) for t in state.drain("agent1")] == [("agent1", "for the first tab")]


def test_delayed_result_still_belongs_to_first_turn_while_second_is_open(replay):
    pending = []
    replay.executor.submit.side_effect = lambda fn, *args: pending.append((fn, args))
    replay.provider.transcribe.side_effect = ["first", "second"]

    def complete_first(state):
        assert state.recording
        fn, args = pending.pop()
        fn(*args)
        assert state.recording

    state = replay.run(
        signal(20), silence(75), lambda s: s.set_active_agent("agent2"),
        signal(20, seed=2), complete_first, silence(75),
    )
    [(fn, args)] = pending
    fn(*args)

    assert [(t.utterance_id, t.text) for t in state.drain("agent1")] == [(1, "first")]
    assert [(t.utterance_id, t.text) for t in state.drain("agent2")] == [(2, "second")]


# Turn 2 has a 450 ms pause: long enough for smart_turn to end a turn, too
# short to end it on silence. Only the open turn's own stream may end it.
@pytest.mark.parametrize("ending", ["cancelled", "finished"])
@pytest.mark.parametrize("delivered", ["while idle", "as the next turn opens", "once the next card exists"])
def test_a_late_end_of_turn_from_the_previous_stream_cannot_shorten_the_next_turn(
    replay, monkeypatch, ending, delivered,
):
    streams = [Mock(spec=providers.STTStreamSession) for _ in range(3)]
    for stream in streams:
        stream.finish.return_value = "heard"
    replay.provider.open_stream.side_effect = streams

    def previous_streams_end_of_turn(state=None):
        replay.provider.open_stream.call_args_list[0].kwargs["on_turn_end"]()

    if delivered == "as the next turn opens":
        # Between the segmenter opening turn 2 and its card replacing turn 1's.
        create = ListenerState.create_utterance

        def create_after_the_signal(state, role, *args, **kwargs):
            if role == "user" and state.utterances():
                previous_streams_end_of_turn()
            return create(state, role, *args, **kwargs)

        monkeypatch.setattr(ListenerState, "create_utterance", create_after_the_signal)
    end = (lambda s: s.request_recording_abort(), silence(1)) if ending == "cancelled" else (silence(75),)
    idle = (previous_streams_end_of_turn,) if delivered == "while idle" else ()
    late = (previous_streams_end_of_turn,) if delivered == "once the next card exists" else ()

    state = replay.run(
        lambda s: s.apply_tuning({"smart_turn": 0.5}), signal(20), *end, *idle,
        signal(10, seed=2), *late, silence(15), signal(10, seed=3), silence(75), mode="live",
    )

    assert [u["status"] for u in state.utterances()][1:] == ["ready — awaiting pickup"]
    assert streams[1].finish.call_count == 1
