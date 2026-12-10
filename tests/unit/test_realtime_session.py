"""LiveSession: one reply at a time, answers held for a quiet moment, barge-in, forwarded questions."""

import json

import pytest

from noisy_studio.realtime import prompts
from noisy_studio.realtime.events import (
    AssistantAudio,
    AssistantTranscript,
    ReplyDone,
    ReplyStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    Usage,
    UserTranscript,
)
from noisy_studio.realtime.provider import Capabilities, SessionConfig
from noisy_studio.realtime.session import (
    ASK_LIMIT_PER_MINUTE,
    REPLY_SETTLE_SECONDS,
    REPLY_START_TIMEOUT_SECONDS,
    Delivery,
    LiveSession,
)


class FakeProviderSession:
    def __init__(self):
        self.calls = []

    def send_audio(self, pcm):
        self.calls.append(("audio", len(pcm)))

    def add_context(self, text, item_id=None):
        self.calls.append(("context", text))

    def remove_context(self, item_id):
        self.calls.append(("forget", item_id))

    def respond(self, tag):
        self.calls.append(("respond", tag))

    def tool_result(self, call_id, output):
        self.calls.append(("tool_result", call_id, json.loads(output)["status"]))

    def set_listening(self, on):
        self.calls.append(("listening", on))

    def cancel(self):
        self.calls.append(("cancel",))

    def update(self, *, voice=None, speed=None):
        self.calls.append(("update", voice, speed))

    def close(self):
        self.calls.append(("close",))


class FakeProvider:
    name = "fake"
    capabilities = Capabilities(input_rate=16_000, output_rate=24_000, context_limit_tokens=128_000,
                                reports_usage=False, bills_open_minutes=True)

    def __init__(self):
        self.session = FakeProviderSession()

    def connect(self, config, on_event):
        return self.session


class FakeSpeaker:
    def __init__(self):
        self.played = []
        self.flushes = 0
        self.busy = False
        self.played_bytes = 0

    def play(self, pcm):
        self.played.append(pcm)

    def flush(self):
        self.flushes += 1


class FakeReasoning:
    def __init__(self, accepts=True):
        self.questions = []
        self.accepts = accepts

    def ask(self, question):
        self.questions.append(question)
        return self.accepts

    def request_context(self, topic):
        self.questions.append(f"context: {topic}")
        return self.accepts


class FakeRecorder:
    def __init__(self):
        self.records = []

    def hearing(self, key, text, final):
        self.records.append(("heard" if final else "hearing", text))

    def said(self, text):
        self.records.append(("said", text))
        return len(self.records)

    def finished(self, record_id):
        self.records.append(("finished", record_id))

    def cut(self, record_id, text):
        self.records.append(("cut", record_id, text))


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def live():
    provider, speaker, reasoning, clock = FakeProvider(), FakeSpeaker(), FakeReasoning(), Clock()
    session = LiveSession(speaker, reasoning, clock=clock)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    return session, provider.session, speaker, reasoning, clock


def _answers(provider_session):
    return [call for call in provider_session.calls if call[0] in ("context", "respond")]


def test_an_answer_waits_for_the_reply_to_end_and_settle_then_is_passed_on(live):
    session, provider, _speaker, _reasoning, clock = live
    session.on_event(ReplyStarted())

    session.deliver("Tests are green.")
    held_while_speaking = _answers(provider)
    session.on_event(ReplyDone())
    held_while_settling = _answers(provider)
    clock.now += REPLY_SETTLE_SECONDS + 0.01
    session.pump()

    assert (held_while_speaking, held_while_settling, _answers(provider)) == (
        [], [], [("context", f"{prompts.ANSWER_LABEL} Tests are green."), ("respond", "answer-1")])


