"""The daemon's live sessions against a fake provider and speaker, on a real ListenerState."""

import time

import numpy as np
import pytest

from noisy_studio.listener.live_sessions import CHUNK_SECONDS, IDLE_CLOSE_SECONDS, MAX_SESSION_SECONDS, LiveSessions
from noisy_studio.listener.state import ListenerState
from noisy_studio.realtime import prompts
from noisy_studio.realtime.events import AssistantTranscript, Closed, ReplyStarted, SpeechStarted, ToolCall, UserTranscript
from noisy_studio.realtime.provider import Capabilities


class FakeProviderSession:
    def __init__(self, config, on_event):
        self.config, self.on_event = config, on_event
        self.audio: list[bytes] = []
        self.calls = []

    def send_audio(self, pcm):
        self.audio.append(pcm)

    def add_context(self, text):
        self.calls.append(("context", text))

    def respond(self, tag):
        self.calls.append(("respond", tag))

    def tool_result(self, call_id, output):
        self.calls.append(("tool_result", call_id))

    def set_listening(self, on):
        self.calls.append(("listening", on))

    def update(self, *, voice=None, speed=None):
        self.calls.append(("update", voice, speed))

    def close(self):
        self.calls.append(("close",))


class FakeProvider:
    name = "grok"

    def __init__(self, input_rate=16_000, fail=None):
        self.capabilities = Capabilities(input_rate=input_rate, output_rate=24_000, context_limit_tokens=128_000,
                                         reports_usage=False, bills_open_minutes=True, usd_per_open_minute=0.08)
        self.fail = fail
        self.sessions: list[FakeProviderSession] = []

    def connect(self, config, on_event):
        if self.fail:
            raise RuntimeError(self.fail)
        session = FakeProviderSession(config, on_event)
        self.sessions.append(session)
        return session


class FakeSpeaker:
    def __init__(self, sample_rate):
        self.closed = False
        self.busy = False
        self.played_bytes = 0

    def play(self, pcm):
        pass

    def flush(self):
        pass

    def close(self):
        self.closed = True


def wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


@pytest.fixture
def daemon():
    state = ListenerState()
    state.register_agent("mri", "mri-research")
    state.set_active_agent("mri")
    provider = FakeProvider()
    speakers = []

    def speaker_factory(rate):
        speakers.append(FakeSpeaker(rate))
        return speakers[-1]

    manager = LiveSessions(provider_factory=lambda: provider, speaker_factory=speaker_factory)
    manager.bind(state, tick=False)
    return manager, state, provider, speakers


def _connected(provider):
    assert wait_until(lambda: provider.sessions), "the session never connected"
    return provider.sessions[0]


def test_starting_hands_the_mic_over_at_once_and_seeds_the_model_with_the_conversation(daemon):
    manager, state, provider, _speakers = daemon
    asked = state.create_utterance("user", "done", text="Czy testy przechodzą?", agent="mri")
    state.create_utterance("claude", "played", text="Tak, wszystkie.", agent="mri")
    assert asked

    manager.start("mri")
    routed_at_once = state.realtime_agent
    config = _connected(provider).config

    assert (routed_at_once, config.voice, "„mri-research”" in config.instructions, config.seed,
            [tool.name for tool in config.tools]) == (
        "mri", state.character("mri").get("voice") or "eve", True,
        "Krzysztof: Czy testy przechodzą?\nReasoning model: Tak, wszystkie.", [prompts.ASK_TOOL_NAME])


def test_mic_frames_go_out_in_100_ms_pieces_at_the_providers_rate(daemon):
    manager, _state, provider, _speakers = daemon
    provider.capabilities = Capabilities(input_rate=24_000, output_rate=24_000, context_limit_tokens=1,
                                         reports_usage=False, bills_open_minutes=True)
    manager.start("mri")
    session = _connected(provider)
    frame = np.zeros(480, dtype=np.int16).tobytes()  # 30 ms at 16 kHz

    for _ in range(10):  # 300 ms
        manager.feed(frame, 16_000)

    chunk_bytes = int(24_000 * CHUNK_SECONDS) * 2
    assert [len(chunk) >= chunk_bytes for chunk in session.audio] == [True, True]


