"""xAI Grok Voice (grok-voice-3.0) as a realtime provider.

OpenAI-Realtime-style events over one WebSocket. What the docs do not say
and we measured (2026-12-09, ~/noisy-labs/research/2026-12-09-grok-realtime-
coding-agent/): 16 kHz input is accepted; a `response.create` sent while a
reply runs, or right after one ends, is dropped silently (so `respond`
retries once); a tool result sent while the reply that called the tool is
still running delays the next reply by ~2 s, so it waits for that reply's
end; a system item added mid-session is taken as background, so context
goes in as a user item;
`usage` is always zero; `turn_detection`, `voice` and `audio.output.speed`
all change mid-session through `session.update`; an unknown voice id is
silently replaced by another voice.

Two threads per session: a writer that owns the socket's send side (so no
command ever blocks its caller on the network) and a reader that turns
server events into `noisy_studio.realtime.events`.
"""

from __future__ import annotations

import base64
import json
import queue
import threading
from collections.abc import Callable, Iterable
from typing import Protocol

from noisy_studio import credentials
from noisy_studio.realtime.events import (
    AssistantAudio,
    AssistantTranscript,
    Closed,
    Event,
    ProviderError,
    ReplyDone,
    ReplyStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    UserTranscript,
)
from noisy_studio.realtime.provider import Capabilities, SessionConfig

URL = "wss://api.x.ai/v1/realtime?model=grok-voice-3.0"
INPUT_RATE, OUTPUT_RATE = 16_000, 24_000
CONNECT_TIMEOUT_SECONDS = 10
# How long to wait for a requested reply to start before asking once more
# (a request that lands just as a reply ends is dropped, measured).
RESPOND_RETRY_SECONDS = 2.5
# Mic audio waiting for the socket past this many chunks (~5 s at 100 ms)
# means the network stalled: drop the oldest rather than grow without end
# and replay stale speech later.
AUDIO_BACKLOG_CHUNKS = 50
# Input captions while the user speaks: grok-voice-3.0 streams cumulative
# `input_audio_transcription.updated` events (~1 per second) only with this
# transcription model set (probed 2026-12-10); without it the text arrives
# when the turn ends.
TRANSCRIPTION_MODEL = "grok-transcribe"
REASONING_EFFORT = "none"  # first audio ~0.9 s; "high" adds ~0.2 s (measured)
SEED_PREFIX = "Kontekst rozmowy, którą znasz (nie odpowiadaj na to, po prostu pamiętaj):\n\n"

CAPABILITIES = Capabilities(
    input_rate=INPUT_RATE, output_rate=OUTPUT_RATE,
    # Recall held at 400k characters and failed at 600k: a ~128k-token window.
    context_limit_tokens=128_000,
    reports_usage=False,  # usage is always 0, in every turn mode
    bills_open_minutes=True,  # server_vad bills the whole open session
    usd_per_open_minute=0.08,
)


class Socket(Protocol):
    def send(self, message: str) -> None: ...

    def close(self) -> None: ...

    def __iter__(self): ...


def _connect_socket() -> Socket:
    from websockets.sync.client import connect

    key = credentials.api_key()
    if not key:
        raise RuntimeError("No xAI API key configured - set it on the dashboard (SETTINGS panel)")
    return connect(URL, additional_headers={"Authorization": f"Bearer {key}"},
                   open_timeout=CONNECT_TIMEOUT_SECONDS, max_size=None)


class GrokProvider:
    name = "grok"
    capabilities = CAPABILITIES

    def __init__(self, connect_socket: Callable[[], Socket] = _connect_socket,
                 respond_retry_seconds: float = RESPOND_RETRY_SECONDS) -> None:
        self._connect_socket = connect_socket
        self._respond_retry_seconds = respond_retry_seconds

    def connect(self, config: SessionConfig, on_event: Callable[[Event], None]) -> GrokSession:
        return GrokSession(self._connect_socket(), config, on_event, self._respond_retry_seconds)


def _transcription(language: str) -> dict:
    hint = {"language_hint": language} if language and language != "auto" else {}
    return {"model": TRANSCRIPTION_MODEL, **hint}


