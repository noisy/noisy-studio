"""Focus and ADHD: in Focus you hear only the conversation the mic is on."""

import http.client
import json

import pytest

from noisy_studio.listener import http_api
from noisy_studio.listener.state import ADHD, FOCUS, ListenerState


@pytest.fixture
def state():
    state = ListenerState()
    state.stopped = 0

    def stop():
        state.stopped += 1

    state.stop_playback = stop
    for key in ("a", "b", "c"):
        state.register_agent(key, key.upper())
    state.set_active_agent("a")
    return state


def _playing(state, agent):
    clip = state.create_utterance("claude", "playing…", agent=agent)
    state.set_playing_utterance_id(clip)
    return clip


def test_adhd_lets_every_conversation_speak(state):
    assert state.silenced_agents == []


def test_focus_silences_every_conversation_but_the_mics(state):
    state.set_listening_mode(FOCUS)

    assert (state.silenced_agents, state.agent_muted("a"), state.agent_mute_reason("b")) == (
        ["b", "c"], False, "focus on another conversation")


def test_in_focus_switching_mutes_the_one_you_leave_and_unmutes_the_one_you_enter(state):
    state.set_listening_mode(FOCUS)

    state.set_active_agent("b")

    assert state.silenced_agents == ["a", "c"]


def test_a_conversation_that_arrives_during_focus_is_silenced(state):
    state.set_listening_mode(FOCUS)

    state.register_agent("d", "D")

    assert state.agent_muted("d") is True


def test_focus_with_nobody_at_the_mic_silences_every_conversation(state):
    state.clear_active_agent()

    state.set_listening_mode(FOCUS)

    assert state.silenced_agents == ["a", "b", "c"]


def test_a_conversation_muted_by_hand_stays_muted_after_focus(state):
    state.set_agent_muted("c", True)

    state.set_listening_mode(FOCUS)
    state.set_listening_mode(ADHD)

    assert (state.muted_agents, state.silenced_agents) == (["c"], ["c"])


@pytest.mark.parametrize("clip_agent", ["a", None], ids=["its own clip", "an agent-less clip"])
def test_in_focus_the_conversation_you_leave_stops_mid_sentence_and_parks_unheard(state, clip_agent):
    state.set_listening_mode(FOCUS)
    clip = _playing(state, clip_agent)

    state.set_active_agent("b")

    assert (state.stopped, state.utterance_is_unheard(clip), state.playing_utterance_id) == (1, True, 0)


def test_in_adhd_switching_lets_the_clip_finish(state):
    clip = _playing(state, "a")

    state.set_active_agent("b")

    assert (state.stopped, state.playing_utterance_id) == (0, clip)


@pytest.mark.parametrize("clip_agent, cut", [("b", True), ("a", False)])
def test_turning_focus_on_cuts_only_another_conversations_clip(state, clip_agent, cut):
    clip = _playing(state, clip_agent)

    state.set_listening_mode(FOCUS)

    assert (state.stopped, state.utterance_is_unheard(clip)) == (int(cut), cut)


def test_an_unknown_mode_is_refused(state):
    with pytest.raises(ValueError):
        state.set_listening_mode("hyperfocus")


@pytest.fixture
def post(state, tmp_path, monkeypatch):
    monkeypatch.setattr(http_api, "SETTINGS_FILE", tmp_path / "settings.json")
    server = http_api.start_http_api(state, 0)

    def _post(body: dict) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("POST", "/listening-mode", body=json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield _post
    server.shutdown()


def test_the_mode_is_switched_over_http_and_kept_for_the_next_start(state, post, tmp_path):
    answer = post({"mode": "focus"})

    saved = json.loads((tmp_path / "settings.json").read_text())
    assert (answer, state.listening_mode, saved["listening_mode"]) == ((200, {"listening_mode": "focus"}), FOCUS, FOCUS)


def test_http_refuses_an_unknown_mode(state, post):
    status, _ = post({"mode": "hyperfocus"})

    assert (status, state.listening_mode) == (400, ADHD)