def test_the_conversations_speech_is_relayed_to_its_live_session_only(daemon):
    manager, _state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    taken = manager.relay("mri", "Wszystko zielone.")
    elsewhere = manager.relay("other", "Nie do mnie.")

    assert (taken, elsewhere, session.calls) == (
        True, False, [("context", f"{prompts.ANSWER_LABEL} Wszystko zielone."), ("respond", "answer-1")])


def test_a_forwarded_question_lands_in_the_conversation_as_a_message(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    session.on_event(ToolCall("c1", prompts.ASK_TOOL_NAME, {"question": "Sprawdź logi."}))

    message = state.utterances("mri")[-1]
    assert (message["role"], "«Sprawdź logi.»" in message["text"], session.calls) == (
        "user", True, [("tool_result", "c1")])


def test_stopping_hands_the_mic_back_and_closes_the_provider_and_speaker(daemon):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    manager.stop()

    assert (state.realtime_agent, session.calls[-1], speakers[0].closed, manager.stats()) == ("", ("close",), True, None)


def test_a_session_the_provider_closed_is_cleaned_up_on_the_next_tick(daemon):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    _connected(provider).on_event(Closed("max_duration"))

    manager.tick()

    assert (state.realtime_agent, speakers[0].closed, manager.agent) == ("", True, "")


def test_a_failed_connection_gives_the_mic_back_and_says_why(daemon):
    manager, state, provider, _speakers = daemon
    provider.fail = "No xAI API key configured"

    manager.start("mri")

    assert wait_until(lambda: not manager.agent)
    assert (state.realtime_agent, any("No xAI API key configured" in event["detail"] for event in state.events_since(0))) == (
        "", True)


def test_the_meter_reports_the_session_context_minutes_and_cost(daemon):
    manager, _state, provider, _speakers = daemon
    manager.start("mri")
    _connected(provider)

    stats = manager.stats()

    assert ({key: stats[key] for key in ("agent", "context_limit_tokens")}, stats["context_tokens"] > 0) == (
        {"agent": "mri", "context_limit_tokens": 128_000}, True)


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


@pytest.mark.parametrize(
    ("talk_meanwhile", "advance", "reason"),
    [
        pytest.param(False, IDLE_CLOSE_SECONDS, "without speech", id="idle"),
        pytest.param(True, MAX_SESSION_SECONDS, "cap", id="cap even while talking"),
    ],
)
def test_a_session_closes_by_itself_when_idle_or_at_the_cap(talk_meanwhile, advance, reason):
    state = ListenerState()
    state.register_agent("mri", "mri-research")
    provider, clock = FakeProvider(), Clock()
    manager = LiveSessions(provider_factory=lambda: provider, speaker_factory=FakeSpeaker, clock=clock)
    manager.bind(state, tick=False)
    manager.start("mri")
    session = _connected(provider)

    clock.now += advance - 1
    if talk_meanwhile:
        session.on_event(SpeechStarted())
    manager.tick()
    still_open = manager.agent
    clock.now += 1
    manager.tick()

    assert (still_open, manager.agent, state.realtime_agent,
            any(reason in event["detail"] for event in state.events_since(0))) == ("mri", "", "", True)


def test_the_live_talk_is_recorded_in_the_conversation_and_seeds_the_next_session(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)
    session.on_event(UserTranscript("Jak idzie?"))
    session.on_event(ReplyStarted())
    session.on_event(AssistantTranscript("Dobrze, testy przechodzą."))
    manager.stop()

    manager.start("mri")
    next_seed = provider.sessions[-1].config.seed if wait_until(lambda: len(provider.sessions) == 2) else None

    records = [(u["role"], u["text"], u.get("live"), u["speaker"]) for u in state.utterances("mri")]
    assert (records, next_seed) == (
        [("user", "Jak idzie?", True, ""), ("claude", "Dobrze, testy przechodzą.", True, "Grok")],
        "Krzysztof: Jak idzie?\nReal-time model: Dobrze, testy przechodzą.")
