"""Render TTS and play it aloud — the daemon's side of speak/announce.

Speech is a two-stage pipeline. The synth stage renders utterances to
audio AHEAD of playback, so clip N+1 is ready the instant clip N leaves
the speaker; the playback stage plays strictly in submit order — one voice
at a time, still gated on the user's turn. Each listener owns its queues.
submit() enqueues into both stages under the same lock, so
playback order is submit order no matter how synthesis timing lands.

Rendered audio also lands in a bounded cache (see audio_cache): replaying
a card reuses the bytes instead of paying Grok for the same clip again.
A card that parks unheard (muted, Focus elsewhere, real-time) is rendered
into that cache in the background (see presynth), so catching up on it
starts at once; it still never plays until asked.
"""

import asyncio
import concurrent.futures
import os
import re
import time
from concurrent.futures import Future
from dataclasses import dataclass

from noisy_studio import playback, providers, tts
from noisy_studio.listener import audio_cache, presynth
from noisy_studio.listener.log import log as _log
from noisy_studio.listener.state import HANDED_TO_REALTIME, ListenerState

# A reasoning-model answer handed to its real-time session, until the real-time
# model begins voicing it ("queued — waiting" = the dashboard's holding).
LIVE_SESSION_WAITING_STATUS = "queued — waiting for real-time"
# Heard - in the real-time model's words - so "played", not "skipped" (the
# dashboard would read that as dismissed).
LIVE_SESSION_VOICED_STATUS = "played — voiced by real-time"

DEFAULT_VOICE_ENV_VAR = "NOISY_STUDIO_DEFAULT_VOICE"
DEFAULT_LANGUAGE_ENV_VAR = "NOISY_STUDIO_DEFAULT_LANGUAGE"
TTS_MODE_ENV_VAR = "NOISY_STUDIO_TTS_MODE"
FALLBACK_VOICE = "eve"
# Physical echo guard, not turn-taking: the room's sound tail after the
# player exits would land in the just-unmuted mic and get transcribed.
ECHO_TAIL_SECONDS = 0.25
# Conversational courtesy (Krzysztof's spec: "~2s max"): when his utterance
# has JUST ended, give him a beat to tack on a follow-up thought before we
# take the speaker. Counts from the actual end of recording, so speech long
# after silence starts instantly.
POST_TURN_GRACE_SECONDS = 1.5
# How often a blocking speak re-checks whether the user has taken the floor.
FLOOR_CHECK_SECONDS = 0.25


EMPHASIS_PATTERN = re.compile(r"\*\*(.+?)\*\*")

@dataclass(frozen=True)
class _PreparedSpeech:
    """What the synth stage hands the playback stage for one utterance."""

    voice: str
    language: str
    speed: float
    audio: tts.SynthesizedAudio | None = None  # rendered ahead (or cached)
    cached: bool = False  # bytes came from the cache — nothing was paid
    stream: bool = False  # render coupled to playback (live TTS at queue head)
    provider: providers.TTSProvider | None = None  # backend picked at synth time
    # audio=None with stream=False means the synth stage skipped rendering
    # (voice was muted then); the playback stage decides at its turn.


class SpeechClosed(RuntimeError):
    """The listener is shutting down and no longer accepts playback."""


def submit(
    state: ListenerState,
    text: str,
    agent: str | None = None,
    card: bool = True,
    source_id: int = 0,
    role: str = "claude",
    speaker: str | None = None,
    voice_override: str | None = None,
    automatic_resume: bool = False,
) -> Future | None:
    """Queue an utterance for playback; resolves to the voice actually used.

    Requests carry only text — voice, speed and language are the daemon's
    business (see resolve_options), so a stale caller can't override what
    the user configured on the dashboard.

    The dashboard card is created HERE, at enqueue: the timeline shows when
    Claude decided to speak (creation order) — a reply composed before the
    user's last words shouldn't display as if it answered them. Delivery
    order lives in the card's status (queued → waiting → playing → played).
    card=False plays without a card — replaying an old bubble shouldn't
    duplicate it in the log (utterance_id 0 makes every update a no-op).
    Returns None when this source is already queued/playing (deduped).
    Automatic turn resumes coalesce until that work finishes and may never
    reopen a settled card; only an explicit replay can do that.

    role="daemon" is for Noisy Studio speaking for ITSELF (setup
    confirmations) — same pipeline, but the card is never attributed to
    Claude. Internal call sites only; /speak never exposes it.
    """
    with state.speech.admission:
        if state.speech.closed:
            raise SpeechClosed("speech runtime closed")
        return _enqueue(state, text, agent, card, source_id, role, speaker, voice_override, automatic_resume)


