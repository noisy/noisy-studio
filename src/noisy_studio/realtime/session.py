"""One conversation's real-time session: the real-time model talks, the reasoning
model behind it answers what needs the code.

LiveSession owns what no provider does for us: one reply at a time (Grok
drops a reply request made while one runs, OpenAI errors), answers from the
reasoning model held until the real-time model and the user are both quiet,
barge-in on the daemon's speaker, and the questions the real-time model
forwards. Events arrive on the adapter's thread, deliveries on the daemon's;
a lock keeps the state whole, and nothing it calls may block.
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from noisy_studio.realtime import prompts
from noisy_studio.realtime.events import (
    AssistantAudio,
    AssistantTranscript,
    Closed,
    Event,
    ReplyDone,
    ReplyStarted,
    SpeechStarted,
    SpeechStopped,
    ToolCall,
    UserTranscript,
)
from noisy_studio.realtime.provider import ProviderSession, RealtimeProvider, SessionConfig

# Grok silently drops a reply request sent right after a reply ends
# (measured 2026-12-09); waiting this long costs little with any provider.
REPLY_SETTLE_SECONDS = 0.8
# A requested reply that never starts (the provider dropped it despite the
# adapter's retries) must not hold every later answer forever: past this the
# reply is asked for once more, then given up - the answer stays in the
# model's context either way, and the give-up is logged.
REPLY_START_TIMEOUT_SECONDS = 8.0
REPLY_REQUESTS_PER_ANSWER = 2
# The real-time model may forward at most this many questions a minute, so a
# loop of "let me ask" cannot flood the reasoning model with turns.
ASK_LIMIT_PER_MINUTE = 4
ASK_WINDOW_SECONDS = 60.0
# Without usage from the provider (Grok reports 0) the context is estimated
# from the text that went in. Polish costs more tokens per character than
# English: err high. Audio may cost more than its transcript - a floor.
CHARS_PER_TOKEN = 3.0
INJECTED_REMEMBERED = 8


@dataclass(frozen=True)
class _Answer:
    """Something to voice: an answer (text) or, with no text, a plain turn
    for the model to speak after a question it could not forward."""

    text: str | None
    ref: int = 0  # the daemon's utterance id, handed back if never voiced


class Delivery(Enum):
    WHEN_IDLE = "when_idle"  # say it at the next quiet moment
    SILENT = "silent"  # only make it known (a parked session)


class Speaker(Protocol):
    def play(self, pcm: bytes) -> None: ...

    def flush(self) -> None:
        """Stop at once and drop what is queued (barge-in)."""

    @property
    def busy(self) -> bool: ...

    @property
    def played_bytes(self) -> int:
        """Audio actually played so far (a running count)."""


class ReasoningModel(Protocol):
    def ask(self, question: str) -> bool:
        """Hand a forwarded question to the conversation; False if it could not."""

    def request_context(self, topic: str) -> bool:
        """Ask the conversation's reasoning model to brief the session on a topic."""


class Recorder(Protocol):
    """Where the exchanges with the real-time model are written down."""

    def hearing(self, key: str, text: str, final: bool) -> None:
        """What the user is saying to the real-time model: the turn `key` so
        far (live captions), or all of it once `final`."""

    def said(self, text: str) -> int:
        """A reply of the real-time model, still playing; returns its record's id."""

    def finished(self, record_id: int) -> None:
        """That reply played to the end."""

    def cut(self, record_id: int, text: str) -> None:
        """The user interrupted that reply (or left): only `text` was heard."""


class _NoRecord:
    def hearing(self, key: str, text: str, final: bool) -> None:
        pass

    def said(self, text: str) -> int:
        return 0

    def finished(self, record_id: int) -> None:
        pass

    def cut(self, record_id: int, text: str) -> None:
        pass


# An interruption this close to the end of a reply cuts nothing worth noting.
HEARD_IN_FULL = 0.97


def heard_part(text: str, fraction: float) -> str:
    """The words of a reply that played before the user cut in (by share of its audio)."""
    words = text.split()
    kept = max(1, round(len(words) * fraction))
    return text if kept >= len(words) else " ".join(words[:kept]) + " …"


class _Reply:
    """The reply on the speaker: how much of its audio came, how much played."""

    def __init__(self, played_mark: int) -> None:
        self.played_mark = played_mark
        self.received = 0
        self.text = ""
        self.record_id = 0
        self.heard_fraction: float | None = None  # set when the user cut in
        self.settled = False  # its record says how it ended (finished or cut)


