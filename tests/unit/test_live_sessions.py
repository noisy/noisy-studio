"""The daemon's live sessions against a fake provider and speaker, on a real ListenerState."""

import threading
import time

import numpy as np
import pytest

from noisy_studio.listener.live_sessions import (
    CHUNK_SECONDS,
    CLOSE_WARNING_SECONDS,
    DELIVERY_PAUSE_SECONDS,
    MAX_SESSION_SECONDS,
    SEED_LIVE_ITEMS,
    UNVOICED_STATUS,
    LiveSessions,
    seed_text,
)
from noisy_studio.listener.state import REALTIME_DELIVERY_PAUSES, REALTIME_IDLE_MINUTES_DEFAULT, ListenerState
from noisy_studio.realtime import prompts
from noisy_studio.realtime.audio import CLOSED_TONES_HZ, chime_pcm
from noisy_studio.realtime.events import (
    AssistantTranscript,
    Closed,
    ReplyDone,
    ReplyStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    UserTranscript,
)
from noisy_studio.realtime.provider import Capabilities

IDLE_SECONDS = REALTIME_IDLE_MINUTES_DEFAULT * 60


class FakeProviderSession:
    def __init__(self, config, on_event):
        self.config, self.on_event = config, on_event
        self.audio: list[bytes] = []
        self.calls = []

    def send_audio(self, pcm):
        self.audio.append(pcm)

    def add_context(self, text, item_id=None):
        self.calls.append(("context", text))

    def remove_context(self, item_id):
        self.calls.append(("forget", item_id))

    def respond(self, tag):
        self.calls.append(("respond", tag))

    def tool_result(self, call_id, output):
        self.calls.append(("tool_result", call_id))

    def set_listening(self, on):
        self.calls.append(("listening", on))

    def cancel(self):
        self.calls.append(("cancel",))

    def update(self, *, voice=None, speed=None, language=None, instructions=None, end_silence_ms=None):
        if instructions:
            self.calls.append(("instructions", instructions))
        elif end_silence_ms is not None:
            self.calls.append(("end_silence", end_silence_ms))
        else:
            self.calls.append(("update", voice, speed, language))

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
        self.played = getattr(self, "played", []) + [pcm]

    def flush(self):
        pass

    def follow_default_output(self):
        return False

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
    state.set_active_input_device("Jabra Link 380")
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
        "Krzysztof: Czy testy przechodzą?\nReasoning model: Tak, wszystkie.",
        [prompts.ASK_TOOL_NAME, prompts.REQUEST_CONTEXT_TOOL_NAME, prompts.FORGET_CONTEXT_TOOL_NAME])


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


@pytest.mark.parametrize(("follow", "note"), [
    (lambda: True, "real-time voice moved to the Mac's new default output"),
    (lambda: (_ for _ in ()).throw(RuntimeError("Error opening RawOutputStream")),
     "real-time voice stayed on its output: Error opening RawOutputStream"),
])
def test_the_voice_follows_the_macs_default_output_and_a_device_that_will_not_open_ends_nothing(daemon, follow, note):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    _connected(provider)
    speakers[0].follow_default_output = follow

    manager.tick()

    assert (note in [event["detail"] for event in state.events_since(0)], manager.agents) == (True, ["mri"])


def test_a_session_the_provider_closed_is_cleaned_up_with_the_ended_cue(daemon):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    _connected(provider).on_event(Closed("max_duration"))

    manager.tick()

    assert (state.realtime_agent, manager.agents, speakers[0].played[-1] == chime_pcm(24_000, CLOSED_TONES_HZ),
            wait_until(lambda: speakers[0].closed)) == ("", [], True, True)


def test_a_failed_connection_gives_the_mic_back_and_says_why(daemon):
    manager, state, provider, _speakers = daemon
    provider.fail = "No xAI API key configured"

    manager.start("mri")

    # The warning is the last step, so everything else is done once it shows.
    assert wait_until(lambda: any("No xAI API key configured" in event["detail"] for event in state.events_since(0)))
    assert (manager.agents, state.realtime_agent) == ([], "")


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
        pytest.param(False, IDLE_SECONDS, "without use", id="idle"),
        pytest.param(True, MAX_SESSION_SECONDS, "cap", id="cap even while talking"),
    ],
)
def test_a_session_closes_by_itself_when_idle_or_at_the_cap(talk_meanwhile, advance, reason):
    state = ListenerState()
    state.set_active_input_device("Jabra Link 380")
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
    still_open = manager.agents
    clock.now += 1
    manager.tick()

    assert (still_open, manager.agents, state.realtime_agent,
            any(reason in event["detail"] for event in state.events_since(0))) == (["mri"], [], "", True)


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

    records = [(u["role"], u["text"], u.get("live"), u["speaker"], u["status"]) for u in state.utterances("mri")]
    assert (records, next_seed) == (
        [("user", "Jak idzie?", True, "", "delivered — to real-time"),
         ("claude", "Dobrze, testy przechodzą.", True, "Real-time", "played — real-time")],
        "Krzysztof: Jak idzie?\nReal-time model: Dobrze, testy przechodzą.")