def ptt_barge_in(state: ListenerState, *, dictating: bool = False) -> bool:
    """A push-to-talk press takes the floor from the speaker (#61, #64).

    Holding the key is a deliberate act, so it preempts the echo mute: park
    the cut clip as UNHEARD so it can be replayed, stop native playback,
    lift the mute. The clip's owner is recorded before any player stops, so
    another conversation's answer resumes after the user's turn; a bare stop
    would let the playback stage settle the card first (#208). The capture
    thread calls this for a held hotkey, POST /ptt for the dashboard and the
    phone. Auto (VAD) detection never does - a cough must not cut the agent
    off. Returns True when a clip was actually interrupted.
    """
    cut = state.interrupt_for_user(dictating=dictating, prepare_stop=playback.prepare_stop_all_players)
    if cut.utterance_id and cut.resume_agent and cut.text:
        try:
            submit(
                state, cut.text, agent=cut.resume_agent, card=False,
                source_id=cut.utterance_id, automatic_resume=True,
            )
        except Exception:
            pass  # The card stays unheard and is replayable.
    return bool(cut.utterance_id)


def _enqueue(state, text, agent, card, source_id, role, speaker, voice_override, automatic_resume):
    runtime = state.speech
    if source_id:
        if source_id in runtime.pending_cards:
            if automatic_resume:
                runtime.deferred_resumes[source_id] = (text, agent)
            return None
        runtime.pending_cards.add(source_id)
        if automatic_resume:
            if not state.begin_automatic_resume(source_id):
                _discard_pending_card(state, source_id)
                return None
        else:
            state.begin_replay(source_id)
    # Plain text on the card — no decorative quotes, no voice tag.
    # A replay (card=False) adopts the ORIGINAL card via source_id: its
    # status walks the normal chain (synthesizing → playing → played), so
    # an UNHEARD card becomes played once caught up on.
    # Every card records the voice it will be spoken with — the dashboard
    # renders that voice's portrait next to the bubble. The final say still
    # belongs to _prepare_audio (same resolution, later in time).
    card_voice = voice_override or (
        resolve_options(state, agent)[0] if role in ("claude", "daemon") else None
    )
    utterance_id = (
        state.create_utterance(
            role, "queued", status_code="queued", text=text, agent=agent,
            speaker=speaker, voice=card_voice,
        )
        if card
        else source_id
    )
    # Which card the playback "belongs to" on the dashboard: a replay
    # (card=False) points back at the original bubble via source_id, so the
    # UI can offer STOP on it while it plays.
    canonical_id = source_id or utterance_id
    if canonical_id:
        runtime.pending_cards.add(canonical_id)
    seq = next(runtime.sequence)
    # Replays and interrupted-turn resumes take the fast lane in BOTH stages
    # (synthesis too — their cache lookup must not sit behind pending renders).
    jump_queue = bool(source_id)
    synth_future = runtime.synth.submit(
        seq, _prepare_audio, state, text, agent, utterance_id, canonical_id, seq,
        voice_override,
        jump_queue=jump_queue,
    )
    future = runtime.playback.submit(
        seq, _play_prepared, state, text, agent, utterance_id, canonical_id, synth_future,
        jump_queue=jump_queue,
    )
    if canonical_id:
        future.add_done_callback(lambda _f: _discard_pending_card(state, canonical_id))
    return future


