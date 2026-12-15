"""Native microphone turn handling, from one PCM frame to recognition submission."""

import time
from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass

import numpy as np

from noisy_studio import providers
from noisy_studio.harness import message_parts
from noisy_studio.listener import stt
from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.turn_machine import FrameRoute, MicState, TurnAction, frame_route, turn_step, uses_ptt
from noisy_studio.listener.vad import UtteranceSegmenter, VadConfig

# Display gain for the dashboard mic level: int16 speech RMS is small
# (~0.02-0.08 full-scale), this maps it into a readable 0..1 range.
MIC_LEVEL_GAIN = 12.0
# While the push-to-talk lease is held, silence must never close the
# utterance — the button release is the only end-of-turn signal.
PTT_NEVER_CLOSE_MS = 10**9
# Check selected recognition readiness periodically instead of on every frame.
# A completed download or newly configured key becomes usable within this time.
RECOGNITION_READY_CHECK_SECONDS = 2.0
# A live STT send that blocks this long is logged: the network is stalling.
SLOW_SEND_LOG_SECONDS = 1.0


def _log(message: str) -> None:
    print(message, flush=True)


class NativeCapture:
    """Handle microphone frames and the open turn on the daemon's capture thread."""

    def __init__(
        self,
        state: ListenerState,
        config: VadConfig,
        stt_executor: Executor,
        *,
        barge_in: Callable[[bool], bool],
        archive: Callable[[int, bytes], None],
    ) -> None:
        self._barge_in = barge_in
        self._archive = archive
        self._state = state
        self._config = config
        self._stt_executor = stt_executor
        self._segmenter = UtteranceSegmenter(config)
        self._current_utterance_id = 0
        self._current_dictation = 0  # dictation session of the open utterance
        # A long message split into parts (#38): its first part's card, and
        # the open card's part number. Both 0 until the message splits.
        self._message_id = 0
        self._part = 0
        self._recognition_request: RecognitionRequest | None = None
        self._stream: providers.STTStreamSession | None = None
        self._recognition_ready = False
        self._recognition_check_at = 0.0

    @property
    def is_recording(self) -> bool:
        return self._segmenter.is_recording

    def reset_input(self) -> None:
        """Finish the current turn before the daemon reopens the microphone."""
        # New stream = new acoustics: the adaptive noise floor
        # calibrated on the old device is void — a dead device's
        # digital silence anchors it near zero, after which every
        # ambient sound reads as speech and the utterance never
        # closes. Fresh segmenter - but the words already said are
        # kept: the open utterance closes with the audio it holds
        # (dropping it lost whole messages, 24 since October).
        if self._segmenter.is_recording:
            self._finalize_open_segment("closed — input reopened")
        if self._stream is not None:
            self._stream.abort()
            self._stream = None
        self._segmenter = UtteranceSegmenter(self._config)
        self._state.set_recording(False)

    def feed(self, frame: np.ndarray, now: float) -> None:
        state, config, segmenter = self._state, self._config, self._segmenter
        if now >= self._recognition_check_at:
            self._recognition_ready = providers.direction_ready('stt')
            self._recognition_check_at = now + RECOGNITION_READY_CHECK_SECONDS
        # Dictate anywhere drives the same lease as toggle-to-talk,
        # whatever the detection mode: the key, not the VAD, says
        # when a dictation starts and ends.
        dictation = state.dictation_session
        ptt = uses_ptt(state.detection_mode, dictation)
        if state.mic_state(ptt=ptt) is MicState.HANDOVER:
            if self._barge_in(bool(dictation)):
                _log("[recording] push-to-talk interrupted the agent")
                state.add_event("barge_in", "push-to-talk interrupted the agent's speech")
        # Sample again after stopping playback. Keep this very frame unless
        # the user muted or playback claimed the mic in the meantime (#61, #64).
        mic = state.mic_state()
        if mic is MicState.LISTENING:
            rms = float(np.sqrt(np.mean((frame / 32768.0) ** 2)))
            state.set_mic_level(min(1.0, rms * MIC_LEVEL_GAIN))
        else:
            state.set_mic_level(0.0)

        route = frame_route(
            mic, recording=segmenter.is_recording,
            realtime=mic is MicState.LISTENING and bool(state.realtime_agent),
            ready=self._recognition_ready,
        )
        match route:
            case FrameRoute.HOLD:
                return
            case FrameRoute.IDLE:
                state.set_recording(False)
            case FrameRoute.FINISH_MUTED:
                self._finalize_open_segment("closed by mic mute")
            case FrameRoute.REALTIME:
                if segmenter.is_recording:
                    self._finalize_open_segment("closed — a real-time session took the mic")
                state.set_recording(False)
                state.live_sessions.feed(frame.tobytes(), config.sample_rate)
            case FrameRoute.LOCAL:
                self._feed_local(frame, dictation, ptt)

    def _feed_local(self, frame: np.ndarray, dictation: int, ptt: bool) -> None:
        state, segmenter = self._state, self._segmenter
        # Always consume an idle cancel here so it cannot scratch the next turn.
        abort = state.consume_recording_abort()
        action = turn_step(
            recording=segmenter.is_recording,
            abort=bool(abort),
            dictation_changed=self._current_dictation != dictation,
            ptt=ptt, held=ptt and state.ptt_held,
        )
        match action:
            case TurnAction.CANCEL:
                self._close_recording(cancelled=abort)
            case TurnAction.CUT_AT_DICTATION_BOUNDARY:
                self._finalize_open_segment("closed — dictation started or ended")
            case TurnAction.IGNORE:
                state.set_recording(False)
            case TurnAction.AUTO | TurnAction.HOLD_PTT | TurnAction.RELEASE_PTT:
                segmenter.end_silence_ms_override = (
                    PTT_NEVER_CLOSE_MS if action is TurnAction.HOLD_PTT else state.end_silence_ms
                )
                if action is TurnAction.RELEASE_PTT:
                    # A release requests closure. Feed this frame and let the silence gate decide.
                    segmenter.request_close()
                self._feed_segmenter(frame, dictation)

    def _feed_segmenter(self, frame: np.ndarray, dictation: int) -> None:
        state, config, segmenter = self._state, self._config, self._segmenter
        segmenter.max_utterance_ms_override = state.max_utterance_ms
        segmenter.smart_turn_mode = state.smart_turn_mode
        segmenter.mic_sensitivity_override = state.mic_sensitivity
        was_recording = segmenter.is_recording
        part_number = segmenter.part
        utterance = segmenter.feed(frame)
        part = segmenter.take_part()
        if part is not None:
            self._commit_part(part, part_number)
            return
        if was_recording and not segmenter.is_recording:
            if self._close_recording():
                return
        else:
            state.set_recording(segmenter.is_recording)
        if segmenter.is_recording and not was_recording:
            _log("[recording] user started speaking")
            state.add_event("recording")
            self._current_dictation = dictation
            self._current_utterance_id = state.create_utterance(
                "user", "recording…", status_code="recording", dictation=dictation
            )
            try:
                self._recognition_request = RecognitionRequest.capture(state)
            except providers.STTError as error:
                segmenter.discard()
                state.set_recording(False)
                state.update_utterance(self._current_utterance_id, status="recognition unavailable")
                state.add_event("stt_error", str(error)[:200])
                return
            if state.mode == "live":
                self._open_stream()
        elif segmenter.is_recording and self._stream is not None:
            send_started = time.monotonic()
            self._stream.send(frame.tobytes())
            blocked = time.monotonic() - send_started
            if blocked > SLOW_SEND_LOG_SECONDS:
                _log(f"[stt] live audio send blocked {blocked:.1f}s (network stall?)")
        elif was_recording and not segmenter.is_recording:
            silence_note = (
                f"{state.end_silence_ms / 1000:.1f}s of silence — closing utterance"
            )
            _log(f"[recording] done — {silence_note}")
            state.add_event("recording_done", silence_note)
            self._end_message()
            if utterance is None:
                if self._stream is not None:
                    # A short clip may still hold real words — let the
                    # stream finalize; only truly empty ones are dropped.
                    self._stt_executor.submit(
                        _finalize_stream,
                        self._stream,
                        config.min_utterance_ms / 1000,
                        state,
                        self._current_utterance_id,
                        self._recognition_request,
                    )
                    self._stream = None
                else:
                    state.update_utterance(
                        self._current_utterance_id, status="dropped — too short", status_code="dropped"
                    )
        if utterance is not None:
            self._submit(utterance)

    def _commit_part(self, audio: np.ndarray, number: int) -> None:
        """Hand out a long message's part and record on into the next one
        with no gap: the same message and addressee, a fresh recognizer."""
        state = self._state
        committed = self._current_utterance_id
        self._message_id = self._message_id or committed
        # Stamped before recognition starts: the queued text reads the card.
        state.update_utterance(committed, message_id=self._message_id, part=number, final=False)
        _log(f"[recording] part {number} committed — the message goes on")
        state.add_event("recording_part", f"part {number} committed — recording part {number + 1}")
        self._submit(audio)
        # The next part goes where the message started, whichever tab is open now.
        agent = next((u.get("agent") for u in state.utterances() if u["id"] == committed), None)
        self._part = number + 1
        self._current_utterance_id = state.create_utterance(
            "user", "recording…", status_code="recording", agent=agent,
            dictation=self._current_dictation, message_id=self._message_id, part=self._part,
        )
        if state.mode == "live":
            # This frame opened the new part: the new stream gets it, the old one never did.
            self._open_stream()

    def _open_stream(self) -> None:
        """A live recognizer for the open card. Its end-of-turn signal may
        close that card only, so it lapses once the capture lets go of the
        stream: a cancelled or finishing stream, or an earlier part's, must
        not cut the next turn or part short (#38, #208)."""
        opened: list[providers.STTStreamSession] = []

        def turn_ended() -> None:
            if opened and self._stream is opened[0]:
                self._segmenter.request_close()

        self._stream = _start_stream(
            self._segmenter, self._config, self._state, self._current_utterance_id,
            self._recognition_request, turn_ended,
        )
        if self._stream is not None:
            opened.append(self._stream)

    def _end_message(self) -> None:
        """The open card is its message's last: a later part says so."""
        if self._part:
            self._state.update_utterance(self._current_utterance_id, final=True)
        self._message_id = self._part = 0

    def _submit(self, audio: np.ndarray) -> None:
        """Archive a finished clip and hand it to recognition."""
        state, config = self._state, self._config
        utterance_id = self._current_utterance_id
        # Archive in BOTH modes: the segmenter hands back the full
        # utterance even when a live stream transcribed it, and live
        # mode is precisely where the mangled transcripts happen - the
        # evidence must cover it.
        self._archive(utterance_id, stt.encode_wav(audio, config.sample_rate))
        if self._stream is not None:
            self._stt_executor.submit(
                _finalize_stream, self._stream, len(audio) / config.sample_rate, state,
                utterance_id, self._recognition_request
            )
            self._stream = None
        else:
            self._stt_executor.submit(
                _transcribe_and_enqueue, audio, config.sample_rate, state,
                utterance_id, self._recognition_request,
            )

    def _close_recording(self, *, cancelled: str = "") -> bool:
        """Return True when the audio was cancelled and must not be submitted.
        ``cancelled`` is the reason of an abort this frame already consumed."""
        reason = self._state.close_recording(self._current_utterance_id, cancelled=cancelled)
        if not reason:
            return False
        self._segmenter.discard()
        if self._stream is not None:
            self._stream.abort()
            self._stream = None
        # Say who scratched it: the hotkey is not the only way (#208).
        _log(f"[recording] scratched — {reason}")
        self._state.add_event("recording_done", f"scratched — {reason}")
        self._end_message()
        # Only the part in progress goes; the parts before it stay delivered.
        # Queued behind their recognition, so the agent reads them first.
        self._stt_executor.submit(
            _part_without_words, self._state, self._current_utterance_id, "the user scratched this part"
        )
        return True

    def _finalize_open_segment(self, reason: str) -> None:
        """Close a turn with the audio it holds when no further frame will arrive."""
        if self._close_recording():
            return
        state, config = self._state, self._config
        _log(f"[recording] {reason}")
        state.add_event("recording_done", reason)
        utterance = self._segmenter.flush()
        self._end_message()
        if utterance is not None:
            self._submit(utterance)
        elif self._stream is not None:
            self._stt_executor.submit(
                _finalize_stream, self._stream, config.min_utterance_ms / 1000, state,
                self._current_utterance_id, self._recognition_request
            )
            self._stream = None
        else:
            state.update_utterance(
                self._current_utterance_id, status="dropped — too short", status_code="dropped"
            )


