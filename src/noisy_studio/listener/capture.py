"""Native microphone turn handling, from one PCM frame to recognition submission."""

import time
from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass

import numpy as np

from noisy_studio import providers
from noisy_studio.listener import live_sessions, stt
from noisy_studio.listener.state import ListenerState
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
            _log("[recording] closed — input reopened")
            self._state.add_event("recording_done", "closed — input reopened")
            self._finalize_open_segment()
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
        ptt = state.detection_mode == "ptt" or bool(dictation)
        if (
            state.paused
            and not state.user_muted
            and ptt
            and state.ptt_held
        ):
            # Echo mute vs a HELD key: the key wins (#61, #64).
            if self._barge_in(bool(dictation)):
                _log("[recording] push-to-talk interrupted the agent")
                state.add_event("barge_in", "push-to-talk interrupted the agent's speech")
        if state.paused:
            # A muted mic isn't listening — the oscilloscope must
            # flatline instead of showing our own playback echo.
            state.set_mic_level(0.0)
            # And it must never CLAIM to be recording (#61): the UI
            # read a stale flag while no frame reached the segmenter.
            if not segmenter.is_recording:
                state.set_recording(False)
            # A muted mic must not stay recording either: paused
            # frames never reach the segmenter, so an utterance
            # open at mute time would freeze in "transcribing…"
            # until unmute. Mute is the hardest end-of-turn signal
            # there is — close the segment NOW with the audio it
            # already holds. Only for the user's explicit mute:
            # the transient echo-pause during playback must not
            # cut a PTT barge-in recording short.
            if segmenter.is_recording and state.user_muted:
                _log("[recording] closed by mic mute")
                state.add_event("recording_done", "closed by mic mute")
                self._finalize_open_segment()
            return
        # Live level for the dashboard oscilloscope: frame RMS in
        # 0..1, scaled so normal speech lands around 0.2-0.8.
        rms = float(np.sqrt(np.mean((frame / 32768.0) ** 2)))
        state.set_mic_level(min(1.0, rms * MIC_LEVEL_GAIN))
        if state.realtime_agent:
            # A real-time session owns the mic: its real-time model hears
            # these frames instead of the transcriber, or every word
            # would reach the reasoning model twice. The level above
            # keeps moving - you see you are heard. A turn open when
            # the session began is delivered now.
            if segmenter.is_recording:
                _log("[recording] closed — a real-time session took the mic")
                state.add_event("recording_done", "closed — a real-time session took the mic")
                self._finalize_open_segment()
            state.set_recording(False)
            live_sessions.MANAGER.feed(frame.tobytes(), config.sample_rate)
            return
        # Unprepared recognition stays idle, but local speech needs no
        # cloud key. An in-progress turn retains its captured engine.
        if not self._recognition_ready and not segmenter.is_recording:
            state.set_recording(False)
            return
        # Scratch-my-words: the cancel hotkey (or /abort-recording)
        # kills the utterance in progress in ANY mode - audio
        # dropped, card marked cancelled, stream torn down.
        if state.consume_recording_abort() and segmenter.is_recording:
            segmenter.discard()
            state.set_recording(False)
            if self._stream is not None:
                self._stream.abort()
                self._stream = None
            if self._current_utterance_id:
                state.mark_utterance_cancelled(self._current_utterance_id)
            _log("[recording] scratched by the cancel hotkey")
            state.add_event("recording_done", "scratched — cancel hotkey")
            return
        # A dictation boundary is a hard cut: words said to an agent
        # before the dictate key must not be pasted, and dictated
        # words must not reach the agent. Close the open utterance
        # now, with the audio it holds, under the target it opened with.
        if segmenter.is_recording and self._current_dictation != dictation:
            _log("[recording] closed at a dictation boundary")
            state.add_event("recording_done", "closed — dictation started or ended")
            self._finalize_open_segment()
            return
        # Push-to-talk: the held button IS the turn signal. Idle =
        # cold mic (nothing captured); held = the utterance never
        # closes on silence; release = close it right now.
        ptt_held = ptt and state.ptt_held
        if ptt and not ptt_held and not segmenter.is_recording:
            state.set_recording(False)
            return
        if ptt_held:
            segmenter.end_silence_ms_override = PTT_NEVER_CLOSE_MS
        else:
            segmenter.end_silence_ms_override = state.end_silence_ms
            if ptt and segmenter.is_recording:
                segmenter.request_close()
        segmenter.max_utterance_ms_override = state.max_utterance_ms
        segmenter.smart_turn_mode = state.smart_turn_mode
        segmenter.mic_sensitivity_override = state.mic_sensitivity
        was_recording = segmenter.is_recording
        utterance = segmenter.feed(frame)
        state.set_recording(segmenter.is_recording)
        if segmenter.is_recording and not was_recording:
            _log("[recording] user started speaking")
            state.add_event("recording")
            self._current_dictation = dictation
            self._current_utterance_id = state.create_utterance(
                "user", "recording…", dictation=dictation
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
                self._stream = _start_stream(
                    segmenter, config, state, self._current_utterance_id, self._recognition_request
                )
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
                        self._current_utterance_id, status="dropped — too short"
                    )
        if utterance is not None:
            seconds = len(utterance) / config.sample_rate
            # Archive in BOTH modes: the segmenter hands back the
            # full utterance even when a live stream transcribed it,
            # and live mode is precisely where the mangled
            # transcripts happen - the evidence must cover it.
            self._archive(
                self._current_utterance_id,
                stt.encode_wav(utterance, config.sample_rate),
            )
            if self._stream is not None:
                self._stt_executor.submit(
                    _finalize_stream, self._stream, seconds, state,
                    self._current_utterance_id, self._recognition_request
                )
                self._stream = None
            else:
                self._stt_executor.submit(
                    _transcribe_and_enqueue,
                    utterance,
                    config.sample_rate,
                    state,
                    self._current_utterance_id,
                    self._recognition_request,
                )

    def _finalize_open_segment(self) -> None:
        """Close a turn with the audio it holds when no further frame will arrive."""
        state, config = self._state, self._config
        utterance = self._segmenter.flush()
        state.set_recording(False)
        if utterance is not None:
            self._archive(
                self._current_utterance_id, stt.encode_wav(utterance, config.sample_rate)
            )
        if self._stream is not None:
            seconds = (
                len(utterance) / config.sample_rate
                if utterance is not None
                else config.min_utterance_ms / 1000
            )
            self._stt_executor.submit(
                _finalize_stream, self._stream, seconds, state,
                self._current_utterance_id, self._recognition_request
            )
            self._stream = None
        elif utterance is not None:
            self._stt_executor.submit(
                _transcribe_and_enqueue,
                utterance,
                config.sample_rate,
                state,
                self._current_utterance_id,
                self._recognition_request,
            )
        else:
            state.update_utterance(
                self._current_utterance_id, status="dropped — too short"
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
    cost = provider.cost_usd(seconds)
    state.add_cost("user", cost)
    state.add_usage("stt_seconds", seconds)
    _log(f"[transcribing] {seconds:.1f}s of audio (batch)")
    state.add_event("transcribing", f"{seconds:.1f}s")
    state.update_utterance(
        utterance_id,
        status=f"transcribing ({provider.label})…",
        detail=f"{seconds:.1f}s audio",
        cost_usd=cost,
        duration_s=round(seconds, 1),
    )
    stt_started = time.monotonic()
    wav_bytes = stt.encode_wav(samples, sample_rate)
    try:
        text = provider.transcribe(wav_bytes, request.language, request.keyterms)
        state.set_latency("stt", (time.monotonic() - stt_started) * 1000)
    except providers.STTError as error:
        _log(f"[stt-error] {error}")
        state.add_event("stt_error", str(error)[:200])
        state.update_utterance(utterance_id, status="transcription error")
        return
    if not text:
        _log(f"[dropped] {seconds:.1f}s of audio transcribed to nothing")
        state.add_event("dropped", f"{seconds:.1f}s of audio, no speech")
        state.update_utterance(utterance_id, status="empty — no speech")
        return
    state.add_transcript(text, utterance_id)
    _log(f"[queued] ({seconds:.1f}s) {text}")


def _start_stream(
    segmenter, config: VadConfig, state: ListenerState, utterance_id: int,
    request: RecognitionRequest,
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
        segmenter.request_close()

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
    text = session.finish()
    state.set_latency("stt", (time.monotonic() - finish_started) * 1000)
    if not text:
        _log(f"[dropped] {seconds:.1f}s live stream transcribed to nothing")
        state.update_utterance(utterance_id, status="empty — no speech")
        return
    state.add_transcript(text, utterance_id)
    _log(f"[queued/live] ({seconds:.1f}s) {text}")
