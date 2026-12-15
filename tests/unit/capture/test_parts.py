"""A long message is handed out in parts while recording goes on (#38)."""

from unittest.mock import Mock, call

import httpx
import pytest

from noisy_studio import providers
from noisy_studio.listener.vad import VadConfig

from .replay import CONFIG, signal, silence

# Parts of 300 ms: the 20 frames of continuous speech split once, at the
# 600 ms grace mark (part length + grace), with no pause to wait for.
SHORT_PARTS = VadConfig(part_ms=300, part_grace_ms=300)


def parts(state):
    return [(u.get("message_id"), u.get("part"), u.get("final"), u["agent"]) for u in state.utterances()]


@pytest.mark.parametrize("mode", ["batch", "live", "fallback"])
def test_a_long_message_reaches_recognition_in_parts_with_every_frame_once(replay, mode):
    speech = signal(30)

    state = replay.run(silence(4), speech, silence(75), mode=mode, config=SHORT_PARTS)

    assert parts(state) == [(1, 1, False, "agent1"), (1, 2, True, "agent1")]
    assert [t.text for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues) heard", "(part 2, final) heard"]
    # The cards keep the words alone; the marker is for the agent.
    assert [u["text"] for u in state.utterances()] == ["heard", "heard"]
    message = silence(4).tobytes() + speech.tobytes()
    if mode == "live":
        assert replay.stream.finish.call_count == 2
        # Each part's stream hears its own frames; the closing one goes to neither.
        assert replay.streamed == message + silence(66).tobytes()
        assert replay.provider.open_stream.call_count == 2
    else:
        assert b"".join(replay.batches) == message + silence(67).tobytes()
        assert len(replay.batches) == 2


def test_the_next_part_goes_to_the_conversation_the_message_started_in(replay):
    def switch_tab(state):
        assert state.set_active_agent("agent2") == "agent2"

    state = replay.run(signal(10), switch_tab, signal(20, seed=2), silence(75), config=SHORT_PARTS)

    assert ([agent for *_, agent in parts(state)], state.drain("agent2")) == (["agent1", "agent1"], [])


def test_a_message_shorter_than_a_part_carries_no_part_fields_and_no_marker(replay):
    state = replay.run(signal(20), silence(75), config=VadConfig(part_ms=CONFIG.max_utterance_ms))

    assert (parts(state), [t.text for t in state.drain("agent1")]) == ([(None, None, None, "agent1")], ["heard"])


def test_three_parts_mark_every_part_but_the_last_as_continuing(replay):
    state = replay.run(signal(50), silence(75), config=SHORT_PARTS)

    assert [t.text.split(")")[0] + ")" for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues)",
        "(part 2 of a longer message, continues)",
        "(part 3, final)",
    ]


def test_mute_ends_a_long_message_on_its_last_part(replay):
    state = replay.run(signal(30), lambda s: s.set_user_muted(True), silence(1), config=SHORT_PARTS)

    assert (parts(state), state.recording) == ([(1, 1, False, "agent1"), (1, 2, True, "agent1")], False)


def scratch(state):
    state.request_recording_abort()


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_scratch_on_a_later_part_keeps_the_parts_before_it(replay, mode):
    state = replay.run(signal(30), scratch, silence(75), mode=mode, config=SHORT_PARTS)

    assert [(u["part"], u["final"], u["status"]) for u in state.utterances()] == [
        (1, False, "ready — awaiting pickup"), (2, True, "cancelled by you")]
    # The agent gets part 1, then word that the message ends there.
    assert [t.text for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues) heard",
        "(part 2, final) [Noisy Studio: the user scratched this part. The message ends with the parts before it.]",
    ]
    if mode == "live":
        assert (replay.stream.finish.call_count, replay.stream.abort.call_count) == (1, 1)
    else:
        assert len(replay.batches) == 1


def test_a_last_part_without_words_still_ends_the_message_for_the_agent(replay):
    replay.provider.transcribe.side_effect = ["first half", ""]

    state = replay.run(signal(30), silence(75), config=SHORT_PARTS)

    assert [t.text for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues) first half",
        "(part 2, final) [Noisy Studio: this part held no words. The message ends with the parts before it.]",
    ]


def test_scratching_a_message_in_one_part_sends_nothing(replay):
    state = replay.run(signal(20), scratch, silence(75), config=SHORT_PARTS)

    assert state.drain("agent1") == []


