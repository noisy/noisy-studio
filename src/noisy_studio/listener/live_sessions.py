"""The daemon's real-time sessions: a real-time model in front of a conversation's
reasoning model, inside the daemon (no script, no second microphone).

Glue between the daemon and `noisy_studio.realtime`:
- the capture loop feeds the microphone frames here while a session owns
  the mic (the state's realtime route);
- the conversation's own speech is relayed here (speech.py) instead of
  being played, and the real-time model passes it on;
- questions the real-time model forwards become messages in the
  conversation, as if the user had said them there;
- several sessions may be open, one per conversation; the mic follows the
  selected conversation: its session listens, the others are parked;
- a ticker keeps the reply queues moving, the route alive, warns before
  an idle session closes (an audio cue on the headset) and closes it;
- with Settings "at pauses", the live talk is batched to the reasoning
  model at pauses so it can correct the real-time model.

Design: ~/noisy-labs/research/2026-12-09-realtime-provider-interface.md.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from noisy_studio.listener import speech
from noisy_studio.listener.live_speaker import LiveSpeaker
from noisy_studio.listener.state import REALTIME_DELIVERY_PAUSES, ListenerState, voice_gender
from noisy_studio.realtime import prompts
from noisy_studio.realtime.audio import CLOSED_TONES_HZ, chime_pcm, resample_pcm16
from noisy_studio.realtime.grok import GrokProvider
from noisy_studio.realtime.provider import RealtimeProvider, SessionConfig
from noisy_studio.realtime.budget import BRIEF_CONFIRM_SHARE, LARGE_BRIEF_TOKENS
from noisy_studio.realtime.session import CHARS_PER_TOKEN, LiveSession

TICK_SECONDS = 0.1
# Audio goes out in 100 ms pieces, as xAI's guide suggests: fewer, larger
# messages than the capture loop's 30 ms frames.
CHUNK_SECONDS = 0.1
# The conversation the real-time model starts from: its latest messages, with
# separate quotas so a long live talk cannot crowd out the reasoning model's
# turns (and the other way round).
SEED_CONVERSATION_ITEMS = 30
SEED_LIVE_ITEMS = 20
# Overflowing the context (~400k characters, measured) loses its start
# silently, so the seed is capped well below that, keeping the newest part.
SEED_MAX_CHARS = 250_000
SPEED_RANGE = (0.7, 1.5)  # what the realtime API accepts
# A session bills while open (Grok: every open minute), so one nobody talks
# in closes by itself after the Settings limit (warned this long before, with
# an audio cue), and none outlives the cap.
CLOSE_WARNING_SECONDS = 60
MAX_SESSION_SECONDS = 60 * 60
# "At pauses": the live talk goes to the reasoning model once the session has
# been quiet this long.
DELIVERY_PAUSE_SECONDS = 20.0
# A session that ends by itself (idle, cap, provider) plays a low cue on the
# headset first, so a user still talking knows the mic went back.
CLOSED_CUE_SECONDS = 1.0
USER_LINE_PREFIX = "Krzysztof: "
FALLBACK_VOICE = "eve"
# Context the reasoning model briefed a conversation's real-time session with
# is kept (newest first) up to this much, so the next session starts with it.
BRIEF_KEEP_CHARS = 200_000
SESSION_ENDED_NOTE_KEY = "realtime-ended"
# A brief over LARGE_BRIEF_TOKENS, or one that takes the session past
# BRIEF_CONFIRM_SHARE of its window, is refused unless the reasoning model
# confirms it (large=True); every answer reports what the window holds. The
# numbers live in realtime/budget.py, shared with the tool's description.
# A reasoning-model answer its real-time session never voiced: back to catch-up.
UNVOICED_STATUS = "unheard — real-time ended before voicing it"


def _return_unvoiced(state: ListenerState, ref: int) -> None:
    """An answer its real-time session never voiced goes back to catch-up,
    which plays it with the daemon's own TTS: render that ahead now. Answers
    the session does voice never pay for a TTS clip."""
    state.update_utterance(ref, status=UNVOICED_STATUS, status_code="unheard")
    speech.render_ahead(state, ref)


def send_to_conversation(state: ListenerState, agent: str, text: str) -> int:
    """Deliver text to a conversation as if the user had said it there."""
    utterance_id = state.create_utterance("user", "queued", agent=agent)
    state.add_transcript(text, utterance_id, addressee=agent)
    return utterance_id


def seed_text(utterances: list[dict]) -> str:
    """The conversation's latest messages - including earlier live talk, so a
    new session remembers what was said in the last one."""
    quota = {True: SEED_LIVE_ITEMS, False: SEED_CONVERSATION_ITEMS}
    lines = []
    for utterance in reversed(utterances):
        text = (utterance.get("text") or "").strip()
        role = utterance.get("role", "")
        live = bool(utterance.get("live"))
        speaker = prompts.SEED_LIVE_SPEAKER if live and role == "claude" else prompts.SEED_SPEAKERS.get(role)
        text = _without_relay_wrapping(text)
        if not (text and speaker) or quota[live] == 0:
            continue
        quota[live] -= 1
        lines.append(f"{speaker}: {text}")
        if not any(quota.values()):
            break
    return "\n".join(reversed(lines))[-SEED_MAX_CHARS:]


# Settings > Real-time end silence: the pause that ends your turn in a session,
# separate from Auto's (Krzysztof, 2026-12-10: a faster rhythm). Grok's server
# VAD takes it as silence_duration_ms - not in the docs, but honoured: probed
# 2026-12-10, 300 ms -> the reply starts ~1.0 s after you stop, 1500 ms ->
# ~2.1 s; 0-10000 accepted. Zero is allowed on purpose, to be tried out: it may
# answer at every breath.
def _end_silence(state: ListenerState) -> int:
    return int(state.realtime_end_silence_ms)


def _language_hint(state: ListenerState) -> str:
    """Settings > Language, for the provider's transcription ("" when auto)."""
    language = state.language or ""
    return "" if language == "auto" else language