def wait_until_spoken(state: ListenerState, future: Future) -> str | None:
    """Block a speak caller until its utterance has played, but never through
    the user's own turn.

    The voice is returned once played. While the user holds the floor
    (recording, or a held push-to-talk key) None comes back instead: the
    utterance stays queued and plays once, after they finish. A dictation
    can run for minutes; the agent must not sit blocked on it.
    """
    while True:
        try:
            return future.result(timeout=FLOOR_CHECK_SECONDS)
        except concurrent.futures.CancelledError as error:
            raise SpeechClosed("speech runtime closed") from error
        except concurrent.futures.TimeoutError:
            turn = state.user_turn_status()
            if turn["recording"] or turn["ptt_held"]:
                return None


def replay_in_flight(state: ListenerState, source_id: int) -> bool:
    """Whether this bubble already has original or replay work in flight — callers
    use it to skip BEFORE side effects like interrupt (repeated clicks must
    not stack replays, nor cut down the one already in flight)."""
    with state.speech.admission:
        return source_id in state.speech.pending_cards


def _discard_pending_card(state: ListenerState, source_id: int) -> None:
    with state.speech.admission:
        state.speech.pending_cards.discard(source_id)
        resume = state.speech.deferred_resumes.pop(source_id, None)
        if resume is not None:
            text, agent = resume
            submit(state, text, agent=agent, card=False, source_id=source_id, automatic_resume=True)


def _emphasis_to_speech_tags(text: str) -> str:
    """Markdown **bold** becomes vocal emphasis for the TTS engine."""
    return EMPHASIS_PATTERN.sub(r"<loud>\1</loud>", text)


def resolve_options(
    state: ListenerState, agent: str | None = None
) -> tuple[str, str, float]:
    """Voice/language/speed for an utterance — decided by the daemon alone.

    The dashboard's per-agent character supplies voice and speed, the
    daemon's language setting supplies language, env vars are the fallback.
    Speak requests carry none of this by design; an agent that wants a
    different voice must change its character (the `change_voice` tool /
    POST /voice), which the user then sees on the dashboard.
    """
    character = state.character(agent)
    voice = character.get("voice") or os.environ.get(DEFAULT_VOICE_ENV_VAR, FALLBACK_VOICE)
    language = state.language or os.environ.get(DEFAULT_LANGUAGE_ENV_VAR) or "auto"
    speed = float(character.get("speed") or 1.0)
    return voice, language, speed


# Failures deterministic for this text/config — the same retry WILL fail.
FATAL_SPEECH_MARKERS = (
    "characters; the API accepts",  # text over the TTS limit
    "No xAI API key",  # nothing to speak with until the key is set
)

# xAI's voice endpoints fail transiently — dropped responses mid-body,
# momentary 5xx, stray 400 key rejections (issues #2/#3). Retry in code
# before ever showing the user an ERROR: the first retry is immediate
# (catches dropped connections), the second takes one breath (momentary
# upstream blips). Deterministic failures never retry.
SYNTH_RETRY_DELAYS_SECONDS = (0.0, 1.0)


def _is_fatal_speech_error(error: Exception) -> bool:
    return any(marker in str(error) for marker in FATAL_SPEECH_MARKERS)


async def _synthesize_with_retry(
    state: ListenerState,
    provider: providers.TTSProvider,
    speech_text: str,
    voice: str,
    language: str,
    speed: float,
) -> tts.SynthesizedAudio:
    for attempt, delay in enumerate(SYNTH_RETRY_DELAYS_SECONDS):
        try:
            return await provider.synthesize(speech_text, voice, language, speed)
        except Exception as error:
            if _is_fatal_speech_error(error):
                raise
            _log(f"[speak] transient synth error (attempt {attempt + 1}): {error}")
            state.add_event("speak_retry", str(error)[:160])
            if delay:
                await asyncio.sleep(delay)
    return await provider.synthesize(speech_text, voice, language, speed)