@pytest.fixture
def two_conversations():
    state = ListenerState()
    state.set_active_input_device("Jabra Link 380")
    for key in ("mri", "gog"):
        state.register_agent(key, f"{key}-work")
    state.set_active_agent("mri")
    providers, clock = [], Clock()

    def provider_factory():
        providers.append(FakeProvider())
        return providers[-1]

    manager = LiveSessions(provider_factory=provider_factory, speaker_factory=FakeSpeaker, clock=clock)
    manager.bind(state, tick=False)
    return manager, state, providers, clock


def _session_of(providers, index):
    assert wait_until(lambda: len(providers) > index and providers[index].sessions)
    return providers[index].sessions[0]


def _listening(session):
    return [call[1] for call in session.calls if call[0] == "listening"]


def test_a_second_session_takes_the_mic_and_parks_the_first(two_conversations):
    manager, state, providers, _clock = two_conversations
    manager.start("mri")
    first = _session_of(providers, 0)

    manager.start("gog")
    second = _session_of(providers, 1)

    assert (state.active_agent, state.realtime_agent, _listening(first), _listening(second),
            {agent: report["state"] for agent, report in manager.sessions().items()}) == (
        "gog", "gog", [False], [], {"mri": "parked", "gog": "live"})


def test_the_mic_follows_the_selected_conversation_between_sessions_and_away_from_them(two_conversations):
    manager, state, providers, _clock = two_conversations
    manager.start("mri")
    manager.start("gog")
    first = _session_of(providers, 0)
    state.register_agent("docs", "docs")

    state.set_active_agent("mri")
    manager.tick()
    back_on_first = (state.realtime_agent, _listening(first)[-1])
    state.set_active_agent("docs")
    manager.tick()

    assert (back_on_first, state.realtime_agent, sorted(manager.agents),
            {agent: report["state"] for agent, report in manager.sessions().items()}) == (
        ("mri", True), "", ["gog", "mri"], {"mri": "parked", "gog": "parked"})


def test_an_answer_for_a_parked_session_waits_and_is_voiced_on_return(two_conversations):
    manager, state, providers, _clock = two_conversations
    manager.start("mri")
    first = _session_of(providers, 0)
    manager.start("gog")

    manager.relay("mri", "Gotowe.")
    while_parked = [call for call in first.calls if call[0] in ("context", "respond")]
    state.set_active_agent("mri")
    manager.tick()

    assert (while_parked, [call for call in first.calls if call[0] in ("context", "respond")]) == (
        [], [("context", f"{prompts.ANSWER_LABEL} Gotowe."), ("respond", "answer-1")])


def test_an_idle_session_is_warned_once_with_a_chime_and_keep_open_starts_the_limit_over(two_conversations):
    manager, state, providers, clock = two_conversations
    manager.start("mri")
    _session_of(providers, 0)
    speaker = None

    clock.now += IDLE_SECONDS - CLOSE_WARNING_SECONDS
    manager.tick()
    manager.tick()
    closing_in = manager.sessions()["mri"]["closing_in"]
    manager.keep_open("mri")
    clock.now += IDLE_SECONDS - 1
    manager.tick()

    speaker = manager._sessions["mri"].speaker
    assert (closing_in, speaker.played.count(chime_pcm(24_000)), manager.agents,
            manager.sessions()["mri"]["closing_in"]) == (CLOSE_WARNING_SECONDS, 2, ["mri"], 1)