def _without_relay_wrapping(text: str) -> str:
    """A forwarded question seeds as the question itself; a batch of live talk
    sent to the reasoning model is already in the seed line by line."""
    if not text.startswith("[REAL-TIME"):
        return text
    start, end = text.find("«"), text.find("»")
    return text[start + 1:end].strip() if 0 <= start < end else ""


class ConversationBridge:
    """The reasoning model as the real-time model sees it: forwarded
    questions land in the conversation like the user's own words. One per
    session: its first question also says that whole files can be handed over
    (brief_realtime) - once, not with every question."""

    def __init__(self, state: ListenerState, agent: str, provider_name: str) -> None:
        self._state, self._agent, self._provider_name = state, agent, provider_name
        self._hinted = False

    def ask(self, question: str) -> bool:
        relay = prompts.REASONING_RELAY.format(question=question)
        if not self._hinted:
            relay += prompts.FIRST_RELAY_BRIEF_HINT
            self._hinted = True
        send_to_conversation(self._state, self._agent, relay)
        self._state.add_event("realtime", f"forwarded to the reasoning model: {question[:120]}")
        return True

    def request_context(self, topic: str) -> bool:
        send_to_conversation(self._state, self._agent, prompts.CONTEXT_REQUEST_RELAY.format(topic=topic))
        self._state.add_event("realtime", f"asked the reasoning model for context: {topic[:120]}")
        return True


