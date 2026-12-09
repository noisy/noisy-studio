"""Grok live owns the mic and one conversation's voice - without muting anything."""

import http.client
import json

import pytest

from noisy_studio import tts
from noisy_studio.listener import audio_cache, http_api, speech, state as state_module
from noisy_studio.listener.state import HANDED_TO_REALTIME, ListenerState


@pytest.fixture
def state():
    state = ListenerState()
    state.stopped = 0

    def stop():
        state.stopped += 1

    state.stop_playback = stop
    for key in ("mri", "other"):
        state.register_agent(key, key.upper())
    state.set_active_agent("mri")
    return state


def test_a_routed_conversation_is_handed_over_not_muted(state):
    state.route_to_realtime("mri")

    assert (state.realtime_agent, state.agent_mute_reason("mri"), state.silenced_agents, state.muted_agents) == (
        "mri", HANDED_TO_REALTIME, [], [])


def test_a_front_that_stops_reporting_gives_the_mic_back(state, monkeypatch):
    state.route_to_realtime("mri")

    monkeypatch.setattr(state_module, "REALTIME_ROUTE_FRESH_SECONDS", 0.0)

    assert (state.realtime_agent, state.agent_mute_reason("mri")) == ("", None)


def test_a_report_after_the_session_ended_does_not_claim_the_mic_back(state):
    state.route_to_realtime("mri")
    state.end_realtime_route("mri")

    state.refresh_realtime_route("mri")

    assert state.realtime_agent == ""


def test_an_old_front_stopping_late_does_not_end_the_next_session(state):
    state.route_to_realtime("mri")
    state.route_to_realtime("other")

    state.end_realtime_route("mri")

    assert state.realtime_agent == "other"


def test_the_routed_conversations_playing_clip_is_cut_and_kept_for_later(state):
    clip = state.create_utterance("claude", "playing…", agent="mri")
    state.set_playing_utterance_id(clip)

    state.route_to_realtime("mri")

    assert (state.stopped, state.utterances()[0]["status"]) == (1, f"unheard — {HANDED_TO_REALTIME}")


def test_speech_relayed_by_grok_settles_instead_of_waiting_unheard(state, monkeypatch):
    monkeypatch.setattr(speech, "_audio_cache", audio_cache.AudioCache(directory=None))
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)
    played = []

    async def fake_synthesize(text, voice, language, speed):
        return tts.SynthesizedAudio(b"mp3-bytes", "audio/mpeg", 0.0)

    async def fake_play(_state, _audio, _cached, _utterance_id):
        played.append(_utterance_id)

    monkeypatch.setattr(speech.tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(speech, "_play_audio", fake_play)
    state.route_to_realtime("mri")

    speech.submit(state, "Tests are green.", agent="mri").result(timeout=5)

    assert (played, state.utterances()[0]["status"]) == ([], f"skipped — {HANDED_TO_REALTIME}")


def _post(port, path, body):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("POST", path, body=json.dumps(body))
    response = connection.getresponse()
    return response.status, json.loads(response.read())


def test_the_front_takes_and_hands_back_the_route_over_http():
    state = ListenerState()
    server = http_api.start_http_api(state, 0)
    port = server.server_address[1]
    try:
        taken = _post(port, "/realtime/route", {"agent": "mri", "on": True})
        handed_back = _post(port, "/realtime/route", {"agent": "mri", "on": False})
        nameless = _post(port, "/realtime/route", {"on": True})
    finally:
        server.shutdown()

    assert (taken, handed_back, nameless[0]) == (
        (200, {"realtime_agent": "mri"}), (200, {"realtime_agent": ""}), 400)