def test_two_answers_go_out_one_reply_at_a_time(live):
    session, provider, _speaker, _reasoning, clock = live

    session.deliver("First.")
    session.deliver("Second.")
    after_first = len(_answers(provider))
    session.on_event(ReplyStarted(tag="answer-1"))
    session.on_event(ReplyDone(tag="answer-1"))
    clock.now += REPLY_SETTLE_SECONDS + 0.01
    session.pump()

    assert (after_first, [call for call in _answers(provider) if call[0] == "respond"]) == (
        2, [("respond", "answer-1"), ("respond", "answer-2")])


def test_a_lost_reply_request_is_asked_once_more_then_given_up_so_the_next_answer_goes_out(live):
    session, provider, _speaker, _reasoning, clock = live
    session.deliver("First.")
    session.deliver("Second.")

    clock.now += REPLY_START_TIMEOUT_SECONDS
    session.pump()
    asked_again = [call for call in provider.calls if call[0] == "respond"]
    clock.now += REPLY_START_TIMEOUT_SECONDS
    session.pump()

    contexts = [call[1] for call in provider.calls if call[0] == "context"]
    assert (asked_again, contexts) == (
        [("respond", "answer-1"), ("respond", "answer-2")],
        [f"{prompts.ANSWER_LABEL} First.", f"{prompts.ANSWER_LABEL} Second."])


def test_a_silent_answer_is_only_made_known(live):
    session, provider, _speaker, _reasoning, _clock = live

    session.deliver("Background fact.", Delivery.SILENT)

    assert _answers(provider) == [("context", f"{prompts.ANSWER_LABEL} Background fact.")]


def test_the_user_speaking_cuts_the_model_off_and_holds_answers_until_they_stop(live):
    session, provider, speaker, _reasoning, clock = live
    session.on_event(AssistantAudio(pcm=b"\x01\x02"))

    session.on_event(SpeechStarted())
    session.deliver("Answer.")
    held = _answers(provider)
    session.on_event(SpeechStopped())

    assert (speaker.played, speaker.flushes, held, len(_answers(provider))) == ([b"\x01\x02"], 1, [], 2)


def test_an_answer_waits_while_the_speaker_still_plays_the_last_reply(live):
    session, provider, speaker, _reasoning, _clock = live
    speaker.busy = True

    session.deliver("Answer.")
    held = _answers(provider)
    speaker.busy = False
    session.pump()

    assert (held, len(_answers(provider))) == ([], 2)


def test_a_forwarded_question_reaches_the_reasoning_model_and_the_model_hears_it_was_sent(live):
    session, provider, _speaker, reasoning, _clock = live

    session.on_event(ToolCall("c1", prompts.ASK_TOOL_NAME, {"question": "Czy testy przechodzą?"}))

    assert (reasoning.questions, provider.calls) == (["Czy testy przechodzą?"], [("tool_result", "c1", "sent")])


def test_a_brief_for_context_it_asked_for_also_tells_it_the_context_arrived_once(live):
    session, provider, _speaker, _reasoning, clock = live
    session.on_event(ToolCall("c1", prompts.REQUEST_CONTEXT_TOOL_NAME, {"topic": "panel boczny"}))

    session.brief("# docs/rail.md ...")
    clock.now += 5
    session.pump()
    session.brief("# kolejny plik")  # unasked: silent
    clock.now += 5
    session.pump()

    arrived = [call for call in provider.calls if call[0] == "context" and "już dotarł" in call[1]]
    assert (len(arrived), "«panel boczny»" in arrived[0][1]) == (1, True)


def test_a_brief_nobody_asked_for_stays_silent(live):
    session, provider, _speaker, _reasoning, clock = live

    session.brief("# docs/rail.md ...")
    clock.now += 5
    session.pump()

    assert [call[0] for call in provider.calls] == ["context"]


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        pytest.param("delete_everything", {"question": "x"}, id="unknown tool"),
        pytest.param(prompts.ASK_TOOL_NAME, {"question": "  "}, id="empty question"),
    ],
)
def test_a_bad_tool_call_is_answered_with_an_error_asks_nobody_and_lets_the_model_say_so(live, name, arguments):
    session, provider, _speaker, reasoning, _clock = live

    session.on_event(ToolCall("c1", name, arguments))

    # No reply follows a tool result by itself: without asking for one the
    # model would have said "I'm asking" and then stayed silent.
    assert (reasoning.questions, provider.calls) == ([], [("tool_result", "c1", "error"), ("respond", "answer-1")])


