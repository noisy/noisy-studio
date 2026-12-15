"""A long message is handed out in parts while recording goes on (#38)."""

import pytest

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