def test_at_pauses_the_live_talk_goes_to_the_reasoning_model_in_one_batch(two_conversations):
    manager, state, providers, clock = two_conversations
    state.apply_tuning({"realtime_delivery": REALTIME_DELIVERY_PAUSES})
    manager.start("mri")
    session = _session_of(providers, 0)
    session.on_event(UserTranscript("Jak idzie?"))
    session.on_event(ReplyStarted())
    session.on_event(AssistantTranscript("Dobrze."))
    session.on_event(ReplyDone())
    before_the_pause = len(state.utterances("mri"))

    clock.now += DELIVERY_PAUSE_SECONDS
    manager.tick()
    manager.tick()

    digests = [u["text"] for u in state.utterances("mri") if u["role"] == "user" and not u.get("live")]
    assert (before_the_pause, len(digests), "Krzysztof: Jak idzie?\nReal-time model: Dobrze." in digests[0]) == (
        2, 1, True)


def test_an_answer_a_session_never_voiced_goes_back_to_catch_up_when_it_ends(two_conversations):
    manager, state, providers, _clock = two_conversations
    manager.start("mri")
    _session_of(providers, 0)
    manager.start("gog")  # mri's session waits parked
    answer = state.create_utterance("claude", "queued", text="Gotowe.", agent="mri")

    manager.relay("mri", "Gotowe.", answer)
    manager.stop("mri")

    assert state.utterances("mri")[-1]["status"] == UNVOICED_STATUS


def test_at_pauses_a_batch_with_only_the_models_words_is_not_sent_back(two_conversations):
    manager, state, providers, clock = two_conversations
    state.apply_tuning({"realtime_delivery": REALTIME_DELIVERY_PAUSES})
    manager.start("mri")
    session = _session_of(providers, 0)
    session.on_event(ReplyStarted())
    session.on_event(AssistantTranscript("Poprawka: testów jest 816."))
    session.on_event(ReplyDone())

    clock.now += DELIVERY_PAUSE_SECONDS
    manager.tick()

    assert [u for u in state.utterances("mri") if u["role"] == "user"] == []


def test_a_long_live_talk_does_not_crowd_the_conversation_out_of_the_seed():
    conversation = [{"role": "user", "text": "Zadanie: napraw logowanie."},
                    {"role": "claude", "text": "Naprawione w auth.py."}]
    live_talk = [{"role": "user", "text": f"zdanie {n}", "live": True} for n in range(100)]

    seed = seed_text(conversation + live_talk)

    assert (seed.splitlines()[:2], len(seed.splitlines())) == (
        ["Krzysztof: Zadanie: napraw logowanie.", "Reasoning model: Naprawione w auth.py."], 2 + SEED_LIVE_ITEMS)



def test_muting_all_agents_pauses_the_live_session_until_unmuted(two_conversations):
    manager, state, providers, _clock = two_conversations
    manager.start("mri")
    _session_of(providers, 0)

    state.set_voice_muted(True)
    manager.tick()
    while_muted = (state.realtime_agent, manager.sessions()["mri"]["state"])
    state.set_voice_muted(False)
    manager.tick()

    assert (while_muted, state.realtime_agent, manager.sessions()["mri"]["state"]) == (("", "parked"), "mri", "live")



def test_a_start_that_cannot_open_the_speaker_says_why_and_leaves_no_session():
    state = ListenerState()
    state.set_active_input_device("Jabra Link 380")
    state.register_agent("mri", "mri-research")

    def no_speaker(_rate):
        raise RuntimeError("Error opening RawOutputStream")

    manager = LiveSessions(provider_factory=FakeProvider, speaker_factory=no_speaker)
    manager.bind(state, tick=False)

    with pytest.raises(RuntimeError):
        manager.start("mri")

    assert (manager.agents, state.realtime_agent,
            any("Error opening RawOutputStream" in event["detail"] for event in state.events_since(0))) == ([], "", True)



def test_a_forwarded_question_seeds_as_the_question_and_talk_batches_are_left_out():
    relay = prompts.REASONING_RELAY.format(provider="Grok", question="Czy testy przechodzą?")
    digest = prompts.LIVE_TALK_DIGEST.format(provider="Grok", talk="Krzysztof: hej")

    seed = seed_text([{"role": "user", "text": relay}, {"role": "user", "text": digest},
                      {"role": "claude", "text": "Tak."}])

    assert seed == "Krzysztof: Czy testy przechodzą?\nReasoning model: Tak."