def test_questions_past_the_per_minute_limit_are_refused_until_the_minute_passes(live):
    session, provider, _speaker, reasoning, clock = live
    ask = lambda n: session.on_event(ToolCall(f"c{n}", prompts.ASK_TOOL_NAME, {"question": f"q{n}"}))  # noqa: E731

    for n in range(ASK_LIMIT_PER_MINUTE + 1):
        ask(n)
    clock.now += 60
    ask(99)

    statuses = [call[2] for call in provider.calls if call[0] == "tool_result"]
    assert (len(reasoning.questions), statuses[-2:]) == (ASK_LIMIT_PER_MINUTE + 1, ["refused", "sent"])


def test_a_closed_session_takes_no_more_audio_or_answers(live):
    session, provider, _speaker, _reasoning, _clock = live

    session.close()
    session.feed(b"\x00\x00")
    session.deliver("Late answer.")

    assert provider.calls == [("close",)]


def test_an_answer_delivered_while_connecting_goes_out_once_connected():
    provider, speaker, reasoning = FakeProvider(), FakeSpeaker(), FakeReasoning()
    session = LiveSession(speaker, reasoning, clock=Clock())

    session.deliver("Early answer.")
    session.start(provider, SessionConfig(instructions="", voice="eve"))

    assert _answers(provider.session) == [("context", f"{prompts.ANSWER_LABEL} Early answer."), ("respond", "answer-1")]


def test_the_context_meter_estimates_from_text_until_the_provider_reports_usage():
    provider = FakeProvider()
    session = LiveSession(FakeSpeaker(), FakeReasoning(), clock=Clock())
    session.start(provider, SessionConfig(instructions="x" * 300, voice="eve", seed="y" * 300))
    session.on_event(UserTranscript("z" * 300))
    estimated = session.context_tokens

    session.on_event(ReplyDone(usage=Usage(input_tokens=5_000, output_tokens=120)))

    assert (estimated, session.context_tokens) == (300, 5_120)


TEN_WORDS = "jeden dwa trzy cztery pięć sześć siedem osiem dziewięć dziesięć"


@pytest.fixture
def recorded():
    provider, speaker, recorder = FakeProvider(), FakeSpeaker(), FakeRecorder()
    session = LiveSession(speaker, FakeReasoning(), clock=Clock(), recorder=recorder)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    return session, speaker, recorder


def test_both_sides_of_the_talk_are_recorded(recorded):
    session, _speaker, recorder = recorded

    session.on_event(UserTranscript("Czy testy przechodzą?"))
    session.on_event(ReplyStarted())
    session.on_event(AssistantTranscript("Pytam reasoning model."))

    assert recorder.records == [("heard", "Czy testy przechodzą?"), ("said", "Pytam reasoning model.")]


def test_a_reply_cut_short_is_recorded_as_far_as_it_was_heard(recorded):
    session, speaker, recorder = recorded
    session.on_event(ReplyStarted())
    session.on_event(AssistantAudio(b"\x00" * 1000))
    session.on_event(AssistantTranscript(TEN_WORDS))
    speaker.busy, speaker.played_bytes = True, 300

    session.on_event(SpeechStarted())

    assert recorder.records == [("said", TEN_WORDS), ("cut", 1, "jeden dwa trzy …")]