def _error_card_fields(error: Exception) -> dict:
    """Status + detail for a failed card: say WHY, and whether ↻ is worth it.

    Most speech failures are transient — a dropped websocket, a 5xx, xAI's
    intermittent key rejections — so the default wording invites a retry.
    Only failures that cannot succeed on a second attempt say so.
    """
    fields = {"detail": str(error)[:160]}
    if isinstance(error, playback.PlaybackError):
        return fields | {"status_code": "unheard", "status": "unheard — playback interrupted" if isinstance(error, playback.PlaybackInterrupted) else "unheard — audio player failed"}
    if any(marker in str(error) for marker in FATAL_SPEECH_MARKERS):
        return fields | {"status_code": "error", "status": "error — retry won't help"}
    return fields | {"status_code": "error", "status": "error — likely transient, tap ↻ to retry"}


def _hold_for_user_turn(state: ListenerState, utterance_id: int) -> int | None:
    """Wait for capture/PTT and log bounded, content-free turn diagnostics."""
    status = state.user_turn_status(POST_TURN_GRACE_SECONDS)
    detail = f"utterance={utterance_id} " + " ".join(
        f"{key}={value}" for key, value in status.items() if key != "wait_s"
    )
    state.add_event("speak_turn", detail)
    if status["decision"] == "hold":
        state.update_utterance(utterance_id, status="queued — waiting for you to finish", status_code="holding")
    held_since = time.monotonic()
    generation = state.wait_for_user_silence(
        grace_s=POST_TURN_GRACE_SECONDS, on_ready=playback.interruption_generation,
        playback_id=utterance_id,
    )
    if generation is not None and status["decision"] == "hold":
        state.add_event("speak_turn", f"utterance={utterance_id} decision=play held_ms={round((time.monotonic() - held_since) * 1000)}")
    return generation


def _streaming_available(state: ListenerState, provider: providers.TTSProvider) -> bool:
    # Native playback supports streaming when the provider does.
    return provider.supports_streaming


def _tts_streaming(state: ListenerState, provider: providers.TTSProvider) -> bool:
    """Whether to stream TTS: env override wins, else the daemon's tts_mode."""
    if not _streaming_available(state, provider):
        return False
    if os.environ.get(TTS_MODE_ENV_VAR, "").lower() == "live":
        return True
    return state.tts_mode == "live"


def output_status(state: ListenerState) -> dict:
    """Describe the same playback decision the speech worker makes."""
    try:
        provider = providers.active_tts()
    except providers.TTSError:
        return {"speech_live_available": False, "speech_output_mode": "unavailable"}
    return {
        "speech_live_available": _streaming_available(state, provider),
        "speech_output_mode": "live" if _tts_streaming(state, provider) else "batch",
    }


def _cache_key(
    source_id: int, text: str, voice: str, language: str, speed: float, provider=None
) -> str | None:
    return audio_cache.key(source_id, text, voice, language, speed,
                           getattr(provider, "cache_identity", getattr(provider, "name", "grok")))


def _prepare_audio(
    state: ListenerState,
    text: str,
    agent: str | None,
    utterance_id: int,
    source_id: int,
    seq: int,
    voice_override: str | None = None,
) -> _PreparedSpeech:
    """Synth stage: produce audio bytes ahead of playback (synth worker).

    Touches neither the speaker nor the mic, so it is free to run while an
    earlier clip is still playing or while the user is talking. Everything
    playback-owned — turn-taking, echo muting, the STOP claim — happens in
    _play_prepared.
    """
    voice, language, speed = resolve_options(state, agent)
    provider = providers.active_tts()
    if voice_override:
        voice = voice_override  # a subagent's own persona (#22)
    if state.utterance_is_settled(utterance_id) or state.voice_muted or state.agent_muted(agent):
        # Not here: the playback stage waits on this future in order, so a
        # render for a card that will not play would hold up audible speech
        # behind it. _play_prepared parks the card and hands it to the
        # background renderer (or renders at its turn, should the user
        # unmute in the meantime).
        return _PreparedSpeech(voice, language, speed, provider=provider)
    clip_key = _cache_key(source_id, text, voice, language, speed, provider)
    cached = state.speech.cache.get_audio(clip_key)
    if cached is not None:
        audio = cached
        _mark_ready(state, utterance_id)
        return _PreparedSpeech(
            voice, language, speed, audio=audio, cached=True, provider=provider
        )
    if (_tts_streaming(state, provider) and state.speech.playback.is_next(seq)
            and not state.speech.renders.in_flight(clip_key)):
        # Nothing plays before this one — stream it, audio starts fastest.
        # Clips queued BEHIND a playing one batch-render right here instead:
        # ready-to-play the instant the speaker frees, no dead air between.
        # A clip already rendering in the background is waited for instead
        # (_synthesize_now): streaming it would pay for it twice.
        return _PreparedSpeech(voice, language, speed, stream=True, provider=provider)
    audio = _synthesize_now(
        state, provider, text, voice, language, speed, utterance_id, source_id
    )
    _mark_ready(state, utterance_id)
    return _PreparedSpeech(voice, language, speed, audio=audio, provider=provider)


