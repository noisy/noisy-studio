"""The Grok adapter against a scripted socket: what it sends, what it reports."""

import base64
import json
import queue
import threading
import time

import pytest

from noisy_studio.realtime import prompts
from noisy_studio.realtime.events import (
    AssistantAudio,
    AssistantTranscript,
    Closed,
    ProviderError,
    ReplyDone,
    ReplyStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    UserTranscript,
)
from noisy_studio.realtime.grok import AUDIO_BACKLOG_CHUNKS, SEED_PREFIX, GrokProvider
from noisy_studio.realtime.provider import SessionConfig

_END = object()


class ScriptedSocket:
    """Records what is sent; yields server events the test pushes."""

    def __init__(self, send_gate: threading.Event | None = None):
        self.sent: list[dict] = []
        self._incoming: queue.Queue = queue.Queue()
        self._gate = send_gate

    def send(self, message):
        if self._gate is not None:
            self._gate.wait()
        self.sent.append(json.loads(message))

    def close(self):
        self._incoming.put(_END)

    def push(self, **event):
        self._incoming.put(json.dumps(event))

    def __iter__(self):
        while (message := self._incoming.get()) is not _END:
            yield message


def wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


CONFIG = SessionConfig(instructions="Be brief.", voice="altair", speed=1.1, seed="Krzysztof: hej",
                       tools=(prompts.ASK_TOOL,), language="pl")


@pytest.fixture
def grok():
    socket = ScriptedSocket()
    events = []
    session = GrokProvider(lambda: socket, respond_retry_seconds=0.05).connect(CONFIG, events.append)
    yield session, socket, events
    session.close()


def test_the_session_starts_with_its_voice_tools_and_listening_then_the_seed(grok):
    _session, socket, _events = grok

    assert wait_until(lambda: len(socket.sent) >= 2)
    setup, seed = socket.sent[:2]
    assert ({key: setup["session"][key] for key in ("instructions", "voice", "turn_detection")},
            [tool["name"] for tool in setup["session"]["tools"]], setup["session"]["audio"]["output"]["speed"],
            seed["item"]["role"], seed["item"]["content"][0]["text"]) == (
        {"instructions": "Be brief.", "voice": "altair", "turn_detection": {"type": "server_vad"}},
        [prompts.ASK_TOOL_NAME], 1.1, "system", SEED_PREFIX + "Krzysztof: hej")


def test_server_events_arrive_as_normalized_events(grok):
    _session, socket, events = grok

    socket.push(type="input_audio_buffer.speech_started")
    socket.push(type="input_audio_buffer.speech_stopped")
    socket.push(type="conversation.item.input_audio_transcription.completed", transcript="Czy testy przechodzą?")
    socket.push(type="response.created", response={"metadata": {"tag": "answer-1"}})
    socket.push(type="response.output_audio.delta", delta=base64.b64encode(b"\x01\x02").decode())
    socket.push(type="response.output_audio_transcript.done", transcript="Pytam.")
    socket.push(type="response.function_call_arguments.done", call_id="c1", name=prompts.ASK_TOOL_NAME,
                arguments='{"question": "Czy testy przechodzą?"}')
    socket.push(type="response.done", response={"metadata": {"tag": "answer-1"}})
    socket.push(type="error", error={"message": "boom"})

    assert wait_until(lambda: len(events) == 9)
    assert events == [
        SpeechStarted(), SpeechStopped(), UserTranscript("Czy testy przechodzą?", "", final=True), ReplyStarted("answer-1"),
        AssistantAudio(b"\x01\x02"), AssistantTranscript("Pytam."),
        ToolCall("c1", prompts.ASK_TOOL_NAME, {"question": "Czy testy przechodzą?"}), ReplyDone("answer-1"),
        ProviderError('{"message": "boom"}'),
    ]


def test_a_swapped_voice_is_reported(grok):
    _session, socket, events = grok

    socket.push(type="session.updated", session={"voice": "Ara"})

    assert wait_until(lambda: events) and events == [
        ProviderError("voice altair is not available in realtime - speaking as Ara")]


def _replies(socket):
    return [event["response"]["metadata"]["tag"] for event in socket.sent if event["type"] == "response.create"]


def test_a_reply_request_grok_dropped_is_asked_again_once_it_has_not_started(grok):
    session, socket, _events = grok

    session.respond("answer-1")

    assert wait_until(lambda: len(_replies(socket)) == 2) and _replies(socket) == ["answer-1", "answer-1"]


def test_a_reply_request_that_started_is_not_asked_again(grok):
    session, socket, events = grok

    session.respond("answer-1")
    socket.push(type="response.created", response={"metadata": {"tag": "answer-1"}})
    assert wait_until(lambda: events)
    time.sleep(0.1)

    assert _replies(socket) == ["answer-1"]