def _turn_detection(listening: bool, end_silence_ms: int | None = None) -> dict | None:
    if not listening:
        return None
    # silence_duration_ms is not in the docs but is honoured (probed 2026-12-10,
    # 0-10000 accepted). None leaves the provider's default; 0 is sent as zero.
    return {"type": "server_vad", **({"silence_duration_ms": end_silence_ms} if end_silence_ms is not None else {})}


class GrokSession:
    def __init__(self, socket: Socket, config: SessionConfig, on_event: Callable[[Event], None],
                 respond_retry_seconds: float = RESPOND_RETRY_SECONDS) -> None:
        self._socket = socket
        self._on_event = on_event
        self._voice = config.voice
        self._end_silence_ms = config.end_silence_ms
        self._listening = True
        self._retry_seconds = respond_retry_seconds
        self._outbox: queue.Queue[str | None] = queue.Queue()
        self._audio_chunks = 0
        self._lock = threading.Lock()
        self._awaiting_tag: str | None = None
        self._reply_running = False
        self._held_tool_results: list[str] = []
        self._closed = threading.Event()
        self._send({"type": "session.update", "session": {
            "instructions": config.instructions,
            "voice": config.voice,
            "turn_detection": _turn_detection(True, config.end_silence_ms),
            "reasoning": {"effort": REASONING_EFFORT},
            "tools": [{"type": "function", "name": tool.name, "description": tool.description,
                       "parameters": tool.parameters} for tool in config.tools],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": INPUT_RATE},
                                "transcription": _transcription(config.language)},
                      "output": {"format": {"type": "audio/pcm", "rate": OUTPUT_RATE}, "speed": config.speed}},
        }})
        if config.seed:
            self._item("system", SEED_PREFIX + config.seed)
        threading.Thread(target=self._write, name="grok-writer", daemon=True).start()
        threading.Thread(target=self._read, name="grok-reader", daemon=True).start()

    # -- commands (never block)
    def send_audio(self, pcm: bytes) -> None:
        with self._lock:
            if self._audio_chunks >= AUDIO_BACKLOG_CHUNKS:
                return  # the socket is stuck; drop new audio, the backlog is already stale
            self._audio_chunks += 1
        self._outbox.put(json.dumps({"type": "input_audio_buffer.append",
                                     "audio": base64.b64encode(pcm).decode()}))

    def add_context(self, text: str, item_id: str | None = None) -> None:
        self._item("user", text, item_id)

    def remove_context(self, item_id: str) -> None:
        # Probed 2026-12-10: the server answers conversation.item.deleted and
        # the model no longer knows what the item said.
        self._send({"type": "conversation.item.delete", "item_id": item_id})

    def respond(self, tag: str) -> None:
        with self._lock:
            self._awaiting_tag = tag
        self._request_reply(tag)
        timer = threading.Timer(self._retry_seconds, self._retry, args=(tag,))
        timer.daemon = True
        timer.start()

    def tool_result(self, call_id: str, output: str) -> None:
        # No response.create: the reply that called the tool already said
        # "I'm asking"; the answer comes later as context.
        message = json.dumps({"type": "conversation.item.create", "item": {
            "type": "function_call_output", "call_id": call_id, "output": output}})
        with self._lock:
            if self._reply_running:
                self._held_tool_results.append(message)
                return
        self._outbox.put(message)

    def cancel(self) -> None:
        self._send({"type": "response.cancel"})

    def set_listening(self, on: bool) -> None:
        self._listening = on
        self._send({"type": "session.update", "session": {"turn_detection": _turn_detection(on, self._end_silence_ms)}})

    def update(self, *, voice: str | None = None, speed: float | None = None,
               language: str | None = None, instructions: str | None = None,
               end_silence_ms: int | None = None) -> None:
        session: dict = {}
        if instructions:
            session["instructions"] = instructions
        if end_silence_ms is not None:  # zero is a real setting (to be tried out)
            self._end_silence_ms = end_silence_ms
            if self._listening:  # a parked session takes it when it listens again
                session["turn_detection"] = _turn_detection(True, end_silence_ms)
        if voice:
            self._voice = voice
            session["voice"] = voice
        audio: dict = {}
        if speed:
            audio["output"] = {"format": {"type": "audio/pcm", "rate": OUTPUT_RATE}, "speed": speed}
        if language is not None:  # documented as changeable mid-session
            audio["input"] = {"format": {"type": "audio/pcm", "rate": INPUT_RATE}, "transcription": _transcription(language)}
        if audio:
            session["audio"] = audio
        if session:
            self._send({"type": "session.update", "session": session})

    def close(self) -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        self._outbox.put(None)
        try:
            self._socket.close()
        except Exception:  # noqa: BLE001 - already gone
            pass

    # -- wire
    def _send(self, event: dict) -> None:
        self._outbox.put(json.dumps(event))

    def _item(self, role: str, text: str, item_id: str | None = None) -> None:
        self._send({"type": "conversation.item.create", "item": {
            **({"id": item_id} if item_id else {}),
            "type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}})

    def _request_reply(self, tag: str) -> None:
        self._send({"type": "response.create", "response": {"metadata": {"tag": tag}}})

    def _retry(self, tag: str) -> None:
        with self._lock:
            still_waiting = self._awaiting_tag == tag and not self._closed.is_set()
        if still_waiting:
            self._request_reply(tag)

    def _write(self) -> None:
        while True:
            message = self._outbox.get()
            if message is None:
                return
            if message.startswith('{"type": "input_audio_buffer.append"'):
                with self._lock:
                    self._audio_chunks -= 1
            try:
                self._socket.send(message)
            except Exception:  # noqa: BLE001 - the reader reports the closed socket
                return

    def _read(self) -> None:
        reason = "closed"
        try:
            for message in self._socket:
                if isinstance(message, bytes):
                    continue
                for event in self._translate(json.loads(message)):
                    self._on_event(event)
        except Exception as error:  # noqa: BLE001 - any end of the socket ends the session
            reason = str(error) or type(error).__name__
        if not self._closed.is_set():
            self.close()
        self._on_event(Closed(reason))

    def _translate(self, ev: dict) -> Iterable[Event]:
        kind = ev.get("type", "")
        if kind == "input_audio_buffer.speech_started":
            yield SpeechStarted()
        elif kind == "input_audio_buffer.speech_stopped":
            yield SpeechStopped()
        elif kind in ("conversation.item.input_audio_transcription.updated",
                      "conversation.item.input_audio_transcription.completed"):
            # Both are cumulative and both repeat while the user speaks; the
            # turn is over once its speech has stopped (LiveSession decides).
            yield UserTranscript(ev.get("transcript", ""), ev.get("item_id", ""),
                                 final=kind.endswith(".completed"))
        elif kind == "response.created":
            tag = ((ev.get("response") or {}).get("metadata") or {}).get("tag")
            with self._lock:
                self._reply_running = True
                if tag and tag == self._awaiting_tag:
                    self._awaiting_tag = None
            yield ReplyStarted(tag)
        elif kind in ("response.output_audio.delta", "response.audio.delta"):
            yield AssistantAudio(base64.b64decode(ev.get("delta", "")))
        elif kind == "response.output_audio_transcript.done":
            yield AssistantTranscript(ev.get("transcript", ""))
        elif kind == "response.function_call_arguments.done":
            try:
                arguments = json.loads(ev.get("arguments") or "{}")
            except ValueError:
                arguments = {}
            yield ToolCall(ev.get("call_id", ""), ev.get("name", ""), arguments if isinstance(arguments, dict) else {})
        elif kind == "response.done":
            tag = ((ev.get("response") or {}).get("metadata") or {}).get("tag")
            with self._lock:
                self._reply_running = False
                held, self._held_tool_results = self._held_tool_results, []
            for message in held:
                self._outbox.put(message)
            yield ReplyDone(tag)
        elif kind == "session.updated":
            granted = (ev.get("session") or {}).get("voice")
            if granted and granted.lower() != self._voice.lower():
                yield ProviderError(f"voice {self._voice} is not available in realtime - speaking as {granted}")
        elif kind == "error":
            yield ProviderError(json.dumps(ev.get("error"), ensure_ascii=False)[:300])