@dataclass(frozen=True)
class RecognitionRequest:
    provider: providers.STTProvider
    language: str
    keyterms: tuple[str, ...] = ()

    @classmethod
    def capture(cls, state: ListenerState) -> "RecognitionRequest":
        return cls(providers.active_stt(), state.language, tuple(state.keyterms))


def _transcribe_and_enqueue(
    samples: np.ndarray,
    sample_rate: int,
    state: ListenerState,
    utterance_id: int,
    request: RecognitionRequest,
) -> None:
    provider = request.provider
    seconds = len(samples) / sample_rate
    if _cancelled(state, utterance_id):
        _log(f"[cancelled] {seconds:.1f}s of audio dropped before recognition")
        return
    cost = provider.cost_usd(seconds)
    state.add_cost("user", cost)
    state.add_usage("stt_seconds", seconds)
    _log(f"[transcribing] {seconds:.1f}s of audio (batch)")
    state.add_event("transcribing", f"{seconds:.1f}s")
    state.update_utterance(
        utterance_id,
        status=f"transcribing ({provider.label})…", status_code="transcribing",
        detail=f"{seconds:.1f}s audio",
        cost_usd=cost,
        duration_s=round(seconds, 1),
    )
    stt_started = time.monotonic()
    wav_bytes = stt.encode_wav(samples, sample_rate)
    try:
        text = provider.transcribe(wav_bytes, request.language, request.keyterms)
        state.set_latency("stt", (time.monotonic() - stt_started) * 1000)
    except Exception as error:  # noqa: BLE001 - a raw transport error (an httpx timeout) must settle the card too
        if not _cancelled(state, utterance_id):
            _recognition_failed(state, utterance_id, error)
        return
    if _cancelled(state, utterance_id):
        _log(f"[cancelled] {seconds:.1f}s of audio recognized after the user cancelled it")
        return
    if not text:
        _log(f"[dropped] {seconds:.1f}s of audio transcribed to nothing")
        state.add_event("dropped", f"{seconds:.1f}s of audio, no speech")
        state.update_utterance(utterance_id, status="empty — no speech", status_code="empty")
        _part_without_words(state, utterance_id, "this part held no words")
        return
    # A cancel landing right now is decided under the card's lock.
    if state.add_transcript(text, utterance_id):
        _log(f"[queued] ({seconds:.1f}s) {text}")