class LiveSession:
    def __init__(self, speaker: Speaker, reasoning: ReasoningModel,
                 clock: Callable[[], float] = time.monotonic,
                 note: Callable[[str], None] = lambda _message: None,
                 recorder: Recorder | None = None,
                 voiced: Callable[[int], None] = lambda _ref: None,
                 unvoiced: Callable[[int], None] = lambda _ref: None,
                 forgotten: Callable[[str], None] = lambda _item_id: None) -> None:
        self._speaker = speaker
        self._reasoning = reasoning
        self._recorder = recorder or _NoRecord()
        # Answers handed over but never voiced (session closed, reply lost)
        # go back to the daemon, so they wait for catch-up instead of vanishing.
        self._unvoiced = unvoiced
        self._voiced = voiced  # the answer's reply was spoken through: it is the user's now
        self._forgotten = forgotten  # a brief the real-time model forgot (forget_context): not kept either
        self._voicing: _Answer | None = None  # requested, not started yet
        self._speaking_answer: _Answer | None = None  # the answer the running reply voices
        self._reply: _Reply | None = None
        # The user's turns being captioned: key -> text so far, until final.
        self._turn_text: dict[str, str] = {}
        self._open_turns: set[str] = set()
        self._turns = 0
        # Text we put into the model's context. With live captions on, Grok's
        # transcription also echoes it (seen 2026-12-10: a relayed answer was
        # recorded as the user's words, glued to them) - never the user's.
        self._injected: deque[str] = deque(maxlen=INJECTED_REMEMBERED)
        self._clock = clock
        self._note = note  # something the user should be able to find in the event log
        self._lock = threading.RLock()
        self._provider: ProviderSession | None = None
        self._pending: deque[_Answer] = deque()
        self._reply_active = False
        self._requested_at: float | None = None  # our reply request, until it starts
        self._requests_for_answer = 0
        self._reply_ended_at = float("-inf")
        self._user_speaking = False
        self._asks: deque[float] = deque()
        self._tags = 0
        self.closed = False
        self.parked = False  # not the mic's: hears nothing, says nothing, keeps answers
        self._awaited_context: list[str] = []  # topics it asked context for, not yet briefed
        self.started_at = clock()
        self.last_activity = self.started_at  # speech either way, or an answer to pass on
        self.context_chars = 0
        self._instruction_chars = 0
        self._history_chars = 0
        self._briefs: dict[str, tuple[str, int]] = {}  # item id -> (title, characters), in order
        self._reported_tokens: int | None = None

    def start(self, provider: RealtimeProvider, config: SessionConfig) -> None:
        """Connect (blocks for the handshake). Answers delivered meanwhile wait."""
        session = provider.connect(config, self.on_event)
        with self._lock:
            if self.closed:  # stopped while connecting
                session.close()
                return
            self._provider = session
            self._instruction_chars, self._history_chars = len(config.instructions), len(config.seed)
            self.context_chars += len(config.instructions) + len(config.seed)
            if self.parked:
                session.set_listening(False)
        self.pump()

    def park(self) -> None:
        """Another conversation took the mic: stop listening and talking.
        Answers that arrive meanwhile wait to be voiced on return."""
        with self._lock:
            if self.parked or self.closed:
                return
            self.parked = True
            self.last_activity = self._clock()  # the idle limit counts from here
            self._user_speaking = False
            if self._reply_active or self._speaker.busy:
                # Left mid-reply: what played is recorded as cut, the rest is
                # not spoken into an empty room, and an answer still being
                # voiced is voiced again in full on return (as a muted clip
                # would be).
                self._note_interruption()
                if self._reply_active:
                    if self._speaking_answer is not None:
                        self._pending.appendleft(self._speaking_answer)
                        self._speaking_answer = None
                    if self._provider is not None:
                        self._provider.cancel()
            self._speaker.flush()
            if self._provider is not None:
                self._provider.set_listening(False)

    def unpark(self) -> None:
        with self._lock:
            if not self.parked or self.closed:
                return
            self.parked = False
            self.last_activity = self._clock()
            if self._provider is not None:
                self._provider.set_listening(True)
        self.pump()

    def brief(self, text: str, item_id: str | None = None, title: str = "") -> bool:
        """Context from the reasoning model (files, docs, notes): remembered,
        never answered. False while not connected - the manager briefs it on
        connect then. With an id it can be forgotten (forget). If the real-time
        model asked for context, it is also told it arrived: the brief itself
        is silent, so it would keep waiting."""
        labelled = f"{prompts.BRIEF_LABEL} «{title}»\n{text}" if title else f"{prompts.BRIEF_LABEL}\n{text}"
        with self._lock:
            if self._provider is None or self.closed:
                return False
            self.context_chars += len(labelled)
            self._injected.append(labelled)
            self._provider.add_context(labelled, item_id)
            if item_id:
                self._briefs[item_id] = (title, len(labelled))
            answered, self._awaited_context = self._awaited_context, []
        if answered:
            topics = ", ".join(f"«{topic}»" for topic in answered)
            self.deliver(prompts.CONTEXT_ARRIVED_NOTE.format(topics=topics))
        return True

    def forget(self, item_id: str) -> bool:
        """Take a brief back out of the model's context. True when it had it."""
        with self._lock:
            known = self._briefs.pop(item_id, None)
            if known is None or self._provider is None or self.closed:
                return False
            self._provider.remove_context(item_id)
            self.context_chars = max(0, self.context_chars - known[1])
            return True

    def context_parts(self) -> list[dict]:
        """What the window holds, for the dashboard: instructions, the history it
        started from, each brief by title, and the talk since (the rest)."""
        with self._lock:
            briefs = [{"kind": "brief", "id": item_id, "title": title, "tokens": round(chars / CHARS_PER_TOKEN)}
                      for item_id, (title, chars) in self._briefs.items()]
            known = self._instruction_chars + self._history_chars + sum(chars for _t, chars in self._briefs.values())
            talk = max(0, self.context_chars - known)
            return [{"kind": "instructions", "tokens": round(self._instruction_chars / CHARS_PER_TOKEN)},
                    {"kind": "history", "tokens": round(self._history_chars / CHARS_PER_TOKEN)},
                    *briefs,
                    {"kind": "talk", "tokens": round(talk / CHARS_PER_TOKEN)}]

    def set_instructions(self, instructions: str) -> None:
        """The conversation's character or voice changed: new rules from now on."""
        with self._lock:
            if self._provider is not None and not self.closed:
                self._provider.update(instructions=instructions)

    def set_voice(self, voice: str, speed: float) -> None:
        with self._lock:
            if self._provider is not None and not self.closed:
                self._provider.update(voice=voice, speed=speed)

    def set_end_silence(self, end_silence_ms: int) -> None:
        with self._lock:
            if self._provider is not None and not self.closed:
                self._provider.update(end_silence_ms=end_silence_ms)

    def set_language(self, language: str) -> None:
        """Settings > Language changed: transcribe the user in it from now on."""
        with self._lock:
            if self._provider is not None and not self.closed:
                self._provider.update(language=language)

    def keep_open(self) -> None:
        """The user asked to keep it: the idle limit starts over."""
        with self._lock:
            self.last_activity = self._clock()

    @property
    def quiet(self) -> bool:
        """Nobody is talking and nothing is waiting to be said."""
        with self._lock:
            return not (self._reply_active or self._user_speaking or self._speaker.busy or self._pending)

    @property
    def context_tokens(self) -> int:
        """The provider's own count when it reports one, else the estimate."""
        with self._lock:
            if self._reported_tokens is not None:
                return self._reported_tokens
            return int(self.context_chars / CHARS_PER_TOKEN)

    # -- the daemon's side
    def feed(self, pcm: bytes) -> None:
        """Microphone audio while this session owns the mic."""
        if self._provider is not None and not self.closed and not self.parked:
            self._provider.send_audio(pcm)

    def deliver(self, text: str, when: Delivery = Delivery.WHEN_IDLE, ref: int = 0) -> None:
        """An answer from the reasoning model, for the real-time model to pass
        on. Not activity: a parked session collecting answers still closes
        when unused - and hands back the ones it never voiced."""
        with self._lock:
            if self.closed:
                self._hand_back(_Answer(text, ref))
                return
            self.context_chars += len(text)
            if when is Delivery.SILENT and self._provider is not None:
                self._add_context(f"{prompts.ANSWER_LABEL} {text}")
                return
            self._pending.append(_Answer(text, ref))  # also while still connecting
        self.pump()

    def pump(self) -> None:
        """Pass on the next held answer if everyone is quiet. Called after
        every event and on a timer (the speaker draining has no event)."""
        with self._lock:
            self._give_up_on_a_lost_request()
            self._settle_a_played_reply()
            if not self._pending or self._provider is None or self.closed or self.parked:
                return
            if self._reply_active or self._user_speaking or self._speaker.busy:
                return
            if self._clock() - self._reply_ended_at < REPLY_SETTLE_SECONDS:
                return
            answer = self._pending.popleft()
            if answer.text is not None:
                self._add_context(f"{prompts.ANSWER_LABEL} {answer.text}")
            self._voicing = answer
            self._requests_for_answer = 0
            self._request_reply()

    def _add_context(self, text: str) -> None:
        self._injected.append(text)
        self._provider.add_context(text)

    def _without_injected_text(self, caption: str) -> str:
        for injected in self._injected:
            if caption.startswith(injected):
                caption = caption[len(injected):].strip()
            elif injected.startswith(caption):
                return ""  # still the echo, part way through
        return caption

    def _request_reply(self) -> None:
        self._tags += 1
        self._requests_for_answer += 1
        self._provider.respond(f"answer-{self._tags}")
        # Counted as running at once: until ReplyStarted arrives, a second
        # request would be dropped (Grok) or refused (OpenAI).
        self._reply_active = True
        self._requested_at = self._clock()

    def _give_up_on_a_lost_request(self) -> None:
        if self._requested_at is None or self._clock() - self._requested_at < REPLY_START_TIMEOUT_SECONDS:
            return
        if self._requests_for_answer < REPLY_REQUESTS_PER_ANSWER and self._provider is not None:
            self._request_reply()
            return
        self._requested_at = None
        self._reply_active = False  # nothing played, so nothing to settle after
        self._note("the real-time model did not voice an answer; it waits for catch-up")
        self._hand_back(self._voicing)
        self._voicing = None

    def _hand_back(self, answer: _Answer | None) -> None:
        if answer is not None and answer.ref:
            self._unvoiced(answer.ref)

    def close(self) -> None:
        with self._lock:
            provider, self._provider = self._provider, None
            self.closed = True
            unvoiced = [answer for answer in (self._voicing, self._speaking_answer, *self._pending) if answer is not None]
            self._speaking_answer = None
            reply = self._reply
            if reply is not None and reply.record_id and not reply.settled:
                self._recorder.finished(reply.record_id)  # no card is left "playing"
                reply.settled = True
            self._close_open_turns()  # nor one "transcribing"
            self._pending.clear()
            self._voicing = None
        for answer in unvoiced:
            self._hand_back(answer)
        if provider is not None:
            provider.close()

    # -- the provider's side
    def on_event(self, event: Event) -> None:
        with self._lock:
            match event:
                case SpeechStarted():
                    self._close_open_turns()  # a new turn: earlier captions are done
                    self._user_speaking = True
                    self.last_activity = self._clock()
                    self._note_interruption()
                    self._speaker.flush()  # barge-in: the model stops being heard at once
                case SpeechStopped():
                    self._user_speaking = False
                case AssistantAudio(pcm=pcm):
                    if self._reply is not None:
                        self._reply.received += len(pcm)
                    if not self.parked:  # a reply's tail after parking is not heard by anyone
                        self._speaker.play(pcm)
                case ReplyStarted():
                    self._close_open_turns()
                    self._reply_active = True
                    self._requested_at = None
                    self._speaking_answer, self._voicing = self._voicing, None
                    self.last_activity = self._clock()
                    self._reply = _Reply(self._speaker.played_bytes)
                case ReplyDone(usage=usage):
                    self._reply_active = False
                    self._requested_at = None
                    if self._speaking_answer is not None and self._speaking_answer.ref:
                        self._voiced(self._speaking_answer.ref)
                    self._speaking_answer = None
                    self._reply_ended_at = self._clock()
                    if usage is not None:
                        self._reported_tokens = usage.input_tokens + usage.output_tokens
                case UserTranscript(text=text, item_id=item_id, final=final):
                    self._caption(text.strip(), item_id, final)
                case AssistantTranscript(text=text):
                    self.context_chars += len(text)
                    self._record_reply(text.strip())
                case ToolCall():
                    self._answer_tool(event)
                case Closed():
                    self.closed = True
        self.pump()

    def _caption(self, text: str, item_id: str, final: bool) -> None:
        """A turn's transcript so far. The provider may call it final more than
        once while the user still speaks; it is final once they have stopped."""
        text = self._without_injected_text(text)
        if not text:
            return
        if not item_id:
            self._turns += 1
            item_id = f"turn-{self._turns}"
        final = final and not self._user_speaking
        self.context_chars += len(text) - len(self._turn_text.get(item_id, ""))
        self._turn_text[item_id] = text
        self._recorder.hearing(item_id, text, final)
        if final:
            self._open_turns.discard(item_id)
        else:
            self._open_turns.add(item_id)

    def _forget_by_title(self, call: ToolCall) -> None:
        """forget_context: every brief whose title contains the words asked for."""
        wanted = str(call.arguments.get("title", "")).strip().casefold()
        matches = [item_id for item_id, (title, _chars) in self._briefs.items() if wanted and wanted in title.casefold()]
        titles = [self._briefs[item_id][0] for item_id in matches]
        for item_id in matches:
            self.forget(item_id)
            self._forgotten(item_id)
        if titles:
            self._note(f"real-time model forgot: {', '.join(titles)}")
            result = {"status": "forgotten", "titles": titles}
        else:
            result = {"status": "not_found", "available": [title for title, _chars in self._briefs.values()]}
        output = json.dumps(result, ensure_ascii=False)
        if self._provider is not None:
            self._provider.tool_result(call.call_id, output)
        self._pending.append(_Answer(None))  # it says what it forgot (or could not find)

    def _close_open_turns(self) -> None:
        for key in sorted(self._open_turns):
            self._recorder.hearing(key, self._turn_text[key], True)
        self._open_turns.clear()

    def _note_interruption(self) -> None:
        reply = self._reply
        if reply is None or reply.heard_fraction is not None or reply.received == 0:
            return
        if not (self._reply_active or self._speaker.busy):
            return  # it had finished playing
        fraction = min(1.0, (self._speaker.played_bytes - reply.played_mark) / reply.received)
        if fraction >= HEARD_IN_FULL:
            return
        reply.heard_fraction = fraction
        if reply.record_id:
            self._recorder.cut(reply.record_id, heard_part(reply.text, fraction))
            reply.settled = True

    def _settle_a_played_reply(self) -> None:
        """A reply whose audio has all played is recorded as heard in full."""
        reply = self._reply
        if reply is None or not reply.record_id or reply.settled:
            return
        if self._reply_active or self._speaker.busy:
            return
        self._recorder.finished(reply.record_id)
        reply.settled = True

    def _record_reply(self, text: str) -> None:
        reply = self._reply
        if not text:
            return
        if reply is None:
            self._recorder.said(text)
            return
        reply.text = text
        heard = text if reply.heard_fraction is None else heard_part(text, reply.heard_fraction)
        reply.record_id = self._recorder.said(heard)
        if reply.heard_fraction is not None:
            self._recorder.cut(reply.record_id, heard)
            reply.settled = True

    def _answer_tool(self, call: ToolCall) -> None:
        if call.name == prompts.FORGET_CONTEXT_TOOL_NAME:
            self._forget_by_title(call)
            return
        asking = call.name == prompts.ASK_TOOL_NAME
        question = str(call.arguments.get("question" if asking else "topic", "")).strip()
        now = self._clock()
        while self._asks and now - self._asks[0] >= ASK_WINDOW_SECONDS:
            self._asks.popleft()
        if call.name not in (prompts.ASK_TOOL_NAME, prompts.REQUEST_CONTEXT_TOOL_NAME) or not question:
            result = {"status": "error", "reason": "unknown tool or empty question"}
        elif len(self._asks) >= ASK_LIMIT_PER_MINUTE:  # questions and context requests share the budget
            result = {"status": "refused", "note": prompts.ASK_REFUSED_NOTE}
        else:
            self._asks.append(now)
            sent = self._reasoning.ask(question) if asking else self._reasoning.request_context(question)
            note = prompts.ASK_SENT_NOTE if asking else prompts.CONTEXT_SENT_NOTE
            if sent and not asking:
                self._awaited_context.append(question)
            result = {"status": "sent", "note": note} if sent else {"status": "failed"}
        output = json.dumps(result, ensure_ascii=False)
        self.context_chars += len(question) + len(output)
        if self._provider is not None:
            self._provider.tool_result(call.call_id, output)
        if result["status"] != "sent":
            # No reply follows a tool result by itself (probed): without one,
            # the model has said "I'm asking" and nothing would ever come.
            self._pending.append(_Answer(None))