def test_context_goes_in_as_a_user_item_and_a_tool_result_asks_for_no_reply(grok):
    session, socket, _events = grok

    session.add_context("[Od reasoning modelu] Zielone.")
    session.tool_result("c1", '{"status": "sent"}')

    assert wait_until(lambda: len(socket.sent) >= 4)
    context, result = socket.sent[2:4]
    assert ((context["item"]["role"], context["item"]["content"][0]["text"]),
            (result["item"]["type"], result["item"]["call_id"]), _replies(socket)) == (
        ("user", "[Od reasoning modelu] Zielone."), ("function_call_output", "c1"), [])


def test_a_brief_goes_in_with_its_own_id_and_can_be_taken_back(grok):
    session, socket, _events = grok

    session.add_context("[Kontekst] plik", item_id="brief_1")
    session.remove_context("brief_1")

    assert wait_until(lambda: len(socket.sent) >= 4)
    added, deleted = socket.sent[2:4]
    assert ((added["type"], added["item"]["id"]), deleted) == (
        ("conversation.item.create", "brief_1"), {"type": "conversation.item.delete", "item_id": "brief_1"})


def test_a_tool_result_waits_for_the_reply_that_called_the_tool_to_end(grok):
    session, socket, events = grok
    socket.push(type="response.created", response={})
    assert wait_until(lambda: events)

    session.tool_result("c1", '{"status": "sent"}')
    time.sleep(0.05)
    sent_during_reply = [event["type"] for event in socket.sent[2:]]
    socket.push(type="response.done", response={})

    assert wait_until(lambda: len(socket.sent) == 3)
    assert (sent_during_reply, socket.sent[2]["item"]["type"]) == ([], "function_call_output")


def test_parking_turns_server_listening_off_and_back_and_speed_changes_in_place(grok):
    session, socket, _events = grok

    session.set_listening(False)
    session.set_listening(True)
    session.update(speed=1.4)

    assert wait_until(lambda: len(socket.sent) >= 5)
    parked, back, faster = (event["session"] for event in socket.sent[2:5])
    assert (parked, back, faster["audio"]["output"]["speed"]) == (
        {"turn_detection": None}, {"turn_detection": {"type": "server_vad"}}, 1.4)


def test_mic_audio_never_waits_for_a_stuck_socket_and_its_backlog_is_capped():
    gate = threading.Event()
    socket = ScriptedSocket(send_gate=gate)
    session = GrokProvider(lambda: socket).connect(CONFIG, lambda _event: None)

    started = time.monotonic()
    for _ in range(AUDIO_BACKLOG_CHUNKS * 2):
        session.send_audio(b"\x00" * 3200)
    took = time.monotonic() - started
    gate.set()
    session.close()

    assert wait_until(lambda: socket.sent) and took < 0.5
    assert sum(event["type"] == "input_audio_buffer.append" for event in socket.sent) <= AUDIO_BACKLOG_CHUNKS


def test_the_socket_ending_closes_the_session():
    socket = ScriptedSocket()
    events = []
    GrokProvider(lambda: socket).connect(CONFIG, events.append)

    socket.close()

    assert wait_until(lambda: events) and events == [Closed("closed")]



def test_captions_stream_with_the_settings_language_and_follow_a_change(grok):
    session, socket, events = grok

    socket.push(type="conversation.item.input_audio_transcription.updated", item_id="i1", transcript="Opisz")
    session.update(language="en")

    assert wait_until(lambda: events and len(socket.sent) >= 3)
    setup_transcription = socket.sent[0]["session"]["audio"]["input"]["transcription"]
    changed = socket.sent[2]["session"]["audio"]["input"]["transcription"]
    assert (events[0], setup_transcription, changed) == (
        UserTranscript("Opisz", "i1", final=False), {"model": "grok-transcribe", "language_hint": "pl"},
        {"model": "grok-transcribe", "language_hint": "en"})



def test_the_reply_delay_is_set_at_start_and_changed_in_place_or_on_return_from_parking():
    socket = ScriptedSocket()
    config = SessionConfig(instructions="", voice="eve", end_silence_ms=800)
    session = GrokProvider(lambda: socket).connect(config, lambda _event: None)

    session.update(end_silence_ms=300)       # listening: applied at once
    session.set_listening(False)
    session.update(end_silence_ms=1200)      # parked: kept for later
    session.set_listening(True)

    assert wait_until(lambda: len(socket.sent) >= 4)
    detections = [event["session"].get("turn_detection", "absent") for event in socket.sent if event["type"] == "session.update"]
    session.close()
    assert detections == [
        {"type": "server_vad", "silence_duration_ms": 800}, {"type": "server_vad", "silence_duration_ms": 300},
        None, {"type": "server_vad", "silence_duration_ms": 1200}]
