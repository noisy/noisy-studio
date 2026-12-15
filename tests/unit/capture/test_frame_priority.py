"""Simultaneous controls, observed at the next real microphone callback."""

import json
from unittest.mock import call

import numpy as np
import pytest

from noisy_studio import providers
from noisy_studio.listener.capture import MIC_LEVEL_GAIN

from .replay import CONFIG, signal, silence


@pytest.mark.parametrize("mode", ["batch", "live", "fallback"])
@pytest.mark.parametrize("event", ["mute", "realtime", "device"])
def test_abort_beats_forced_end_and_leaves_next_turn_intact(replay, mode, event):
    def end(state):
        state.request_recording_abort()
        if event == "mute":
            state.set_user_muted(True)
        elif event == "realtime":
            state.route_to_realtime("agent1")
        else:
            state.set_input_device("mic2")

    def resume(state):
        assert not state.recording
        assert not state.recording_abort_pending
        assert [u["status"] for u in state.utterances()] == ["cancelled by you"]
        replay.archive.assert_not_called()
        replay.provider.transcribe.assert_not_called()
        replay.stream.finish.assert_not_called()
        if mode == "live":
            replay.stream.abort.assert_called_once_with()
        else:
            replay.stream.abort.assert_not_called()
        state.set_user_muted(False)
        state.route_to_realtime("")
        state.set_mode("batch")

    boundary, next_turn = signal(1, seed=2), signal(20, seed=3)
    state = replay.run(signal(20), end, boundary, resume, next_turn, silence(75), mode=mode)

    assert replay.batches == [next_turn.tobytes() + silence(67).tobytes()]
    assert [t.utterance_id for t in state.drain("agent1")] == [2]
    if event == "realtime":
        replay.realtime.feed.assert_called_once_with(boundary.tobytes(), CONFIG.sample_rate)
    else:
        replay.realtime.feed.assert_not_called()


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
        state.apply_tuning({"detection_mode": "ptt"})
        state.apply_tuning({"end_silence_ms": 600})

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


def test_abort_arriving_during_the_last_silence_frame_still_wins(replay, monkeypatch):
    from noisy_studio.listener.vad import UtteranceSegmenter

    feed = UtteranceSegmenter.feed

    def cancel_after_detection(segmenter, frame):
        audio = feed(segmenter, frame)
        if audio is not None:
            assert replay.state.recording
            replay.state.request_recording_abort()
        return audio

    monkeypatch.setattr(UtteranceSegmenter, "feed", cancel_after_detection)
    state = replay.run(signal(20), silence(75), mode="live")

    assert [u["status"] for u in state.utterances()] == ["cancelled by you"]
    assert not state.recording_abort_pending
    replay.stream.abort.assert_called_once_with()
    replay.stream.finish.assert_not_called()
    replay.archive.assert_not_called()


def test_abort_after_handoff_cancels_the_turn_in_recognition_not_the_following_one(replay):
    # Once recording ended, an abort reaches the words still in recognition (#27).
    def late_abort(*args):
        assert not replay.state.recording
        replay.state.request_recording_abort()
        return "first"

    replay.provider.transcribe.side_effect = late_abort

    def restart(state):
        assert not state.recording_abort_pending
        replay.provider.transcribe.side_effect = None
        state.set_user_muted(False)

    state = replay.run(
        signal(20), lambda s: s.set_user_muted(True), silence(1),
        restart, signal(20, seed=2), silence(75),
    )

    assert [u["status"] for u in state.utterances()] == ["cancelled by you", "ready — awaiting pickup"]
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert not state.recording_abort_pending


@pytest.mark.parametrize("realtime", [True, False], ids=["real-time session", "no session"])
def test_while_local_recognition_is_unready_the_meter_moves_and_real_time_gets_every_frame(
    replay, connect, monkeypatch, realtime,
):
    monkeypatch.setattr(providers, "direction_ready", lambda direction: False)
    meter = []

    def dashboard_meter(state):
        connection = connect()
        connection.request("GET", "/stream/mic")
        response = connection.getresponse()
        line = response.fp.readline().decode()
        connection.close()
        meter.append(json.loads(line.removeprefix("data: "))["level"])

    # A quiet constant frame stays below the meter's clamp, so the gain shows.
    quiet = np.full((1, CONFIG.frame_samples), 100, dtype=np.int16)
    talk, echo = signal(5, seed=2), signal(1, seed=3)
    state = replay.run(
        lambda s: s.route_to_realtime("agent1" if realtime else ""), quiet, dashboard_meter,
        talk, lambda s: s.set_paused(True), echo, dashboard_meter,
    )

    assert meter == [pytest.approx(100 / 32768 * MIC_LEVEL_GAIN), 0.0]
    delivered = [call(frame.tobytes(), CONFIG.sample_rate) for frame in (*quiet, *talk)] if realtime else []
    assert replay.realtime.feed.call_args_list == delivered
    assert (state.utterances(), state.recording) == ([], False)