class ConversationRecorder:
    """Writes the live talk into the conversation as records: shown on the
    dashboard and remembered by the next session, never delivered to the
    reasoning model by itself (that costs it a turn; see "at pauses")."""

    HEARING_STATUS = "transcribing (live)…"  # the dashboard's live caption
    HEARD_STATUS = "delivered — to real-time"
    # A reply is "playing" until its audio has played: a settled card never
    # changes status again, and a reply can still be cut short.
    SAYING_STATUS = "playing — real-time"
    SAID_STATUS = "played — real-time"
    CUT_STATUS = "played — real-time, interrupted"

    def __init__(self, state: ListenerState, agent: str, speaker_label: str, voice: str,
                 on_record: Callable[[str], None] = lambda _line: None) -> None:
        self._state, self._agent, self._speaker_label, self._voice = state, agent, speaker_label, voice
        self._on_record = on_record
        self._turn_records: dict[str, int] = {}  # a turn's key -> its record, while it may change
        self._finished_turns: set[str] = set()

    def hearing(self, key: str, text: str, final: bool) -> None:
        # A turn once heard stays heard: the provider's captions can still come
        # after it (or after a reply closed it) and only fill in its words.
        final = final or key in self._finished_turns
        code = "delivered" if final else "transcribing"
        status = self.HEARD_STATUS if final else self.HEARING_STATUS
        record = self._turn_records.get(key)
        if record is None:
            record = self._state.create_utterance("user", status, status_code=code, text=text, agent=self._agent, live=True)
            self._turn_records[key] = record
        else:
            self._state.update_utterance(record, text=text, status=status, status_code=code)
        if final and key not in self._finished_turns:
            self._finished_turns.add(key)
            self._on_record(f"{USER_LINE_PREFIX}{text}")

    def said(self, text: str) -> int:
        self._on_record(f"{prompts.SEED_LIVE_SPEAKER}: {text}")
        return self._state.create_utterance("claude", self.SAYING_STATUS, status_code="playing", text=text, agent=self._agent,
                                            speaker=self._speaker_label, voice=self._voice, live=True)

    def finished(self, record_id: int) -> None:
        self._state.update_utterance(record_id, status=self.SAID_STATUS, status_code="played")

    def cut(self, record_id: int, text: str) -> None:
        self._state.update_utterance(record_id, text=text, status=self.CUT_STATUS, status_code="played")
        self._on_record(f"(przerwane - Krzysztof usłyszał tylko: {text})")


@dataclass(frozen=True)
class BriefResult:
    delivered: bool  # an open session got it now (else it waits for the next one)
    refused: bool  # too large and not confirmed: nothing was kept
    tokens: int  # this brief, estimated
    context_tokens: int  # what the window holds now
    limit_tokens: int | None  # the window's size, once a session has told it
    id: str = ""  # to forget it later
    title: str = ""


@dataclass(frozen=True)
class Brief:
    """Context the reasoning model handed a conversation's real-time sessions:
    each one its own item in the model's conversation, so it can be forgotten."""
    id: str
    title: str
    text: str


BRIEF_TITLE_CHARS = 60


def brief_title(text: str) -> str:
    """A title for a brief that came without one: its first line, unmarked."""
    first = next((line.strip() for line in text.splitlines() if line.strip()), "Context")
    return first.lstrip("#*-> ").strip()[:BRIEF_TITLE_CHARS] or "Context"


@dataclass
class _Live:
    agent: str
    provider: RealtimeProvider
    session: LiveSession
    speaker: LiveSpeaker
    unsent_audio: bytearray = field(default_factory=bytearray)
    undelivered_talk: list[str] = field(default_factory=list)  # for "at pauses"
    warned_for: float | None = None  # the last_activity a closing warning was given for
    language: str = ""  # the transcription language it was given (Settings > Language)
    persona: str = ""  # the master rules it was given (character, voice)
    end_silence_ms: int = 0  # Settings > End silence: the pause that ends the user's turn
    voice: str = ""
    speed: float = 1.0