def _mark_ready(state: ListenerState, utterance_id: int) -> None:
    """The card's audio is in hand — say so instead of leaving a stale
    "synthesizing" on a clip that is merely waiting for the speaker.
    Safe from the synth stage: the playback stage touches this card's
    status only after the synth future resolves, never concurrently."""
    state.update_utterance(utterance_id, status="ready — waiting for the speaker", status_code="ready")


def _charge_synthesis(
    state: ListenerState,
    provider: providers.TTSProvider,
    text: str,
    utterance_id: int,
) -> None:
    cost = provider.cost_usd(len(text))
    state.add_cost("claude", cost)
    state.add_usage("tts_chars", len(text))
    state.update_utterance(utterance_id, cost_usd=cost)


def _synthesize_now(
    state: ListenerState,
    provider: providers.TTSProvider,
    text: str,
    voice: str,
    language: str,
    speed: float,
    utterance_id: int,
    source_id: int,
) -> tts.SynthesizedAudio:
    """One paid batch render, cached so this exact clip is never paid twice:
    a clip cached meanwhile, or being rendered in the background right now,
    is taken from there instead (presynth.Renders)."""
    state.update_utterance(utterance_id, status=f"synthesizing ({provider.label})…", status_code="synthesizing")

    def render() -> tts.SynthesizedAudio:
        _charge_synthesis(state, provider, text, utterance_id)
        synth_started = time.monotonic()
        audio = asyncio.run(
            _synthesize_with_retry(
                state, provider, text, voice, language, speed
            )
        )
        state.set_latency("tts", (time.monotonic() - synth_started) * 1000)
        return audio

    return state.speech.renders.run(
        _cache_key(source_id, text, voice, language, speed, provider), state.speech.cache, render,
        lambda: _not_heard_yet(state),
    )


def _not_heard_yet(state: ListenerState) -> dict[int, str]:
    """The messages whose clips the cache gives up last."""
    return presynth.not_heard_yet(state.snapshot_utterances(), state.speech.ahead.clock())


def _conversation_rows(rows: list[dict], agent: str | None) -> list[dict]:
    return [row for row in rows if (row.get("agent") or None) == agent and not row.get("dictation")]


def render_ahead(state: ListenerState, card_id: int) -> None:
    """Render a parked card's audio in the background, so its replay plays
    from the cache. Plays nothing and leaves the card's status alone; skipped
    for cards the background renderer must not pay for (see presynth)."""
    if card_id > 0 and not state.speech.closed:
        state.speech.ahead.schedule(card_id, lambda: _render_ahead(state, card_id))


