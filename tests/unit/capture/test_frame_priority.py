"""Simultaneous controls, observed at the next real microphone callback."""

import pytest

from noisy_studio import providers

from .replay import CONFIG, signal, silence


@pytest.mark.parametrize("event", ["mute", "realtime"])
def test_forced_end_currently_precedes_pending_abort(replay, event):
    # Characterize the original order before changing it in #195.
    def end(state):
        state.request_recording_abort()
        if event == "mute":
            state.set_user_muted(True)
        else:
            state.route_to_realtime("agent1")

    speech, boundary = signal(20), signal(1, seed=2)
    state = replay.run(speech, end, boundary)

    assert replay.batches == [speech.tobytes()]
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert state.recording_abort_pending
    if event == "mute":
        replay.realtime.feed.assert_not_called()
    else:
        replay.realtime.feed.assert_called_once_with(boundary.tobytes(), CONFIG.sample_rate)


def test_abort_survives_echo_pause_and_beats_dictation_boundary(replay):
    def pause(state):
        state.set_paused(True)
        state.request_recording_abort()

    def dictate(state):
        assert state.recording and state.recording_abort_pending
        state.set_paused(False)
        state.set_dictation_session(1)
        state.refresh_ptt_hold()

    state = replay.run(signal(20), pause, silence(1), dictate, signal(1, seed=2), mode="live")

    assert not state.recording_abort_pending
    assert [u["status"] for u in state.utterances()] == ["cancelled by you"]
    replay.stream.abort.assert_called_once_with()
    replay.stream.finish.assert_not_called()
    replay.dictation.deliver.assert_not_called()


def test_unready_idle_defers_abort_until_first_eligible_frame(replay, monkeypatch):
    ready = False
    monkeypatch.setattr(providers, "direction_ready", lambda direction: ready)

    def enable(state):
        nonlocal ready
        assert state.recording_abort_pending
        assert not state.utterances()
        ready = True

    def check_idle(state):
        assert not state.recording_abort_pending
        assert not state.recording

    state = replay.run(
        lambda s: s.request_recording_abort(), signal(20), enable, silence(60), check_idle,
        signal(20, seed=2), silence(75),
    )
    assert [t.text for t in state.drain("agent1")] == ["heard"]


def test_open_turn_keeps_its_recognizer_when_readiness_changes(replay, monkeypatch):
    monkeypatch.setattr(providers, "direction_ready", lambda direction: not replay.state.recording)
    speech = signal(80)
    state = replay.run(speech, silence(75), signal(10, seed=2))

    assert not state.recording

    assert replay.batches == [speech.tobytes() + silence(67).tobytes()]
    assert [t.text for t in state.drain("agent1")] == ["heard"]


def test_ptt_ignores_idle_audio_holds_through_silence_and_keeps_release_audio(replay):
    def ptt(state):
        state.set_detection_mode("ptt")
        state.set_end_silence_ms(600)

    first, pause, last = signal(20, seed=2), silence(25), signal(4, seed=3)
    state = replay.run(
        ptt, signal(5), lambda s: s.refresh_ptt_hold(), first, pause,
        lambda s: s.release_ptt(), last, silence(15),
    )

    # Soft close waits for 14 quiet frames (420 ms), even after release.
    assert replay.batches == [first.tobytes() + pause.tobytes() + last.tobytes() + silence(14).tobytes()]
    assert not state.recording


def test_immediate_restart_after_abort_cannot_reuse_cancelled_audio(replay):
    first, second = signal(20), signal(20, seed=2)

    state = replay.run(first, lambda s: s.request_recording_abort(), silence(1), second, silence(75))

    assert replay.batches == [second.tobytes() + silence(67).tobytes()]
    assert [t.utterance_id for t in state.drain("agent1")] == [2]