def test_a_reply_cut_before_its_text_arrived_is_recorded_already_cut(recorded):
    session, speaker, recorder = recorded
    session.on_event(ReplyStarted())
    session.on_event(AssistantAudio(b"\x00" * 1000))
    speaker.busy, speaker.played_bytes = True, 500

    session.on_event(SpeechStarted())
    session.on_event(AssistantTranscript(TEN_WORDS))

    assert recorder.records[0] == ("said", "jeden dwa trzy cztery pięć …")


def test_a_reply_that_played_to_the_end_is_recorded_as_finished_and_speaking_then_cuts_nothing(recorded):
    session, speaker, recorder = recorded
    session.on_event(ReplyStarted())
    session.on_event(AssistantAudio(b"\x00" * 1000))
    session.on_event(AssistantTranscript(TEN_WORDS))
    session.on_event(ReplyDone())
    speaker.played_bytes = 1000

    session.on_event(SpeechStarted())

    assert recorder.records == [("said", TEN_WORDS), ("finished", 1)]



class Unvoiced(list):
    def __call__(self, ref):
        self.append(ref)


def test_answers_never_voiced_go_back_when_the_session_closes():
    provider, unvoiced = FakeProvider(), Unvoiced()
    session = LiveSession(FakeSpeaker(), FakeReasoning(), clock=Clock(), unvoiced=unvoiced)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    session.deliver("Requested, never started.", ref=11)
    session.deliver("Still waiting.", ref=12)

    session.close()
    session.deliver("After the end.", ref=13)

    assert unvoiced == [11, 12, 13]


def test_an_answer_spoken_through_is_marked_voiced_and_not_handed_back():
    provider, unvoiced, voiced = FakeProvider(), Unvoiced(), Unvoiced()
    session = LiveSession(FakeSpeaker(), FakeReasoning(), clock=Clock(), unvoiced=unvoiced, voiced=voiced)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    session.deliver("Voiced.", ref=11)
    session.on_event(ReplyStarted("answer-1"))
    session.on_event(ReplyDone("answer-1"))

    session.close()

    assert (voiced, unvoiced) == ([11], [])


def test_an_answer_whose_reply_was_still_running_at_the_close_is_handed_back():
    provider, unvoiced = FakeProvider(), Unvoiced()
    session = LiveSession(FakeSpeaker(), FakeReasoning(), clock=Clock(), unvoiced=unvoiced)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    session.deliver("Half said.", ref=11)
    session.on_event(ReplyStarted("answer-1"))

    session.close()

    assert unvoiced == [11]


def test_a_lost_answer_is_handed_back_after_the_second_request():
    provider, unvoiced, clock = FakeProvider(), Unvoiced(), Clock()
    session = LiveSession(FakeSpeaker(), FakeReasoning(), clock=clock, unvoiced=unvoiced)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    session.deliver("Lost.", ref=11)

    for _ in range(2):
        clock.now += REPLY_START_TIMEOUT_SECONDS
        session.pump()

    assert unvoiced == [11]



def test_leaving_mid_reply_cancels_it_records_what_played_and_voices_the_answer_again_on_return():
    provider, speaker, recorder, voiced, clock = FakeProvider(), FakeSpeaker(), FakeRecorder(), Unvoiced(), Clock()
    session = LiveSession(speaker, FakeReasoning(), clock=clock, recorder=recorder, voiced=voiced)
    session.start(provider, SessionConfig(instructions="", voice="eve"))
    session.deliver("Odpowiedź reasoning modelu.", ref=7)
    session.on_event(ReplyStarted("answer-1"))
    session.on_event(AssistantAudio(b"\x00" * 1000))
    session.on_event(AssistantTranscript(TEN_WORDS))
    speaker.busy, speaker.played_bytes = True, 200

    session.park()
    speaker.busy = False  # the flush emptied it
    session.on_event(AssistantAudio(b"\x00" * 500))  # the tail, after leaving
    session.on_event(ReplyDone("answer-1"))
    clock.now += REPLY_SETTLE_SECONDS + 0.01
    session.unpark()

    contexts = [call for call in provider.session.calls if call[0] in ("context", "respond")]
    assert ("cancel" in [call[0] for call in provider.session.calls], len(speaker.played), recorder.records[-1],
            contexts[-2:], voiced) == (
        True, 1, ("cut", 1, "jeden dwa …"),
        [("context", f"{prompts.ANSWER_LABEL} Odpowiedź reasoning modelu."), ("respond", "answer-2")], [])