def _render_ahead(state: ListenerState, card_id: int) -> None:
    """The background job: decided when it runs, not when it was queued -
    the card may have been dismissed or replayed meanwhile."""
    rows = state.snapshot_utterances()
    card = next((row for row in rows if row.get("id") == card_id), None)
    if card is None or card.get("role") not in presynth.SPOKEN_ROLES:
        return
    if card.get("status_code") not in presynth.WAITING_CODES or not card.get("text"):
        return  # dismissed, played or replayed meanwhile: nothing to prepare
    agent = card.get("agent") or None
    conversation = _conversation_rows(rows, agent)
    since = presynth.unheard_since(conversation)
    if since is not None:
        state.update_utterance(card_id, unheard_since=since)
    hold = state.speech.ahead.hold_reason(conversation, card_id, agent or "", since)
    if hold is not None:
        reason, first = hold
        if first:
            state.add_event("speak_ahead", f"not rendering ahead for '{agent or ''}': {reason}")
        return
    # The text and the options the dashboard's replay sends and resolves
    # (agent only, no speaker), so its cache lookup hits this exact clip.
    text = presynth.replay_text(card["text"])
    voice, language, speed = resolve_options(state, agent)
    try:
        provider = providers.active_tts()
        state.speech.renders.run(
            _cache_key(card_id, text, voice, language, speed, provider), state.speech.cache,
            lambda: _render_quietly(state, provider, text, voice, language, speed, card_id, agent),
            lambda: _not_heard_yet(state),
        )
    except presynth.NoLongerWaiting:
        pass
    except Exception as error:
        state.add_event("speak_ahead", f"rendering ahead failed: {str(error)[:160]}")


def _render_quietly(
    state: ListenerState,
    provider: providers.TTSProvider,
    text: str,
    voice: str,
    language: str,
    speed: float,
    card_id: int,
    agent: str | None,
) -> tts.SynthesizedAudio:
    """One batch render and nothing else: no retries (the replay can still
    render on demand), no status change, never the streaming call, which
    plays as it goes. Charged only once it succeeded, and only then does the
    conversation's oldest waiting clip give way to it."""
    if not state.utterance_is_unheard(card_id):
        # Checked again now that this render is claimed: a replay that began
        # before the claim streams or renders the card itself, and one that
        # begins after it waits for this render (Renders.in_flight).
        raise presynth.NoLongerWaiting(card_id)
    audio = asyncio.run(provider.synthesize(text, voice, language, speed))
    cost = provider.cost_usd(len(text))
    state.add_cost("claude", cost)
    state.add_usage("tts_chars", len(text))
    state.update_utterance(card_id, cost_usd=cost)
    state.add_event("speak_ahead", f"rendered ahead ({len(text)} chars) „{text[:60]}”")
    # Before this clip is stored, so a full cache never has to pick another
    # conversation's clip to make the room.
    cache = state.speech.cache
    cache.discard(presynth.giving_way(_conversation_rows(state.snapshot_utterances(), agent), card_id, cache.card_ids()))
    return audio


def _is_reasoning_answer(state: ListenerState, utterance_id: int) -> bool:
    """Only the conversation's own agent speaking for itself goes to its live
    session - not Noisy Studio's own announcements, not a subagent's voice."""
    card = next((u for u in state.utterances() if u.get("id") == utterance_id), None)
    return bool(card) and card.get("role") == "claude" and not card.get("speaker")


