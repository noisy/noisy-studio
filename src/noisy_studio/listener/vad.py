"""Energy-based voice activity detection over a stream of audio frames.

Pure logic, no I/O: feed fixed-size int16 frames, get complete utterances back.
The noise floor adapts with an exponential moving average while nobody speaks,
so the speech threshold follows the room's ambient level.
"""

from collections import deque
from dataclasses import dataclass, field

import numpy as np

DEFAULT_MAX_UTTERANCE_MS = 600_000
MIN_MAX_UTTERANCE_MS = 60_000
MAX_MAX_UTTERANCE_MS = 3_600_000

# A long message is handed out in parts (#38): past this length the part
# in progress is committed - transcribed and delivered - while recording
# goes on into the next part with no gap. A scratch then loses one part,
# never the whole message, and no recognizer gets an unbounded utterance.
# The message as a whole still ends at the user's max_utterance_ms.
DEFAULT_PART_MS = 170_000
# The split waits for the next word after a pause this long, so no word is
# cut in half...
PART_PAUSE_MS = 300
# ...unless no such pause comes: then it splits anyway, so a part never
# runs past 180 s (the old hard cap) while the user is talking.
PART_GRACE_MS = 10_000

DEFAULT_MIC_SENSITIVITY = 50
MIN_MIC_SENSITIVITY, MAX_MIC_SENSITIVITY = 0, 100


def sensitivity_scale(sensitivity: int) -> float:
    """Map the user's 0-100 mic sensitivity onto a speech-threshold scale.

    50 is exactly today's default (scale 1.0). Exponential, so steps feel
    even in both directions: 0 doubles the threshold (a noisy room must
    shout to trip the mic), 100 halves it (quiet rooms, soft speakers).
    The scale never drops the effective multiplier below the noise floor,
    so a maxed slider cannot leave the mic permanently open.
    """
    return 2.0 ** ((DEFAULT_MIC_SENSITIVITY - sensitivity) / DEFAULT_MIC_SENSITIVITY)


@dataclass(frozen=True)
class VadConfig:
    sample_rate: int = 16_000
    frame_ms: int = 30
    noise_floor_alpha: float = 0.05
    speech_multiplier: float = 3.0
    min_speech_rms: float = 300.0
    start_frames: int = 2
    end_silence_ms: int = 2000
    pre_roll_ms: int = 700
    min_utterance_ms: int = 400
    max_utterance_ms: int = DEFAULT_MAX_UTTERANCE_MS
    part_ms: int = DEFAULT_PART_MS
    part_grace_ms: int = PART_GRACE_MS
    # smart_turn may close early only after at least this much silence, so a
    # sensitive setting can't cut through a user still talking with tiny gaps.
    smart_turn_min_silence_ms: int = 400

    @property
    def frame_samples(self) -> int:
        return self.sample_rate * self.frame_ms // 1000


def _rms(frame: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(frame.astype(np.float64)))))


