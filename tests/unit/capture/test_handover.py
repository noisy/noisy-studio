"""Interruption at the boundary between playback and the next microphone frame."""

import http.client
import json
import threading

import pytest

from noisy_studio.listener.http_api import start_http_api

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


@pytest.fixture
def post(replay):
    """The dashboard and the phone: real requests to the replayed daemon's routes."""
    servers = []

    def _post(path, body=None):
        if not servers:
            servers.append(start_http_api(replay.state, 0))
        connection = http.client.HTTPConnection("127.0.0.1", servers[0].server_address[1], timeout=5)
        connection.request("POST", path, body=json.dumps(body or {}))
        response = connection.getresponse()
        assert response.status == 200
        return json.loads(response.read())

    yield _post
    for server in servers:
        threading.Thread(target=server.shutdown, daemon=True).start()


def player_killed_once(replay, owner):
    """The speech thread's answer to its player being killed (speech.py, the
    playback stage): a cut nobody recorded parks as plain unheard, then it
    lets go of the speaker. One player, so only the first stop kills it."""
    def react():
        replay.stop_playback.side_effect = None
        state = replay.state
        clip = state.utterances()[0]["id"]
        final_status = state.consume_interrupted(clip)
        state.update_utterance(clip, **(
            {"status": final_status} if final_status
            else {"status": "unheard — playback interrupted", "status_code": "unheard"}
        ))
        state.release_playback(clip, owner)
    replay.stop_playback.side_effect = react


@pytest.mark.parametrize("order", ["the press stops the player first", "capture records the clip first"])
def test_a_remote_push_to_talk_resumes_another_conversations_clip_exactly_once(replay, post, order):
    def press(state):
        play(state, "agent2")
        state.set_detection_mode("ptt")
        player_killed_once(replay, "agent2")
        if order == "capture records the clip first":
            state.refresh_ptt_hold()  # the held hotkey: capture cuts on the next frame
        else:
            post("/ptt", {"held": True})

    def late_press(state):
        if order == "capture records the clip first":
            state.release_ptt()
            post("/ptt", {"held": True})  # the phone's press lands after capture's cut

    speech = signal(20)
    state = replay.run(press, speech[:1], late_press, speech[1:], lambda s: post("/ptt", {"held": False}), silence(15))

    clip = state.utterances()[0]
    assert clip["status"] == "unheard — waiting — you were speaking"
    replay.submit_speech.assert_called_once_with(
        state, "reply", agent="agent2", card=False, source_id=clip["id"], automatic_resume=True,
    )
    assert replay.batches[0].startswith(speech.tobytes())


def test_a_clip_dismissed_with_the_stop_button_stays_dismissed_after_a_remote_press(replay, post):
    def stop_then_press(state):
        play(state, "agent2")
        state.set_detection_mode("ptt")
        player_killed_once(replay, "agent2")
        post("/interrupt")
        post("/ptt", {"held": True})

    state = replay.run(stop_then_press, signal(20), lambda s: post("/ptt", {"held": False}), silence(15))

    assert state.utterances()[0]["status"] == "skipped — stopped by you"
    replay.submit_speech.assert_not_called()