def _play_prepared(
    state: ListenerState,
    text: str,
    agent: str | None,
    utterance_id: int,
    source_id: int,
    synth_future: Future,
) -> str:
    """Playback stage: wait our turn on the speaker, then play.

    Runs on the single playback worker — one voice at a time; fresh speech
    plays in submit order, replays take the fast lane (see _SerialWorker).
    """
    try:
        prepared = synth_future.result()
    except concurrent.futures.CancelledError:
        raise
    except Exception as error:
        _log(f"[speak] error: {error}")
        state.add_event("speak_error", str(error)[:200])
        state.update_utterance(utterance_id, **_error_card_fields(error))
        raise
    if state.speech.closed:
        raise concurrent.futures.CancelledError()
    if state.utterance_is_settled(utterance_id):
        return prepared.voice
    agent_reason = state.agent_mute_reason(agent)
    if (agent_reason == HANDED_TO_REALTIME and _is_reasoning_answer(state, utterance_id)
            and state.relay_to_live_session(agent or state.active_agent or "", text, utterance_id)):
        # The real-time session's real-time model passes this on itself. The card
        # waits (holding) until its reply begins - then it settles as handed
        # over - or comes back as unheard if the session ends first.
        _log(f"[speak] relayed to the real-time session: „{text[:60]}”")
        state.update_utterance(utterance_id, status=LIVE_SESSION_WAITING_STATUS, status_code="holding")
        return prepared.voice
    if state.voice_muted or agent_reason:
        # Speaker muted globally, this conversation muted, or Focus is on
        # another one: park as UNHEARD and return at once so agents'
        # blocking speak never hangs on it. Audio prefetched before the
        # mute landed is already cached — catching up later is free.
        reason = "voice muted" if state.voice_muted else agent_reason
        _log(f"[speak] unheard ({reason}): „{text[:60]}”")
        state.add_event("speak_unheard", f"„{text}”")
        state.update_utterance(utterance_id, status=f"unheard — {reason}", status_code="unheard")
        if prepared.audio is None:
            render_ahead(state, source_id)
        return prepared.voice
    try:
        audio = prepared.audio
        if audio is None and not prepared.stream:
            # The synth stage skipped this one (voice was muted then)
            # but it is audible now — render at our turn, exactly like
            # the pre-pipeline flow did.
            audio = _synthesize_now(
                state, prepared.provider or providers.active_tts(), text,
                prepared.voice, prepared.language, prepared.speed,
                utterance_id, source_id,
            )
    except Exception as error:
        state.add_event("speak_error", str(error)[:200])
        state.update_utterance(utterance_id, **_error_card_fields(error))
        raise
    # The turn handoff claims echo pause before metadata/logging runs.
    # Cleanup must cover that entire lifetime, including a failed log write.
    try:
        generation = _hold_for_user_turn(state, source_id)
        if generation is None:
            raise concurrent.futures.CancelledError()
        if state.utterance_is_settled(utterance_id):
            return prepared.voice

        # This is the real "the agent spoke aloud" moment — reset its
        # narration-nudge silence clock here, in-process (#16). The clock used to
        # be reset only in the HTTP /event handler, which this playback path never
        # crosses, so speaking never actually reset it. An unheard (muted)
        # utterance returned above without reaching here — nothing was said, so
        # the clock correctly keeps running.
        state.note_agent_spoke(agent)
        # The event log keeps the voice (diagnostics); the card does NOT — a
        # replay speaks with the CURRENT voice, so a voice tag on the bubble
        # would go stale the moment the user picks another one.
        state.add_event("speak", f"[{prepared.voice}] „{text}”")
        _log(f"[speak] playing [{prepared.voice}] ({len(text)} chars) „{text[:60]}”")
        playing_since = time.monotonic()
        if not state.begin_playback(source_id, agent):
            if state.speech.closed:
                raise concurrent.futures.CancelledError()
            # A cut during the handoff already settled the card.
            state.consume_interrupted(source_id)
            return prepared.voice
        playback_completed = False
        echo_guard_finished = False

        def playback_complete():
            nonlocal playback_completed, echo_guard_finished
            if echo_guard_finished:
                return
            if playback.was_interrupted(generation):
                if not state.utterance_is_unheard(source_id):
                    state.interrupt_playing_as_unheard(
                        "interrupted before playback completed", expected_id=source_id,
                    )
                return
            playback_completed = state.complete_playback(
                source_id, round(time.monotonic() - playing_since, 1)
            )
            # The card is settled before the independent microphone echo guard.
            time.sleep(ECHO_TAIL_SECONDS)
            state.release_playback(source_id, agent)
            echo_guard_finished = True

        # Native speakers require echo muting during playback.
        with playback.playback_scope(generation, on_event=state.add_event):
            try:
                if prepared.stream:
                    asyncio.run(_stream_and_play(
                        state, text, prepared, utterance_id, source_id, playback_complete
                    ))
                else:
                    asyncio.run(_play_audio(state, audio, prepared.cached, utterance_id))
                playback_complete()
            except Exception as error:
                # A cut clip (push-to-talk, stop, mute, restart) is something
                # the user did, not a failure: the playback_exit event already
                # says it was interrupted. Only a real failure is a warning.
                interrupted = isinstance(error, playback.PlaybackInterrupted)
                _log(f"[speak] {'cut short' if interrupted else 'error'}: {error}")
                if not interrupted:
                    state.add_event("speak_error", str(error)[:200])
                if not playback_completed:
                    final_status = state.consume_interrupted(utterance_id)
                    state.update_utterance(utterance_id, **(
                        {"status": final_status} if final_status else _error_card_fields(error)
                    ))
                    if interrupted:
                        return prepared.voice
                    raise
                # A transport-close failure cannot make successfully played audio unheard.
        played_seconds = time.monotonic() - playing_since
        _log(f"[speak] done in {played_seconds:.1f}s")
        state.add_event("speak_done", f"głos '{prepared.voice}'")
        # A mute, the stop button or a push-to-talk barge-in kills the player and
        # parks the card as unheard - the cut-short clip must not be relabeled
        # "played" here. The streaming path keeps writing progress after the
        # cut, so the mark alone was not enough: the interrupt is recorded and
        # re-applied once this thread is done (#61, #64).
        final_status = state.consume_interrupted(utterance_id)
        if final_status:
            state.update_utterance(utterance_id, status=final_status)
        elif not playback_completed and not state.utterance_is_unheard(utterance_id):
            state.update_utterance(
                utterance_id, status="played", status_code="played", duration_s=round(played_seconds, 1)
            )
        return prepared.voice
    finally:
        state.release_playback(source_id, agent)
        if state.utterance_is_unheard(source_id):
            # Cut short (mute, Focus, a newer message, push-to-talk): a stream
            # cut mid-clip cached nothing, so prepare the catch-up now. A clip
            # that was rendered whole is cached already and costs nothing here.
            render_ahead(state, source_id)