def test_an_answer_relayed_through_speech_waits_then_settles_when_voiced_or_returns_when_not(monkeypatch, two_conversations, request):
    """The real path: speech.submit -> relay -> the session -> back to the card."""
    from noisy_studio import tts
    from noisy_studio.listener import audio_cache, speech

    manager, state, providers, _clock = two_conversations
    state.speech.cache = audio_cache.AudioCache(directory=None)
    request.addfinalizer(state.shutdown_speech)
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)
    rendered = []

    async def fake_synthesize(text, voice, language, speed):
        rendered.append(text)
        return tts.SynthesizedAudio(b"mp3", "audio/mpeg", 0.0)

    monkeypatch.setattr(speech.tts, "synthesize", fake_synthesize)
    manager.start("mri")
    session = _session_of(providers, 0)
    manager.start("gog")  # mri's session waits parked

    speech.submit(state, "Pierwsza.", agent="mri").result(timeout=5)
    speech.submit(state, "Druga.", agent="mri").result(timeout=5)
    waiting = [u["status"] for u in state.utterances("mri")]
    state.set_active_agent("mri")
    manager.tick()  # mri takes the mic back: the first answer is voiced
    session.on_event(ReplyStarted("answer-1"))
    session.on_event(ReplyDone("answer-1"))
    manager.stop("mri")  # the second never was
    assert state.speech.ahead.drain(5)

    # Only the answer back in catch-up gets the daemon's own TTS, ahead.
    assert (waiting, [u["status"] for u in state.utterances("mri")], rendered) == (
        ["queued — waiting for real-time"] * 2,
        ["played — voiced by real-time", UNVOICED_STATUS],
        ["Druga."])



def test_no_session_starts_while_no_microphone_is_open():
    state = ListenerState()
    state.register_agent("mri", "mri-research")
    speakers = []
    manager = LiveSessions(provider_factory=FakeProvider, speaker_factory=lambda rate: speakers.append(rate))
    manager.bind(state, tick=False)

    with pytest.raises(RuntimeError):
        manager.start("mri")

    assert (speakers, manager.agents, any("no microphone is open" in e["detail"] for e in state.events_since(0))) == (
        [], [], True)



def test_captions_update_one_record_and_the_session_follows_the_settings_language(daemon):
    manager, state, provider, _speakers = daemon
    state.set_language("pl")
    manager.start("mri")
    session = _connected(provider)
    session.on_event(SpeechStarted())
    session.on_event(UserTranscript("Opisz", "item-1", final=False))
    session.on_event(UserTranscript("Opisz mi parkowanie.", "item-1", final=False))
    caption = [(u["status"], u["text"]) for u in state.utterances("mri") if u.get("live")]
    session.on_event(SpeechStopped())
    session.on_event(UserTranscript("Opisz mi parkowanie.", "item-1", final=True))

    state.set_language("en")
    manager.tick()

    assert (session.config.language, caption, [(u["status"], u["text"]) for u in state.utterances("mri") if u.get("live")],
            [call for call in session.calls if call[0] == "update"]) == (
        "pl", [("transcribing (live)…", "Opisz mi parkowanie.")],
        [("delivered — to real-time", "Opisz mi parkowanie.")], [("update", None, None, "en")])


def test_a_caption_arriving_after_the_turn_was_heard_fills_in_its_words_but_keeps_it_delivered(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)
    session.on_event(SpeechStarted())
    session.on_event(UserTranscript("Jak idzie", "item-1", final=False))
    session.on_event(SpeechStopped())
    session.on_event(UserTranscript("Jak idzie", "item-1", final=True))
    session.on_event(UserTranscript("Jak idzie praca?", "item-1", final=False))

    assert [(u["status_code"], u["text"]) for u in state.utterances("mri") if u.get("live")] == [
        ("delivered", "Jak idzie praca?")]