@dataclass
class UtteranceSegmenter:
    config: VadConfig = field(default_factory=VadConfig)

    def __post_init__(self) -> None:
        pre_roll_frames = max(1, self.config.pre_roll_ms // self.config.frame_ms)
        self._pre_roll: deque[np.ndarray] = deque(maxlen=pre_roll_frames)
        self._noise_floor = self.config.min_speech_rms
        self._speech_run = 0
        self._silence_run = 0
        self._recording: list[np.ndarray] = []
        self._pre_roll_frames_included = 0
        # A long message's parts: the number of the part in progress (0 when
        # idle), the frames already handed out in earlier parts, and the
        # part committed by the last feed, waiting for take_part().
        self.part = 0
        self._committed_frames = 0
        self._committed_part: np.ndarray | None = None
        # Live-adjustable from the dashboard; None = use the config default.
        self.end_silence_ms_override: int | None = None
        self.max_utterance_ms_override: int | None = None
        # User's mic sensitivity (0-100); None = DEFAULT_MIC_SENSITIVITY.
        self.mic_sensitivity_override: int | None = None
        # "soft": smart_turn may close after a short pause (fast, may over-split).
        # "hard": smart_turn may not close before end_silence — pause-split rules.
        self.smart_turn_mode = "soft"
        # Set by an external end-of-turn signal (smart_turn) to close now.
        self._close_requested = False

    def request_close(self) -> None:
        """Force the utterance in progress to close on the next frame."""
        self._close_requested = True

    def discard(self) -> bool:
        """Scratch the utterance in progress: drop its audio, deliver
        nothing. The user's 'forget what I just said' - any mode. Only the
        part in progress goes: parts already handed out stay delivered.
        Returns whether something was actually discarded."""
        if not self.is_recording:
            return False
        self._reset_turn()
        return True

    def take_part(self) -> np.ndarray | None:
        """The part the last feed committed while recording went on, once.

        feed() keeps returning audio only when the message ENDS; a part
        handed out mid-message comes from here instead."""
        part, self._committed_part = self._committed_part, None
        return part

    def _reset_turn(self) -> None:
        # Pre-roll contains the onset of the old turn, even after a scratch.
        self._recording = []
        self._pre_roll.clear()
        self._pre_roll_frames_included = 0
        self._speech_run = 0
        self._silence_run = 0
        self._close_requested = False
        self.part = 0
        self._committed_frames = 0

    def flush(self) -> np.ndarray | None:
        """Close the utterance in progress RIGHT NOW and return its audio.

        For hard end-of-turn signals that outrank silence detection — the
        user hitting mic mute, a device teardown. Unlike request_close this
        needs no further frame: with a muted mic no frame will ever come.
        Returns None when nothing was recording or the clip is too short.
        """
        if not self.is_recording:
            return None
        return self._finish_utterance()

    @property
    def _end_silence_ms(self) -> int:
        return self.config.end_silence_ms if self.end_silence_ms_override is None else self.end_silence_ms_override

    @property
    def is_recording(self) -> bool:
        return bool(self._recording)

    @property
    def recording_frames(self) -> list[np.ndarray]:
        """Frames captured so far in the utterance in progress (incl. pre-roll)."""
        return list(self._recording)

    def feed(self, frame: np.ndarray) -> np.ndarray | None:
        """Consume one frame; return a full utterance when one just ended."""
        loud = self._is_speech(_rms(frame))
        if self.is_recording:
            return self._feed_recording(frame, loud)
        return self._feed_idle(frame, loud)

    def _is_speech(self, rms: float) -> bool:
        sensitivity = (
            self.mic_sensitivity_override
            if self.mic_sensitivity_override is not None
            else DEFAULT_MIC_SENSITIVITY
        )
        threshold = sensitivity_scale(sensitivity) * max(
            self.config.min_speech_rms,
            self._noise_floor * self.config.speech_multiplier,
        )
        return rms >= threshold

    def _feed_idle(self, frame: np.ndarray, loud: bool) -> None:
        self._pre_roll.append(frame)
        if loud:
            self._speech_run += 1
            if self._speech_run >= self.config.start_frames:
                self._recording = list(self._pre_roll)
                self._pre_roll_frames_included = len(self._pre_roll) - self._speech_run
                self._silence_run = 0
                self.part = 1
                # A close requested while idle came from a stream of an
                # earlier turn, delivered late: it must not end this one (#208).
                self._close_requested = False
        else:
            self._speech_run = 0
            alpha = self.config.noise_floor_alpha
            self._noise_floor = (1 - alpha) * self._noise_floor + alpha * _rms(frame)
        return None

    def _feed_recording(self, frame: np.ndarray, loud: bool) -> np.ndarray | None:
        max_utterance_ms = (
            self.config.max_utterance_ms
            if self.max_utterance_ms_override is None
            else self.max_utterance_ms_override
        )
        if self._part_due(loud, max_utterance_ms):
            self._commit_part()
        self._recording.append(frame)
        self._silence_run = 0 if loud else self._silence_run + 1

        silence_ms = self._silence_run * self.config.frame_ms
        ended_by_silence = not loud and silence_ms >= self._end_silence_ms
        # The user's length limit is for the whole message, every part.
        message_frames = self._committed_frames + len(self._recording)
        too_long = message_frames * self.config.frame_ms >= max_utterance_ms
        # smart_turn (close_requested) may end the utterance early — but only
        # after a real pause, never while the user is still talking through
        # micro-gaps. In "hard" mode pause-split fully rules: smart_turn cannot
        # close before end_silence_ms, so a high pause-split never over-splits.
        gate_ms = (
            self._end_silence_ms
            if self.smart_turn_mode == "hard"
            else self.config.smart_turn_min_silence_ms
        )
        smart_close = self._close_requested and not loud and silence_ms >= gate_ms
        if not (ended_by_silence or too_long or smart_close):
            return None
        return self._finish_utterance()

    def _part_due(self, loud: bool, max_utterance_ms: int) -> bool:
        """Split before this frame? Only on a spoken frame - one that can
        never end the message - so a message that falls silent near the
        mark ends whole instead of leaving an empty last part."""
        frame_ms = self.config.frame_ms
        part_ms = len(self._recording) * frame_ms
        if not loud or part_ms < self.config.part_ms:
            return False
        # The limit for the whole message wins over a split on its last frame.
        if (self._committed_frames + len(self._recording) + 1) * frame_ms >= max_utterance_ms:
            return False
        after_pause = self._silence_run * frame_ms >= PART_PAUSE_MS
        return after_pause or part_ms >= self.config.part_ms + self.config.part_grace_ms

    def _commit_part(self) -> None:
        self._committed_part = np.concatenate(self._recording)
        self._committed_frames += len(self._recording)
        self._recording = []
        self._pre_roll_frames_included = 0
        self.part += 1
        # A part splits on speech that resumed after a pause: an end of turn
        # judged in that pause was wrong, and must not close the new part.
        self._close_requested = False

    def _finish_utterance(self) -> np.ndarray | None:
        utterance = np.concatenate(self._recording)
        speech_frames = (
            len(utterance) // self.config.frame_samples
            - self._pre_roll_frames_included
            - self._silence_run
        )
        speech_ms = speech_frames * self.config.frame_ms
        # A later part opens on a spoken frame mid-message: never a blip.
        continuation = self.part > 1
        self._reset_turn()
        if speech_ms < self.config.min_utterance_ms and not continuation:
            return None
        return utterance