async def _stream_and_play(
    state: ListenerState,
    text: str,
    prepared: _PreparedSpeech,
    utterance_id: int,
    source_id: int,
    on_playback_complete=None,
) -> None:
    """Live TTS: play audio as Grok generates it — and keep the bytes.

    A finished stream is a complete clip, so replays stay free in live
    mode too; a stream that errors out caches nothing (partial audio must
    never be replayed as the full message).
    """
    provider = prepared.provider or providers.active_tts()
    _charge_synthesis(state, provider, text, utterance_id)
    detail = f"streaming from {provider.label}"
    state.add_event("speak_audio", detail)
    state.update_utterance(
        utterance_id, status="playing through speakers…", status_code="playing", detail=detail
    )
    chunks = bytearray()
    for attempt, delay in enumerate((*SYNTH_RETRY_DELAYS_SECONDS, None)):
        try:
            await provider.speak_streaming(
                text,
                prepared.voice,
                prepared.language,
                prepared.speed,
                on_first_audio=lambda seconds: state.set_latency("tts", seconds * 1000),
                on_audio_chunk=chunks.extend,
                on_playback_complete=on_playback_complete,
            )
            break
        except Exception as error:
            # Retry only while NOTHING has reached the speaker yet — once
            # audio played, a restarted stream would repeat it aloud.
            if chunks or delay is None or _is_fatal_speech_error(error):
                raise
            _log(f"[speak] transient stream error (attempt {attempt + 1}): {error}")
            state.add_event("speak_retry", str(error)[:160])
            if delay:
                await asyncio.sleep(delay)
    state.speech.cache.put_audio(
        _cache_key(source_id, text, prepared.voice, prepared.language, prepared.speed, provider),
        tts.SynthesizedAudio(bytes(chunks), getattr(provider, "stream_content_type", "audio/mpeg"), 0.0),
        _not_heard_yet(state),
    )


async def _play_audio(
    state: ListenerState,
    audio: tts.SynthesizedAudio,
    cached: bool,
    utterance_id: int,
) -> None:
    origin = "cache — no re-synthesis" if cached else "fresh synthesis"
    detail = f"{len(audio.audio) / 1024:.0f} kB audio from {origin}"
    state.add_event("speak_audio", detail)
    state.update_utterance(
        utterance_id, status="playing through speakers…", status_code="playing", detail=detail
    )
    await playback.play(audio.audio, audio.content_type)
