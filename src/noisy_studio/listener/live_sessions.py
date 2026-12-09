"""The daemon's live sessions: a real-time model in front of a conversation's
reasoning model, inside the daemon (no script, no second microphone).

Glue between the daemon and `noisy_studio.realtime`:
- the capture loop feeds the microphone frames here while a session owns
  the mic (the state's realtime route);
- the conversation's own speech is relayed here (speech.py) instead of
  being played, and the real-time model passes it on;
- questions the real-time model forwards become messages in the
  conversation, as if the user had said them there;
- a ticker keeps the reply queue moving and the route alive.

Design: ~/noisy-labs/research/2026-12-09-realtime-provider-interface.md.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from noisy_studio.listener import speech
from noisy_studio.listener.live_speaker import LiveSpeaker
from noisy_studio.listener.state import ListenerState
from noisy_studio.realtime import prompts
from noisy_studio.realtime.audio import resample_pcm16
from noisy_studio.realtime.grok import GrokProvider
from noisy_studio.realtime.provider import RealtimeProvider, SessionConfig
from noisy_studio.realtime.session import LiveSession

TICK_SECONDS = 0.1
# Audio goes out in 100 ms pieces, as xAI's guide suggests: fewer, larger
# messages than the capture loop's 30 ms frames.
CHUNK_SECONDS = 0.1
# The conversation the real-time model starts from: its latest messages.
SEED_ITEMS = 40
# Overflowing the context (~400k characters, measured) loses its start
# silently, so the seed is capped well below that, keeping the newest part.
SEED_MAX_CHARS = 250_000
SPEED_RANGE = (0.7, 1.5)  # what the realtime API accepts
# A session bills while open (Grok: every open minute), so one nobody talks
# in closes by itself, and none outlives the cap.
IDLE_CLOSE_SECONDS = 10 * 60
MAX_SESSION_SECONDS = 60 * 60
FALLBACK_VOICE = "eve"


def send_to_conversation(state: ListenerState, agent: str, text: str) -> int:
    """Deliver text to a conversation as if the user had said it there."""
    utterance_id = state.create_utterance("user", "queued", agent=agent)
    state.add_transcript(text, utterance_id, addressee=agent)
    return utterance_id


def seed_text(utterances: list[dict]) -> str:
    """The conversation's latest messages - including earlier live talk, so a
    new session remembers what was said in the last one."""
    lines = []
    for utterance in utterances[-SEED_ITEMS:]:
        text = (utterance.get("text") or "").strip()
        role = utterance.get("role", "")
        speaker = prompts.SEED_LIVE_SPEAKER if utterance.get("live") and role == "claude" \
            else prompts.SEED_SPEAKERS.get(role)
        if text and speaker:
            lines.append(f"{speaker}: {text}")
    return "\n".join(lines)[-SEED_MAX_CHARS:]


class ConversationBridge:
    """The reasoning model as the real-time model sees it: forwarded
    questions land in the conversation like the user's own words."""

    def __init__(self, state: ListenerState, agent: str, provider_name: str) -> None:
        self._state, self._agent, self._provider_name = state, agent, provider_name

    def ask(self, question: str) -> bool:
        relay = prompts.REASONING_RELAY.format(provider=self._provider_name.capitalize(), question=question)
        send_to_conversation(self._state, self._agent, relay)
        self._state.add_event("realtime", f"forwarded to the reasoning model: {question[:120]}")
        return True


class ConversationRecorder:
    """Writes the live talk into the conversation as records: shown on the
    dashboard and remembered by the next session, never delivered to the
    reasoning model (that would cost it a turn per sentence)."""

    HEARD_STATUS = "delivered — to the live session"
    SAID_STATUS = "played — live session"
    CUT_STATUS = "played — live session, interrupted"

    def __init__(self, state: ListenerState, agent: str, speaker_label: str, voice: str) -> None:
        self._state, self._agent, self._speaker_label, self._voice = state, agent, speaker_label, voice

    def heard(self, text: str) -> None:
        self._state.create_utterance("user", self.HEARD_STATUS, text=text, agent=self._agent, live=True)

    def said(self, text: str) -> int:
        return self._state.create_utterance("claude", self.SAID_STATUS, text=text, agent=self._agent,
                                            speaker=self._speaker_label, voice=self._voice, live=True)

    def cut(self, record_id: int, text: str) -> None:
        self._state.update_utterance(record_id, text=text, status=self.CUT_STATUS)


@dataclass
class _Live:
    agent: str
    provider: RealtimeProvider
    session: LiveSession
    speaker: LiveSpeaker
    unsent_audio: bytearray = field(default_factory=bytearray)