def test_a_brief_reaches_the_open_session_quietly_and_starts_the_next_one(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    delivered = manager.brief("mri", "# realtime/session.py\nclass LiveSession: ...", title="session.py").delivered
    manager.stop("mri")
    manager.start("mri")
    assert wait_until(lambda: len(provider.sessions) == 2 and provider.sessions[-1].calls)

    labelled = f"{prompts.BRIEF_LABEL} «session.py»\n# realtime/session.py\nclass LiveSession: ..."
    assert (delivered, session.calls[-2:], provider.sessions[-1].calls[0]) == (
        True, [("context", labelled), ("close",)], ("context", labelled))


def test_a_brief_without_a_session_is_kept_for_the_next_one(daemon):
    manager, _state, provider, _speakers = daemon

    delivered = manager.brief("mri", "notatki o module").delivered
    manager.start("mri")
    session = _connected(provider)
    assert wait_until(lambda: session.calls)

    assert (delivered, session.calls[0]) == (False, ("context", f"{prompts.BRIEF_LABEL} «notatki o module»\nnotatki o module"))


def _window(provider, tokens):
    provider.capabilities = Capabilities(input_rate=24_000, output_rate=24_000, context_limit_tokens=tokens,
                                         reports_usage=False, bills_open_minutes=True)


@pytest.mark.parametrize(("window", "brief_tokens"), [
    pytest.param(128_000, 21_000, id="over 20k tokens"),
    pytest.param(10_000, 6_000, id="past half the window"),
])
def test_a_large_brief_is_refused_and_not_kept_until_the_reasoning_model_confirms_it(daemon, window, brief_tokens):
    manager, _state, provider, _speakers = daemon
    _window(provider, window)
    manager.start("mri")
    session = _connected(provider)
    text = "x" * brief_tokens * 3  # ~3 characters per token

    refused = manager.brief("mri", text)
    contexts_after_refusal = [call for call in session.calls if call[0] == "context"]
    confirmed = manager.brief("mri", text, large=True)

    assert ((refused.refused, refused.delivered, contexts_after_refusal), (confirmed.refused, confirmed.delivered)) == (
        (True, False, []), (False, True))


def test_a_brief_reports_what_the_window_holds_so_the_next_one_can_be_planned(daemon):
    manager, _state, provider, _speakers = daemon
    manager.start("mri")
    _connected(provider)

    result = manager.brief("mri", "x" * 3_000)  # ~1k tokens

    assert (result.tokens, result.limit_tokens, result.context_tokens >= 1_000) == (1_000, 128_000, True)


def test_the_first_forwarded_question_of_a_session_says_files_can_be_briefed_and_only_the_first(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    session.on_event(ToolCall("c1", prompts.ASK_TOOL_NAME, {"question": "Jak działa parkowanie?"}))
    session.on_event(ToolCall("c2", prompts.ASK_TOOL_NAME, {"question": "A wznawianie?"}))

    first, second = [u["text"] for u in state.utterances("mri")[-2:]]
    assert (["brief_realtime" in first, "brief_realtime" in second], seed_text(state.utterances("mri"))) == (
        [True, False], "Krzysztof: Jak działa parkowanie?\nKrzysztof: A wznawianie?")


def test_the_real_time_model_asking_for_context_asks_the_reasoning_model_for_a_brief(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)

    session.on_event(ToolCall("c1", prompts.REQUEST_CONTEXT_TOOL_NAME, {"topic": "parkowanie sesji"}))

    message = state.utterances("mri")[-1]["text"]
    assert ("«parkowanie sesji»" in message, "brief_realtime" in message, session.calls[-1]) == (
        True, True, ("tool_result", "c1"))


def test_the_session_starts_with_the_conversations_character_and_voice_and_follows_changes(daemon):
    manager, state, provider, _speakers = daemon
    state.set_character({"humor": 80, "honesty": 60, "verbosity": 20, "talkative": 40, "voice": "eve"}, "mri")
    manager.start("mri")
    session = _connected(provider)
    first = session.config.instructions

    state.set_character({"humor": 10, "voice": "rex"}, "mri")
    manager.tick()

    updates = [call for call in session.calls if call[0] in ("instructions", "update")]
    assert ("humor 80" in first, "Eve (żeńskim)" in first, first.index("Zasady nadrzędne") < first.index("## Rola"),
            "humor 10" in updates[0][1], "Rex (męskim)" in updates[0][1], updates[1][:2]) == (
        True, True, True, True, True, ("update", "rex"))



def test_real_time_end_silence_reaches_new_and_open_sessions_zero_included_and_auto_has_its_own(daemon):
    manager, state, provider, _speakers = daemon
    state.apply_tuning({"realtime_end_silence_ms": 4000})
    manager.start("mri")
    session = _connected(provider)

    state.apply_tuning({"end_silence_ms": 2000})  # Auto's: not the session's
    state.apply_tuning({"realtime_end_silence_ms": 0})  # allowed, to be tried out
    manager.tick()

    assert (session.config.end_silence_ms, [call for call in session.calls if call[0] == "end_silence"]) == (
        4000, [("end_silence", 0)])


def _say(state, agent, text):
    card = state.create_utterance("user", "transcribing", agent=agent)
    state.add_transcript(text, card)
    delivered = [t["text"] for t in state.snapshot_transcripts() if t.get("utterance_id") == card]
    return delivered[-1], next(u for u in state.utterances(agent) if u["id"] == card)["text"]


def test_the_first_message_after_a_session_ends_tells_the_reasoning_model_it_ended_off_the_card(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    _connected(provider)
    manager.stop("mri", reason="closed after 10 min without use")

    (first, card), (second, _) = _say(state, "mri", "Jak idą testy?"), _say(state, "mri", "A teraz?")

    assert (first.startswith("Jak idą testy?\n\n[REAL-TIME MODEL] Sesja real-time zakończyła się o "),
            "(closed after 10 min without use)" in first, card, second) == (True, True, "Jak idą testy?", "A teraz?")


def test_a_session_started_again_before_anything_was_said_takes_the_note_back(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    _connected(provider)
    manager.stop("mri")
    manager.start("mri")

    delivered, _card = _say(state, "mri", "Jak idą testy?")

    assert delivered == "Jak idą testy?"


def test_a_forgotten_brief_leaves_the_open_session_and_the_next_one(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    session = _connected(provider)
    result = manager.brief("mri", "# docs/rail.md ...", title="Prawy panel")

    forgot = manager.forget("mri", result.id)
    manager.stop("mri")
    manager.start("mri")
    assert wait_until(lambda: len(provider.sessions) == 2)
    time.sleep(0.05)

    assert (forgot, ("forget", result.id) in session.calls, manager.briefs("mri"),
            [call for call in provider.sessions[-1].calls if call[0] == "context"]) == (True, True, [], [])


def test_the_session_report_lists_the_briefs_in_its_window_by_title(daemon):
    manager, state, provider, _speakers = daemon
    manager.start("mri")
    _connected(provider)
    manager.brief("mri", "x" * 3_000, title="Prawy panel")

    parts = manager.sessions()["mri"]["context_parts"]

    assert [(part["kind"], part.get("title")) for part in parts] == [
        ("instructions", None), ("history", None), ("brief", "Prawy panel"), ("talk", None)]


def test_late_connection_failure_does_not_close_the_replacement(daemon, monkeypatch):
    manager, state, provider, speakers = daemon
    started, release = threading.Event(), threading.Event()
    connecting = []

    def delayed_failure(config, on_event):
        connecting.append(threading.current_thread())
        started.set()
        release.wait(5)
        raise RuntimeError("old attempt")

    with monkeypatch.context() as patch:
        patch.setattr(provider, "connect", delayed_failure)
        manager.start("mri")
        assert started.wait(2)
    manager.stop("mri")
    manager.start("mri")
    replacement = _connected(provider)
    release.set()
    connecting[0].join(2)

    assert (connecting[0].is_alive(), manager.agents, state.realtime_agent, speakers[1].closed,
            ("close",) in replacement.calls) == (False, ["mri"], "mri", False, False)


def test_ticker_does_not_close_a_replacement_for_a_session_from_its_snapshot(daemon, monkeypatch):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    _connected(provider)

    def restart_after_snapshot():
        manager.stop("mri")
        manager.start("mri")

    monkeypatch.setattr(manager, "_follow_the_selected_conversation", restart_after_snapshot)
    manager.tick()

    assert (manager.agents, state.realtime_agent, speakers[1].closed) == (["mri"], "mri", False)


def test_overlapping_starts_open_one_speaker_and_connection(daemon, monkeypatch):
    manager, _state, provider, speakers = daemon
    opening, release = threading.Event(), threading.Event()
    make_speaker = manager._speaker_factory

    def slow_speaker(rate):
        opening.set()
        release.wait(5)
        return make_speaker(rate)

    monkeypatch.setattr(manager, "_speaker_factory", slow_speaker)
    first = threading.Thread(target=manager.start, args=("mri",))
    second = threading.Thread(target=manager.start, args=("mri",))
    first.start()
    assert opening.wait(2)
    second.start()
    release.set()
    first.join(2)
    second.join(2)
    _connected(provider)

    assert (first.is_alive(), second.is_alive(), len(speakers), len(provider.sessions)) == (False, False, 1, 1)


def test_shutdown_closes_paid_session_and_rejects_late_start(daemon):
    manager, state, provider, speakers = daemon
    manager.start("mri")
    session = _connected(provider)
    manager.shutdown()
    manager.shutdown()
    with pytest.raises(RuntimeError, match="closed"):
        manager.start("mri")
    assert (state.realtime_agent, session.calls.count(("close",)), speakers[0].closed) == ("", 1, True)