def test_dictation_inserts_its_parts_in_order_with_no_marker(replay):
    def begin(state):
        state.set_dictation_session(1)
        state.refresh_ptt_hold()

    def end(state):
        state.set_dictation_session(0)
        state.release_ptt()

    replay.provider.transcribe.side_effect = ["first half", "second half"]
    state = replay.run(begin, signal(30), end, silence(1), config=SHORT_PARTS)

    assert replay.dictation.deliver.call_args_list == [call("first half", 1, 1), call("second half", 2, 1)]
    assert (state.drain("agent1"), [u["agent"] for u in state.utterances()]) == ([], ["", ""])


def test_in_live_mode_each_part_streams_its_own_frames_and_the_boundary_frame_once(replay):
    streams = [Mock(spec=providers.STTStreamSession), Mock(spec=providers.STTStreamSession)]
    for stream in streams:
        stream.finish.return_value = "heard"
    replay.provider.open_stream.side_effect = streams
    speech = signal(30)

    replay.run(silence(4), speech, silence(75), mode="live", config=SHORT_PARTS)

    sent = [b"".join(c.args[0] for c in stream.send.call_args_list) for stream in streams]
    # Part 1 is the first 20 frames (4 of pre-roll silence, 16 spoken); part
    # 2 opens on the 17th spoken frame. The message's closing frame goes to neither.
    assert sent == [silence(4).tobytes() + speech[:16].tobytes(), speech[16:].tobytes() + silence(66).tobytes()]


@pytest.mark.parametrize("failure", [httpx.ConnectTimeout("timed out"), providers.STTError("rejected")],
                         ids=["raw transport error", "recognizer error"])
def test_a_last_part_whose_recognition_fails_still_ends_the_message(replay, failure):
    replay.provider.transcribe.side_effect = ["first half", failure]

    state = replay.run(signal(30), silence(75), config=SHORT_PARTS)

    assert [u["status"] for u in state.utterances()] == ["ready — awaiting pickup", "transcription error"]
    assert [t.text for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues) first half",
        "(part 2, final) [Noisy Studio: this part could not be transcribed. The message ends with the parts before it.]",
    ]


def test_a_live_stream_that_fails_to_finish_settles_its_part(replay):
    replay.stream.finish.side_effect = ["first half", RuntimeError("socket closed")]

    state = replay.run(signal(30), silence(75), mode="live", config=SHORT_PARTS)

    assert [u["status"] for u in state.utterances()] == ["ready — awaiting pickup", "transcription error"]
    assert len(state.drain("agent1")) == 2


# Parts of 900 ms that split only after a pause: part 1 is 32 spoken frames
# and a 360 ms pause, part 2 opens on the next word. A 450 ms pause inside
# part 2 is long enough for smart_turn to close it, too short to end it on
# silence, and part 2 stays under a part's length, so it never splits.
PAUSED_PARTS = VadConfig(part_ms=900, part_grace_ms=60_000)


@pytest.mark.parametrize(("signalling_part", "before_split", "cards"), [
    (1, False, [(1, 1, False), (1, 2, True)]),
    (1, True, [(1, 1, False), (1, 2, True)]),
    (2, False, [(1, 1, False), (1, 2, True), (None, None, None)]),
], ids=["late signal from the part before", "the part before's signal in the pause before the split",
        "the open part's own signal"])
def test_only_the_open_parts_stream_can_close_it_at_a_turn_end(replay, signalling_part, before_split, cards):
    streams = [Mock(spec=providers.STTStreamSession) for _ in range(3)]
    for stream in streams:
        stream.finish.return_value = "heard"
    replay.provider.open_stream.side_effect = streams

    def turn_end_from_part(state):
        replay.provider.open_stream.call_args_list[signalling_part - 1].kwargs["on_turn_end"]()

    early, late = (turn_end_from_part, None) if before_split else (None, turn_end_from_part)
    steps = [lambda s: s.apply_tuning({"smart_turn": 0.5}), signal(32), early, silence(12), signal(5, seed=2),
             late, silence(15), signal(5, seed=3), silence(75)]
    state = replay.run(*filter(lambda step: step is not None, steps), mode="live", config=PAUSED_PARTS)

    assert [(u.get("message_id"), u.get("part"), u.get("final")) for u in state.utterances()] == cards


def test_a_lost_earlier_part_leaves_a_note_in_its_place(replay):
    replay.provider.transcribe.side_effect = [httpx.ReadTimeout("timed out"), "second half"]

    state = replay.run(signal(30), silence(75), config=SHORT_PARTS)

    assert [t.text for t in state.drain("agent1")] == [
        "(part 1 of a longer message, continues) [Noisy Studio: this part could not be transcribed. "
        "The rest of the message follows.]",
        "(part 2, final) second half",
    ]