class LiveSessions:
    def __init__(self, provider_factory: Callable[[], RealtimeProvider] = GrokProvider,
                 speaker_factory: Callable[[int], LiveSpeaker] = LiveSpeaker,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._provider_factory = provider_factory
        self._speaker_factory = speaker_factory
        self._clock = clock
        self._lock = threading.Lock()
        self._live: _Live | None = None
        self._state: ListenerState | None = None

    def bind(self, state: ListenerState, tick: bool = True) -> None:
        """Wire into the daemon's state; `tick` starts the background ticker."""
        self._state = state
        state.relay_to_live_session = self.relay
        if tick:
            threading.Thread(target=self._run_ticker, name="live-sessions", daemon=True).start()

    @property
    def available(self) -> bool:
        return True  # built in; a missing key shows up as a failed start

    @property
    def agent(self) -> str:
        with self._lock:
            return self._live.agent if self._live else ""

    # -- the dashboard's switch
    def start(self, agent: str) -> None:
        """Take the mic and the conversation's voice now; connect in the background."""
        state = self._require_state()
        self.stop()
        provider = self._provider_factory()
        speaker = self._speaker_factory(provider.capabilities.output_rate)
        voice, _language, _speed = speech.resolve_options(state, agent)
        session = LiveSession(speaker, ConversationBridge(state, agent, provider.name), clock=self._clock,
                              note=lambda message: state.add_event("realtime", message),
                              recorder=ConversationRecorder(state, agent, provider.name.capitalize(),
                                                            voice or FALLBACK_VOICE))
        live = _Live(agent, provider, session, speaker)
        with self._lock:
            self._live = live
        state.route_to_realtime(agent)  # before the model connects: no word reaches both
        state.add_event("realtime", f"live session starting for {agent}")
        threading.Thread(target=self._connect, args=(live,), name="live-connect", daemon=True).start()

    def stop(self, agent: str | None = None, reason: str = "ended") -> None:
        with self._lock:
            live = self._live
            if live is None or (agent is not None and live.agent != agent):
                return
            self._live = None
        live.session.close()
        live.speaker.close()
        if self._state is not None:
            self._state.end_realtime_route(live.agent)
            self._state.add_event("realtime", f"live session {reason} ({live.agent})")

    # -- the daemon's side
    def feed(self, pcm: bytes, sample_rate: int) -> None:
        """A capture-loop frame (PCM16 mono). Cheap: resample, batch, queue."""
        with self._lock:
            live = self._live
            if live is None:
                return
            live.unsent_audio += resample_pcm16(pcm, sample_rate, live.provider.capabilities.input_rate)
            chunk_bytes = int(live.provider.capabilities.input_rate * CHUNK_SECONDS) * 2
            if len(live.unsent_audio) < chunk_bytes:
                return
            chunk, live.unsent_audio = bytes(live.unsent_audio), bytearray()
        live.session.feed(chunk)

    def relay(self, agent: str, text: str) -> bool:
        """The conversation spoke; its live session passes it on. False when
        no live session fronts that conversation."""
        with self._lock:
            live = self._live
        if live is None or live.agent != agent or live.session.closed:
            return False
        live.session.deliver(text)
        return True

    def stats(self) -> dict | None:
        """The meter for the dashboard: context (reported or estimated), minutes, cost."""
        with self._lock:
            live = self._live
        if live is None:
            return None
        capabilities = live.provider.capabilities
        minutes = (self._clock() - live.session.started_at) / 60
        return {"agent": live.agent, "context_tokens": live.session.context_tokens,
                "context_limit_tokens": capabilities.context_limit_tokens, "minutes": round(minutes, 2),
                "cost_usd": round(minutes * capabilities.usd_per_open_minute, 3)}

    # -- internals
    def _require_state(self) -> ListenerState:
        if self._state is None:
            raise RuntimeError("LiveSessions.bind(state) was not called")
        return self._state

    def _config(self, agent: str) -> SessionConfig:
        state = self._require_state()
        voice, _language, speed = speech.resolve_options(state, agent)
        label = state.agent_labels.get(agent, agent)
        return SessionConfig(
            instructions=prompts.instructions(label),
            voice=voice or FALLBACK_VOICE,
            speed=min(max(speed, SPEED_RANGE[0]), SPEED_RANGE[1]),
            seed=seed_text(state.utterances(agent)),
            tools=(prompts.ASK_TOOL,),
        )

    def _connect(self, live: _Live) -> None:
        try:
            live.session.start(live.provider, self._config(live.agent))
        except Exception as error:  # noqa: BLE001 - any failure ends this start, visibly
            self._require_state().add_event("realtime", f"live session could not start: {error}")
            self.stop(live.agent, reason="failed")

    def _run_ticker(self) -> None:
        while True:
            time.sleep(TICK_SECONDS)
            try:
                self.tick()
            except Exception as error:  # noqa: BLE001 - a dead ticker would leave a paid session open
                self._require_state().add_event("realtime", f"live session ticker failed: {error}")
                self.stop(reason="stopped after an internal error")

    def tick(self) -> None:
        with self._lock:
            live = self._live
        if live is None:
            return
        now = self._clock()
        if live.session.closed:
            self.stop(live.agent, reason="closed by the provider")
        elif now - live.session.last_activity >= IDLE_CLOSE_SECONDS:
            self.stop(live.agent, reason=f"closed after {IDLE_CLOSE_SECONDS // 60} min without speech")
        elif now - live.session.started_at >= MAX_SESSION_SECONDS:
            self.stop(live.agent, reason=f"closed at the {MAX_SESSION_SECONDS // 60}-minute cap")
        else:
            live.session.pump()
            self._require_state().refresh_realtime_route(live.agent)


MANAGER = LiveSessions()