class LiveSessions:
    def __init__(self, provider_factory: Callable[[], RealtimeProvider] = GrokProvider,
                 speaker_factory: Callable[[int], LiveSpeaker] = LiveSpeaker,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._provider_factory = provider_factory
        self._speaker_factory = speaker_factory
        self._clock = clock
        # Serialize dashboard switches and routing changes separately from
        # the session map. Opening a speaker must not block mic frame lookup.
        self._lifecycle = threading.Lock()
        self._lock = threading.Lock()
        self._sessions: dict[str, _Live] = {}
        self._briefs: dict[str, list[Brief]] = {}  # per conversation, newest last
        self._context_limit_tokens: int | None = None  # the window, learnt from the last session opened
        self._state: ListenerState | None = None
        self._closed = threading.Event()
        self._ticker: threading.Thread | None = None

    def bind(self, state: ListenerState, tick: bool = True) -> None:
        """Wire into the daemon's state; `tick` starts the background ticker."""
        with self._lifecycle:
            if self._closed.is_set() or self._state is not None:
                raise RuntimeError("live sessions already bound or closed")
            self._state = state
            state.relay_to_live_session = self.relay
            if tick:
                self._ticker = threading.Thread(target=self._run_ticker, name="live-sessions", daemon=True)
                self._ticker.start()

    def shutdown(self) -> None:
        """Permanently stop accepting sessions before detaching the current ones."""
        with self._lifecycle:
            self._closed.set()
        self.stop(reason="daemon shutting down")
        if self._ticker and self._ticker is not threading.current_thread():
            self._ticker.join(timeout=1)

    @property
    def available(self) -> bool:
        return True  # built in; a missing key shows up as a failed start

    @property
    def agents(self) -> list[str]:
        with self._lock:
            return list(self._sessions)

    @property
    def mic_owner(self) -> str:
        """The conversation whose session hears the mic now ("" when none)."""
        if self._state is None:
            return ""
        owner = self._state.realtime_agent
        with self._lock:
            return owner if owner in self._sessions else ""

    # -- the dashboard's switches
    def start(self, agent: str) -> None:
        """Give this conversation a real-time session (or wake its parked one) and
        the mic. Connecting happens in the background."""
        with self._lifecycle:
            if self._closed.is_set():
                raise RuntimeError("live sessions closed")
            self._start(agent)

    def _start(self, agent: str) -> None:
        state = self._require_state()
        with self._lock:
            existing = self._sessions.get(agent)
        if existing is None and not state.active_input_device:
            # No microphone is open (the audio system is failing or recovering):
            # a session could not hear anything, and opening its speaker now
            # would call into PortAudio while the capture loop is resetting it.
            state.add_event("realtime_error", "real-time session could not start: no microphone is open right now")
            raise RuntimeError("no microphone is open right now")
        if existing is None:
            try:
                existing = self._open(agent)
            except Exception as error:  # e.g. no output device while the audio system recovers
                state.add_event("realtime_error", f"real-time session could not start: {error}")
                raise
        state.take_back_note(agent, SESSION_ENDED_NOTE_KEY)  # back before anything was said
        state.set_active_agent(agent)  # the mic follows the conversation
        self._give_mic_to(agent)

    def stop(self, agent: str | None = None, reason: str = "ended", cue: bool = False) -> None:
        """End one conversation's session, or every session. `cue`: it ended
        by itself - play the low "ended" cue on its speaker before closing it."""
        self._stop(agent, reason, cue)

    def _stop(self, agent: str | None, reason: str, cue: bool, *, expected: _Live | None = None,
              failure: Exception | None = None) -> None:
        with self._lifecycle:
            with self._lock:
                if expected is not None and self._sessions.get(expected.agent) is not expected:
                    return  # A late connection or ticker result belongs to a previous session.
                names = [agent] if agent is not None else list(self._sessions)
                closing = [self._sessions.pop(name) for name in names if name in self._sessions]
            if not closing:
                return
            state = self._require_state()
            for live in closing:
                state.note_for_next_message(live.agent, SESSION_ENDED_NOTE_KEY, prompts.SESSION_ENDED_NOTE.format(
                    at=time.strftime("%H:%M"), reason=reason))
                state.end_realtime_route(live.agent)
                late = getattr(live.speaker, "underflows", 0)
                audio = f"; {late} late audio callbacks (possible clicks)" if late else ""
                state.add_event("realtime", f"real-time session {reason} ({live.agent}){audio}")
            self._publish_live_agents()
            if failure is not None:  # last: a warning is written to disk, and the mic must not wait for it
                state.add_event("realtime_error", f"real-time session could not start: {failure}")

        # Only the detached objects remain to close. A new session can start
        # while its predecessor is waiting for the provider to disconnect.
        for live in closing:
            live.session.close()
            if cue:
                live.speaker.flush()
                live.speaker.play(chime_pcm(live.provider.capabilities.output_rate, CLOSED_TONES_HZ))
                timer = threading.Timer(CLOSED_CUE_SECONDS, live.speaker.close)
                timer.daemon = True
                timer.start()
            else:
                live.speaker.close()

    def brief(self, agent: str, text: str, large: bool = False, title: str = "") -> BriefResult:
        """The reasoning model hands its real-time session context (files,
        docs, notes) - quietly. Kept for the conversation, so a session
        started later begins with it. A large brief, or one that fills more
        than half the window, needs large=True; otherwise nothing is kept."""
        tokens = round(len(text) / CHARS_PER_TOKEN)
        held, limit = self._context_held(agent)
        too_big = tokens > LARGE_BRIEF_TOKENS or (limit is not None and held + tokens > limit * BRIEF_CONFIRM_SHARE)
        if too_big and not large:
            self._require_state().add_event("realtime", f"brief of ~{tokens:,} tokens refused until confirmed ({agent})")
            return BriefResult(delivered=False, refused=True, tokens=tokens, context_tokens=held, limit_tokens=limit)
        kept = Brief(id=f"brief_{uuid.uuid4().hex[:12]}", title=title.strip()[:BRIEF_TITLE_CHARS] or brief_title(text),
                     text=text)
        dropped: list[Brief] = []
        with self._lock:
            briefs = self._briefs.setdefault(agent, [])
            briefs.append(kept)
            while len(briefs) > 1 and sum(len(b.text) for b in briefs) > BRIEF_KEEP_CHARS:
                dropped.append(briefs.pop(0))
            live = self._sessions.get(agent)
        for old in dropped:  # the oldest give way, in the open session too
            if live is not None:
                live.session.forget(old.id)
        delivered = live is not None and live.session.brief(text, item_id=kept.id, title=kept.title)
        self._require_state().add_event(
            "realtime", f"briefed «{kept.title}» with {len(text):,} characters of context ({agent})"
            + ("" if delivered else " - kept for its next real-time session"))
        held, limit = self._context_held(agent)
        return BriefResult(delivered=delivered, refused=False, tokens=tokens, context_tokens=held, limit_tokens=limit,
                           id=kept.id, title=kept.title)

    def forget(self, agent: str, brief_id: str) -> bool:
        """Take a brief back: out of the open session's context, and not given
        to the next one. True when the conversation had it."""
        with self._lock:
            live = self._sessions.get(agent)
        dropped = self._drop_brief(agent, brief_id)
        forgotten = live is not None and live.session.forget(brief_id)
        if dropped or forgotten:
            self._require_state().add_event("realtime", f"brief {brief_id} forgotten ({agent})")
        return dropped or forgotten

    def briefs(self, agent: str) -> list[dict]:
        """The context kept for a conversation (what its next session starts with)."""
        with self._lock:
            return [{"id": b.id, "title": b.title, "tokens": round(len(b.text) / CHARS_PER_TOKEN)}
                    for b in self._briefs.get(agent, [])]

    def _drop_brief(self, agent: str, brief_id: str) -> bool:
        with self._lock:
            briefs = self._briefs.get(agent, [])
            kept = [b for b in briefs if b.id != brief_id]
            self._briefs[agent] = kept
            return len(kept) != len(briefs)

    def _context_held(self, agent: str) -> tuple[int, int | None]:
        """What the conversation's real-time window holds (the open session's
        count, else the kept briefs a new session would start with) and its size."""
        with self._lock:
            live = self._sessions.get(agent)
            kept = sum(len(b.text) for b in self._briefs.get(agent, []))
            limit = self._context_limit_tokens
        if live is not None:
            return live.session.context_tokens, live.provider.capabilities.context_limit_tokens
        return round(kept / CHARS_PER_TOKEN), limit

    def keep_open(self, agent: str) -> None:
        with self._lock:
            live = self._sessions.get(agent)
        if live is not None:
            live.session.keep_open()

    # -- the daemon's side
    def feed(self, pcm: bytes, sample_rate: int) -> None:
        """A capture-loop frame (PCM16 mono) for the mic's session. Cheap:
        resample, batch, queue - never waits on the network."""
        owner = self._require_state().realtime_agent
        with self._lock:
            live = self._sessions.get(owner)
            if live is None:
                return
            live.unsent_audio += resample_pcm16(pcm, sample_rate, live.provider.capabilities.input_rate)
            chunk_bytes = int(live.provider.capabilities.input_rate * CHUNK_SECONDS) * 2
            if len(live.unsent_audio) < chunk_bytes:
                return
            chunk, live.unsent_audio = bytes(live.unsent_audio), bytearray()
        live.session.feed(chunk)

    def relay(self, agent: str, text: str, ref: int = 0) -> bool:
        """The conversation spoke; its real-time session passes it on (a parked
        one on return). `ref` is the utterance: should the session end before
        voicing it, it goes back to unheard. False when that conversation has
        no real-time session."""
        with self._lock:
            live = self._sessions.get(agent)
        if live is None or live.session.closed:
            return False
        live.session.deliver(text, ref=ref)
        return True

    def stats(self) -> dict | None:
        """The mic's session meter (the dashboard's original shape)."""
        owner = self.mic_owner
        return self.sessions().get(owner) if owner else None

    def sessions(self) -> dict[str, dict]:
        """Every session for the dashboard: state, meter, and when an idle one closes."""
        if self._state is None:
            return {}  # not wired into a daemon (tests, tools): no sessions
        owner = self._state.realtime_agent
        idle_limit = self._idle_limit_seconds()
        now = self._clock()
        with self._lock:
            sessions = list(self._sessions.values())
        report = {}
        for live in sessions:
            capabilities = live.provider.capabilities
            minutes = (now - live.session.started_at) / 60
            closes_in = idle_limit - (now - live.session.last_activity)
            report[live.agent] = {
                "agent": live.agent,
                "state": "live" if live.agent == owner else "parked",
                "context_tokens": live.session.context_tokens,
                "context_limit_tokens": capabilities.context_limit_tokens,
                "minutes": round(minutes, 2),
                "cost_usd": round(minutes * capabilities.usd_per_open_minute, 3),
                "closing_in": round(max(0.0, closes_in)) if closes_in <= CLOSE_WARNING_SECONDS else None,
                "context_parts": live.session.context_parts(),
            }
        return report

    # -- internals
    def _require_state(self) -> ListenerState:
        if self._state is None:
            raise RuntimeError("LiveSessions.bind(state) was not called")
        return self._state

    def _idle_limit_seconds(self) -> float:
        return self._require_state().realtime_idle_minutes * 60

    def _open(self, agent: str) -> _Live:
        state = self._require_state()
        provider = self._provider_factory()
        self._context_limit_tokens = provider.capabilities.context_limit_tokens
        speaker = self._speaker_factory(provider.capabilities.output_rate)
        voice, _language, _speed = speech.resolve_options(state, agent)
        recorder = ConversationRecorder(state, agent, prompts.REALTIME_SPEAKER_LABEL, voice or FALLBACK_VOICE,
                                        on_record=lambda line: self._note_talk(agent, line))
        session = LiveSession(speaker, ConversationBridge(state, agent, provider.name), clock=self._clock,
                              note=lambda message: state.add_event("realtime", message), recorder=recorder,
                              voiced=lambda ref: state.update_utterance(ref, status=speech.LIVE_SESSION_VOICED_STATUS, status_code="played"),
                              unvoiced=lambda ref: _return_unvoiced(state, ref),
                              forgotten=lambda item_id: self._drop_brief(agent, item_id))
        live = _Live(agent, provider, session, speaker, language=_language_hint(state))
        live.persona, live.voice, live.speed = self._persona(agent)
        live.end_silence_ms = _end_silence(state)
        with self._lock:
            self._sessions[agent] = live
        self._publish_live_agents()
        state.add_event("realtime", f"real-time session starting for {agent}")
        threading.Thread(target=self._connect, args=(live,), name="live-connect", daemon=True).start()
        return live

    def _note_talk(self, agent: str, line: str) -> None:
        """A recorded line of live talk, kept for "at pauses" (the adapter's
        thread writes, the ticker takes - hence the lock)."""
        with self._lock:
            live = self._sessions.get(agent)
            if live is not None:
                live.undelivered_talk.append(line)

    def _give_mic_to(self, agent: str) -> None:
        """The one session that listens; every other one is parked."""
        with self._lock:
            sessions = list(self._sessions.values())
        for live in sessions:
            if live.agent != agent:
                live.session.park()
        target = next((live for live in sessions if live.agent == agent), None)
        if target is not None:
            self._require_state().route_to_realtime(agent)  # before the model hears: no word reaches both
            target.session.unpark()

    def _release_mic(self) -> None:
        """The selected conversation has no session: the mic goes back to
        transcription; every session waits parked."""
        state = self._require_state()
        owner = state.realtime_agent
        with self._lock:
            live = self._sessions.get(owner)
        if live is not None:
            live.session.park()
        state.end_realtime_route()

    def _publish_live_agents(self) -> None:
        with self._lock:
            agents = frozenset(self._sessions)
        self._require_state().set_live_agents(agents)

    def _persona(self, agent: str) -> tuple[str, str, float]:
        """The master rules for the conversation's character and voice, the
        voice and the speed - what the session follows when they change."""
        state = self._require_state()
        voice, _language, speed = speech.resolve_options(state, agent)
        voice = voice or FALLBACK_VOICE
        rules = prompts.persona(state.character(agent), voice, voice_gender(voice))
        return rules, voice, min(max(speed, SPEED_RANGE[0]), SPEED_RANGE[1])

    def _instructions(self, agent: str, persona: str) -> str:
        label = self._require_state().agent_labels.get(agent, agent)
        return prompts.instructions(label, persona)

    def _config(self, agent: str) -> SessionConfig:
        state = self._require_state()
        persona, voice, speed = self._persona(agent)
        # Briefs are not in the seed: each goes in as its own item on connect,
        # so it can be forgotten later (_connect).
        seed = seed_text(state.utterances(agent))
        return SessionConfig(
            instructions=self._instructions(agent, persona),
            voice=voice,
            language=_language_hint(state),
            end_silence_ms=_end_silence(state),
            speed=speed,
            seed=seed[-SEED_MAX_CHARS:],
            tools=(prompts.ASK_TOOL, prompts.REQUEST_CONTEXT_TOOL, prompts.FORGET_CONTEXT_TOOL),
        )

    def _connect(self, live: _Live) -> None:
        try:
            live.session.start(live.provider, self._config(live.agent))
            with self._lock:
                kept = list(self._briefs.get(live.agent, []))
            for brief in kept:
                live.session.brief(brief.text, item_id=brief.id, title=brief.title)
        except Exception as error:  # noqa: BLE001 - any failure ends this start, visibly
            self._stop(live.agent, reason="failed", cue=False, expected=live, failure=error)

    def _run_ticker(self) -> None:
        while not self._closed.wait(TICK_SECONDS):
            try:
                self.tick()
            except Exception as error:  # noqa: BLE001 - a dead ticker would leave paid sessions open
                self._require_state().add_event("realtime_error", f"real-time session ticker failed: {error}")
                self.stop(reason="stopped after an internal error")

    def tick(self) -> None:
        state = self._require_state()
        with self._lock:
            sessions = list(self._sessions.values())
        if not sessions:
            return
        self._follow_the_selected_conversation()
        now = self._clock()
        idle_limit = self._idle_limit_seconds()
        for live in sessions:
            idle = now - live.session.last_activity
            if live.session.closed:
                self._stop(live.agent, expected=live, reason="closed by the provider", cue=True)
            elif idle >= idle_limit:
                self._stop(live.agent, expected=live, reason=f"closed after {round(idle_limit / 60)} min without use", cue=True)
            elif now - live.session.started_at >= MAX_SESSION_SECONDS:
                self._stop(live.agent, expected=live, reason=f"closed at the {MAX_SESSION_SECONDS // 60}-minute cap", cue=True)
            else:
                if idle >= idle_limit - CLOSE_WARNING_SECONDS:
                    self._warn_before_closing(live)
                self._follow_the_language(live)
                self._follow_the_persona(live)
                self._follow_the_end_silence(live)
                self._follow_the_output(live)
                live.session.pump()
                self._deliver_talk_at_a_pause(live, now)
        owner = state.realtime_agent
        if owner:
            state.refresh_realtime_route(owner)

    def _follow_the_selected_conversation(self) -> None:
        """The mic follows the selected conversation. "Mute all agents" pauses
        real-time sessions too: they wait parked, answers kept for later, and your
        words go to the conversation as usual until you unmute."""
        with self._lifecycle:
            state = self._require_state()
            selected, owner = state.active_agent or "", state.realtime_agent
            with self._lock:
                has_session = selected in self._sessions
            if has_session and not state.voice_muted and selected != owner:
                self._give_mic_to(selected)
            elif (not has_session or state.voice_muted) and owner:
                self._release_mic()

    def _follow_the_output(self, live: _Live) -> None:
        """The Mac's default output changed (another headset, Teams sharing a
        screen with sound): the session's voice moves too, as every reply does."""
        try:
            if live.speaker.follow_default_output():
                self._require_state().add_event("realtime", "real-time voice moved to the Mac's new default output")
        except Exception as error:  # noqa: BLE001 - a device that will not open keeps the old one playing
            self._require_state().add_event("realtime", f"real-time voice stayed on its output: {error}")

    def _follow_the_language(self, live: _Live) -> None:
        """Settings > Language changed: no restart, the open session follows."""
        language = _language_hint(self._require_state())
        if language != live.language:
            live.language = language
            live.session.set_language(language)

    def _follow_the_end_silence(self, live: _Live) -> None:
        end_silence_ms = _end_silence(self._require_state())
        if end_silence_ms != live.end_silence_ms:
            live.end_silence_ms = end_silence_ms
            live.session.set_end_silence(end_silence_ms)

    def _follow_the_persona(self, live: _Live) -> None:
        """Character sliders or voice changed in Noisy Studio: the open
        session takes the new rules (and voice, speed) without a restart."""
        persona, voice, speed = self._persona(live.agent)
        if persona != live.persona:
            live.persona = persona
            live.session.set_instructions(self._instructions(live.agent, persona))
        if (voice, speed) != (live.voice, live.speed):
            live.voice, live.speed = voice, speed
            live.session.set_voice(voice, speed)

    def _warn_before_closing(self, live: _Live) -> None:
        """Once per idle stretch: a soft chime on the headset and a note."""
        if live.warned_for == live.session.last_activity:
            return
        live.warned_for = live.session.last_activity
        state = self._require_state()
        state.add_event("realtime", f"real-time session ({live.agent}) closes in {CLOSE_WARNING_SECONDS} s unless used")
        with self._lock:
            owner_live = self._sessions.get(state.realtime_agent)
        speaker = (owner_live or live).speaker
        speaker.play(chime_pcm(live.provider.capabilities.output_rate))

    def _deliver_talk_at_a_pause(self, live: _Live, now: float) -> None:
        state = self._require_state()
        if state.realtime_delivery != REALTIME_DELIVERY_PAUSES or not live.undelivered_talk:
            return
        if now - live.session.last_activity < DELIVERY_PAUSE_SECONDS or not live.session.quiet:
            return
        with self._lock:
            lines, live.undelivered_talk = live.undelivered_talk, []
        if not any(line.startswith(USER_LINE_PREFIX) for line in lines):
            # Only the model talking (say, voicing a correction): sending that
            # back would invite a correction of the correction.
            return
        talk = "\n".join(lines)
        digest = prompts.LIVE_TALK_DIGEST.format(talk=talk)
        send_to_conversation(state, live.agent, digest)
        state.add_event("realtime", f"live talk sent to the reasoning model ({live.agent})")