def _cancelled(state: ListenerState, utterance_id: int) -> bool:
    """The user cancelled this card while it was recorded or recognized (#27).
    Its words then go nowhere, and the cancel itself already told the agent
    what a long message needs to know (unfinished_parts.after_recall)."""
    return any(u["id"] == utterance_id and u.get("status_code") == "cancelled" for u in state.utterances())


def _recognition_failed(state: ListenerState, utterance_id: int, error: Exception) -> None:
    """Recognition gave up on this clip, whatever the error. The job runs on
    the one STT worker, which would swallow it silently: the card would stay
    "transcribing" and an agent told "continues" would wait forever (#38)."""
    detail = str(error) if isinstance(error, providers.STTError) else f"{type(error).__name__}: {error}"
    _log(f"[stt-error] {detail}")
    state.add_event("stt_error", detail[:200])
    state.update_utterance(utterance_id, status="transcription error", status_code="error")
    _part_without_words(state, utterance_id, "this part could not be transcribed")


def _part_without_words(state: ListenerState, utterance_id: int, why: str) -> None:
    """A long message's part brought no words: the agent gets a note in its
    place (#38). After the last part, the message is over - its earlier
    parts said more was coming, and the agent would wait forever. After an
    earlier part, the final one does not arrive with no word of the loss."""
    card = next((u for u in state.utterances() if u["id"] == utterance_id), None)
    if card is None or card.get("dictation") or not card.get("part") or card.get("final") not in (True, False):
        return
    _log(f"[recording] part {card['part']} brought no words")
    note = message_parts.lost_part_note(card["part"], card["final"], why, card.get("recalled_before") or [])
    state.add_transcript(note, addressee=str(card.get("agent") or ""))