def test_the_users_turn_is_captioned_as_they_speak_and_final_once_they_stop(recorded):
    session, _speaker, recorder = recorded

    session.on_event(SpeechStarted())
    session.on_event(UserTranscript("Opisz mi", "item-1", final=False))
    session.on_event(UserTranscript("Opisz mi dokładnie", "item-1", final=True))  # Grok repeats "completed" mid-turn
    session.on_event(SpeechStopped())
    session.on_event(UserTranscript("Opisz mi dokładnie, jak działa parkowanie.", "item-1", final=True))

    assert recorder.records == [
        ("hearing", "Opisz mi"), ("hearing", "Opisz mi dokładnie"), ("heard", "Opisz mi dokładnie, jak działa parkowanie.")]


def test_a_turn_still_captioned_when_the_reply_starts_is_closed_as_heard(recorded):
    session, _speaker, recorder = recorded

    session.on_event(SpeechStarted())
    session.on_event(UserTranscript("Jak idzie", "item-1", final=False))
    session.on_event(SpeechStopped())
    session.on_event(ReplyStarted())

    assert recorder.records == [("hearing", "Jak idzie"), ("heard", "Jak idzie")]


def test_text_put_into_the_models_context_is_not_captioned_as_the_users_words(recorded):
    session, _speaker, recorder = recorded
    session.deliver("Gotowe.")
    injected = f"{prompts.ANSWER_LABEL} Gotowe."

    session.on_event(UserTranscript(injected[:12], "echo-1", final=False))  # the echo, part way through
    session.on_event(UserTranscript(f"{injected} Super, dzięki.", "item-2", final=True))  # glued to real speech

    assert recorder.records == [("heard", "Super, dzięki.")]


def test_forget_context_takes_the_briefs_with_that_title_back_and_it_says_so(live):
    session, provider, _speaker, _reasoning, _clock = live
    forgotten = []
    session._forgotten = forgotten.append
    session.brief("treść", item_id="b1", title="Prawy panel - integracja")
    session.brief("treść", item_id="b2", title="Hooki i wybudzanie")

    session.on_event(ToolCall("c1", prompts.FORGET_CONTEXT_TOOL_NAME, {"title": "prawy panel"}))

    assert ([call for call in provider.calls if call[0] in ("forget", "tool_result")], forgotten,
            [part.get("title") for part in session.context_parts() if part["kind"] == "brief"]) == (
        [("forget", "b1"), ("tool_result", "c1", "forgotten")], ["b1"], ["Hooki i wybudzanie"])


def test_forget_context_with_no_match_lists_what_it_has(live):
    session, provider, _speaker, _reasoning, _clock = live
    session.brief("treść", item_id="b1", title="Hooki i wybudzanie")

    session.on_event(ToolCall("c1", prompts.FORGET_CONTEXT_TOOL_NAME, {"title": "panel"}))

    assert [call for call in provider.calls if call[0] in ("forget", "tool_result")] == [("tool_result", "c1", "not_found")]


def test_the_window_is_broken_down_into_instructions_history_briefs_and_talk(live):
    session, _provider, _speaker, _reasoning, _clock = live
    session.brief("x" * 3_000, item_id="b1", title="Prawy panel")

    parts = session.context_parts()

    assert ([part["kind"] for part in parts], parts[2]["title"], parts[2]["tokens"] >= 1_000) == (
        ["instructions", "history", "brief", "talk"], "Prawy panel", True)
