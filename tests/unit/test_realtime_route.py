"""Grok live owns the mic and one conversation's voice - without muting anything."""

import http.client
import json

import pytest

from noisy_studio import tts
from noisy_studio.listener import audio_cache, http_api, live_sessions, speech, state as state_module
from noisy_studio.listener.live_sessions import BriefResult
from noisy_studio.listener.state import HANDED_TO_REALTIME, LIVE_SESSION_ELSEWHERE, ListenerState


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

    assert (state.realtime_agent, state.agent_mute_reason("mri"), "mri" in state.silenced_agents, state.muted_agents) == (
        "mri", HANDED_TO_REALTIME, False, [])


def test_other_conversations_wait_while_a_live_session_talks_without_showing_as_muted(state):
    state.route_to_realtime("mri")
    state.create_utterance("claude", f"unheard — {LIVE_SESSION_ELSEWHERE}", text="Gotowe.", agent="other")

    assert (state.agent_mute_reason("other"), state.silenced_agents, state.queued_by_agent) == (
        LIVE_SESSION_ELSEWHERE, [], {"other": 1})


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


def test_speech_relayed_to_a_live_session_waits_for_it_instead_of_playing(state, monkeypatch, request):
    state.speech.cache = audio_cache.AudioCache(directory=None)
    request.addfinalizer(state.shutdown_speech)
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)
    played = []

    async def fake_synthesize(text, voice, language, speed):
        return tts.SynthesizedAudio(b"mp3-bytes", "audio/mpeg", 0.0)

    async def fake_play(_state, _audio, _cached, _utterance_id):
        played.append(_utterance_id)

    monkeypatch.setattr(speech.tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(speech, "_play_audio", fake_play)
    relayed = []
    state.relay_to_live_session = lambda agent, text, _ref: relayed.append((agent, text)) or True
    state.route_to_realtime("mri")

    speech.submit(state, "Tests are green.", agent="mri").result(timeout=5)

    assert (played, relayed, state.utterances()[0]["status"]) == (
        [], [("mri", "Tests are green.")], "queued — waiting for real-time")


@pytest.mark.parametrize(
    ("role", "speaker"),
    [pytest.param("daemon", None, id="noisy studio itself"), pytest.param("claude", "researcher", id="a subagent")],
)
def test_only_the_agents_own_speech_goes_to_its_live_session(state, monkeypatch, role, speaker, request):
    state.speech.cache = audio_cache.AudioCache(directory=None)
    request.addfinalizer(state.shutdown_speech)
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)

    async def fake_synthesize(text, voice, language, speed):
        return tts.SynthesizedAudio(b"mp3-bytes", "audio/mpeg", 0.0)

    async def fake_play(_state, _audio, _cached, _utterance_id):
        pass

    monkeypatch.setattr(speech.tts, "synthesize", fake_synthesize)
    monkeypatch.setattr(speech, "_play_audio", fake_play)
    relayed = []
    state.relay_to_live_session = lambda agent, text, _ref: relayed.append(text) or True
    state.route_to_realtime("mri")

    speech.submit(state, "Not an answer.", agent="mri", role=role, speaker=speaker).result(timeout=5)

    assert (relayed, state.utterances()[0]["status"]) == ([], f"unheard — {HANDED_TO_REALTIME}")


def _post(port, path, body):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("POST", path, body=json.dumps(body))
    response = connection.getresponse()
    return response.status, json.loads(response.read())


class FakeManager:
    available = True

    def __init__(self):
        self.calls = []

    def start(self, agent):
        self.calls.append(("start", agent))

    def stop(self, agent=None, reason="ended"):
        self.calls.append(("stop", agent))

    def stats(self):
        return None


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param({"agent": "mri", "on": True}, (200, [("start", "mri")]), id="start"),
        pytest.param({"agent": "mri", "on": False}, (200, [("stop", "mri")]), id="stop one"),
        pytest.param({"on": False}, (200, [("stop", None)]), id="stop all"),
        pytest.param({"on": True}, (400, []), id="no conversation"),
    ],
)
def test_the_dashboard_switch_drives_the_live_sessions(monkeypatch, body, expected):
    manager = FakeManager()
    monkeypatch.setattr(live_sessions, "MANAGER", manager)
    server = http_api.start_http_api(ListenerState(), 0)
    try:
        status, _answer = _post(server.server_address[1], "/realtime", body)
    finally:
        server.shutdown()

    assert (status, manager.calls) == expected



BRIEFED = {"delivered": True, "refused": False, "tokens": 1, "context_tokens": 900, "limit_tokens": 128_000,
           "id": "brief_1", "title": "plik"}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param({"agent": "mri", "text": "plik"}, (200, BRIEFED, False), id="brief"),
        pytest.param({"agent": "mri", "text": "plik", "large": True}, (200, BRIEFED, True), id="confirmed large"),
        pytest.param({"agent": "mri"}, (400, None, None), id="no text"),
    ],
)
def test_the_reasoning_model_briefs_its_session_over_http(monkeypatch, body, expected):
    class BriefManager(FakeManager):
        large = None

        def brief(self, agent, text, large=False, title=""):
            self.large = large
            return BriefResult(**BRIEFED)

    manager = BriefManager()
    monkeypatch.setattr(live_sessions, "MANAGER", manager)
    server = http_api.start_http_api(ListenerState(), 0)
    try:
        status, answer = _post(server.server_address[1], "/realtime/context", body)
    finally:
        server.shutdown()

    assert (status, answer if status == 200 else None, manager.large) == expected


def test_the_brief_tool_gets_the_conversations_identity_from_the_hook():
    from noisy_studio.harness.hook_common import IDENTITY_TOOLS

    assert [bool(IDENTITY_TOOLS.match(name)) for name in (
        "mcp__noisy-studio__brief_realtime", "mcp__plugin_noisy-studio_noisy-studio__brief_realtime",
        "mcp__noisy-studio__shell")] == [True, True, False]


def test_the_dashboard_forgets_a_brief_over_http(monkeypatch):
    class ForgetManager(FakeManager):
        def forget(self, agent, brief_id):
            return (agent, brief_id) == ("mri", "brief_1")

    monkeypatch.setattr(live_sessions, "MANAGER", ForgetManager())
    server = http_api.start_http_api(ListenerState(), 0)
    try:
        answers = [_post(server.server_address[1], "/realtime/context/forget", body)
                   for body in ({"agent": "mri", "id": "brief_1"}, {"agent": "mri"})]
    finally:
        server.shutdown()

    assert [(status, answer if status == 200 else None) for status, answer in answers] == [
        (200, {"forgotten": True}), (400, None)]