def _start_stream(
    segmenter, config: VadConfig, state: ListenerState, utterance_id: int,
    request: RecognitionRequest, request_close: Callable[[], None],
) -> providers.STTStreamSession | None:
    provider = request.provider
    if not provider.supports_streaming:
        return None  # batch-only backend (e.g. local) — the caller batches
    longest_shown = 0
    language = request.language

    def on_partial(text: str) -> None:
        # Server-side revisions can briefly shrink the text; never show that.
        nonlocal longest_shown
        if len(text) < longest_shown:
            return
        longest_shown = len(text)
        state.update_transcription_partial(utterance_id, text)

    smart_turn = state.smart_turn

    def on_turn_end() -> None:
        # smart_turn judged the thought complete: close the utterance now
        # instead of waiting for the VAD silence timer.
        request_close()

    try:
        session = provider.open_stream(
            config.sample_rate,
            language,
            on_partial,
            smart_turn=smart_turn,
            on_turn_end=on_turn_end if smart_turn > 0 else None,
            keyterms=request.keyterms,
        )
    except providers.STTError as error:
        _log(f"[stream-error] {error} — falling back to batch for this utterance")
        return None
    if session is None:
        return None
    for frame in segmenter.recording_frames:
        session.send(frame.tobytes())
    return session


def _finalize_stream(
    session: providers.STTStreamSession,
    seconds: float,
    state: ListenerState,
    utterance_id: int,
    request: RecognitionRequest,
) -> None:
    if _cancelled(state, utterance_id):
        session.abort()
        _log(f"[cancelled] {seconds:.1f}s live stream dropped before recognition finished")
        return
    cost = request.provider.streaming_cost_usd(seconds)
    state.add_cost("user", cost)
    state.add_usage("stt_seconds", seconds)
    state.update_utterance(
        utterance_id,
        detail=f"{seconds:.1f}s audio · live",
        cost_usd=cost,
        duration_s=round(seconds, 1),
    )
    finish_started = time.monotonic()
    try:
        text = session.finish()
    except Exception as error:  # noqa: BLE001 - same as a batch failure: settle the card
        if not _cancelled(state, utterance_id):
            _recognition_failed(state, utterance_id, error)
        return
    state.set_latency("stt", (time.monotonic() - finish_started) * 1000)
    if _cancelled(state, utterance_id):
        _log(f"[cancelled] {seconds:.1f}s live stream recognized after the user cancelled it")
        return
    if not text:
        _log(f"[dropped] {seconds:.1f}s live stream transcribed to nothing")
        state.update_utterance(utterance_id, status="empty — no speech", status_code="empty")
        _part_without_words(state, utterance_id, "this part held no words")
        return
    # A cancel landing right now is decided under the card's lock.
    if state.add_transcript(text, utterance_id):
        _log(f"[queued/live] ({seconds:.1f}s) {text}")
