import numpy as np
import pytest

from noisy_studio.listener.vad import UtteranceSegmenter, VadConfig

CONFIG = VadConfig()


@pytest.fixture
def make_frames():
    def _make(loud: bool, count: int) -> list[np.ndarray]:
        amplitude = 5000 if loud else 50
        rng = np.random.default_rng(seed=42)
        return [
            (rng.uniform(-1, 1, CONFIG.frame_samples) * amplitude).astype(np.int16)
            for _ in range(count)
        ]

    return _make


def _feed_all(segmenter, frames):
    return [u for u in (segmenter.feed(f) for f in frames) if u is not None]


def test_utterance_emitted_after_speech_followed_by_silence(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)
    speech_frames = 40  # 1.2s of speech
    silence_frames = CONFIG.end_silence_ms // CONFIG.frame_ms + 1

    utterances = _feed_all(
        segmenter,
        make_frames(False, 20) + make_frames(True, speech_frames) + make_frames(False, silence_frames),
    )

    assert len(utterances) == 1
    assert len(utterances[0]) >= speech_frames * CONFIG.frame_samples


def test_short_blip_is_dropped(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)
    blip_frames = 4  # 120ms — below min_utterance_ms
    silence_frames = CONFIG.end_silence_ms // CONFIG.frame_ms + 1

    utterances = _feed_all(
        segmenter,
        make_frames(False, 20) + make_frames(True, blip_frames) + make_frames(False, silence_frames),
    )

    assert utterances == []


def test_silence_alone_never_emits(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)

    utterances = _feed_all(segmenter, make_frames(False, 200))

    assert utterances == []


def test_overlong_speech_is_cut_at_max_utterance_length(make_frames):
    config = VadConfig(max_utterance_ms=3_000)
    segmenter = UtteranceSegmenter(config)
    frames_for_5s = 5_000 // config.frame_ms

    utterances = _feed_all(segmenter, make_frames(False, 20) + make_frames(True, frames_for_5s))

    assert len(utterances) >= 1
    assert len(utterances[0]) <= (config.max_utterance_ms // config.frame_ms + 1) * config.frame_samples


def test_flush_closes_the_open_utterance_immediately(make_frames):
    # Mic mute mid-sentence: no more frames will EVER arrive, so the
    # segmenter must hand over what it holds without waiting for silence.
    segmenter = UtteranceSegmenter(CONFIG)
    _feed_all(segmenter, make_frames(False, 20) + make_frames(True, 40))
    assert segmenter.is_recording

    utterance = segmenter.flush()

    assert utterance is not None
    assert len(utterance) >= 40 * CONFIG.frame_samples
    assert not segmenter.is_recording


def test_flush_is_a_no_op_when_idle(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)
    _feed_all(segmenter, make_frames(False, 10))

    assert segmenter.flush() is None
    assert not segmenter.is_recording


def test_low_sensitivity_ignores_speech_that_default_would_catch(make_frames):
    # Same audio, two gates: the default segmenter records it, a MIN
    # sensitivity (noisy-room) segmenter treats it as background.
    quiet_speech = [
        (frame * 0.25).astype(np.int16) for frame in make_frames(True, 40)
    ]
    silence = make_frames(False, CONFIG.end_silence_ms // CONFIG.frame_ms + 1)

    default_segmenter = UtteranceSegmenter(CONFIG)
    deaf_segmenter = UtteranceSegmenter(CONFIG)
    deaf_segmenter.mic_sensitivity_override = 0

    assert len(_feed_all(default_segmenter, make_frames(False, 20) + quiet_speech + silence)) == 1
    assert _feed_all(deaf_segmenter, make_frames(False, 20) + quiet_speech + silence) == []


def test_high_sensitivity_catches_speech_that_default_misses(make_frames):
    whisper = [(frame * 0.12).astype(np.int16) for frame in make_frames(True, 40)]
    silence = make_frames(False, CONFIG.end_silence_ms // CONFIG.frame_ms + 1)

    default_segmenter = UtteranceSegmenter(CONFIG)
    eager_segmenter = UtteranceSegmenter(CONFIG)
    eager_segmenter.mic_sensitivity_override = 100

    assert _feed_all(default_segmenter, make_frames(False, 20) + whisper + silence) == []
    assert len(_feed_all(eager_segmenter, make_frames(False, 20) + whisper + silence)) == 1


def test_default_sensitivity_scale_is_exactly_todays_behaviour():
    from noisy_studio.listener.vad import sensitivity_scale

    assert sensitivity_scale(50) == 1.0
    assert sensitivity_scale(0) == 2.0
    assert sensitivity_scale(100) == 0.5


def test_zero_silence_waits_for_first_quiet_frame_without_cutting_speech(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)
    segmenter.end_silence_ms_override = 0
    during_speech = _feed_all(segmenter, make_frames(True, 40))
    after_pause = _feed_all(segmenter, make_frames(False, 1))

    assert (len(during_speech), len(after_pause)) == (0, 1)


def test_ten_second_silence_keeps_a_nine_second_pause_open(make_frames):
    segmenter = UtteranceSegmenter(CONFIG)
    segmenter.end_silence_ms_override = 10000
    before = _feed_all(segmenter, make_frames(True, 40) + make_frames(False, 300))
    after = _feed_all(segmenter, make_frames(False, 34))

    assert (len(before), len(after)) == (0, 1)


def test_default_recording_continues_past_three_minutes_and_finishes_at_ten():
    segmenter = UtteranceSegmenter()
    frame = np.full(CONFIG.frame_samples, 5000, dtype=np.int16)
    completed_at = [
        (index + 1) * CONFIG.frame_ms
        for index in range(600_000 // CONFIG.frame_ms)
        if segmenter.feed(frame) is not None
    ]

    assert completed_at == [600_000]


@pytest.mark.parametrize("silence_ms", [2000, 3_600_000], ids=["auto", "push-to-talk"])
def test_live_length_override_closes_continuous_speech(silence_ms, make_frames):
    segmenter = UtteranceSegmenter()
    segmenter.end_silence_ms_override = silence_ms
    _feed_all(segmenter, make_frames(True, 100))
    segmenter.max_utterance_ms_override = 3000

    assert segmenter.feed(make_frames(True, 1)[0]) is not None


# --- a long message in parts (#38) -------------------------------------------
# Part length 300 ms, splitting after a 300 ms pause or 300 ms past the mark.
PARTS = VadConfig(part_ms=300, part_grace_ms=300, min_utterance_ms=0)


def _spoken(count: int, seed: int = 7) -> list[np.ndarray]:
    # Distinct loud frames: a lost, repeated or reordered sample shows.
    rng = np.random.default_rng(seed)
    return list(rng.integers(3000, 8000, (count, PARTS.frame_samples), dtype=np.int16))


def _quiet(count: int) -> list[np.ndarray]:
    return [np.zeros(PARTS.frame_samples, dtype=np.int16) for _ in range(count)]


ENDING = _quiet(PARTS.end_silence_ms // PARTS.frame_ms + 1)


def _record(segmenter, frames) -> tuple[list[tuple[int, np.ndarray]], list[np.ndarray]]:
    """Feed every frame; collect (part number, audio) handed out mid-message
    and the audio returned when the message ended."""
    parts, ends = [], []
    for frame in frames:
        number = segmenter.part
        ended = segmenter.feed(frame)
        if (part := segmenter.take_part()) is not None:
            parts.append((number, part))
        if ended is not None:
            ends.append(ended)
    return parts, ends


def test_a_long_message_splits_into_parts_without_losing_or_repeating_a_sample():
    segmenter = UtteranceSegmenter(PARTS)
    # 1.08 s without a pause: splits come at every 600 ms grace mark. The ten
    # quiet frames before the words fit in the pre-roll, so the message is
    # every frame fed, in three pieces.
    frames = _quiet(10) + _spoken(36) + ENDING

    parts, ends = _record(segmenter, frames)

    recorded = np.concatenate([audio for _, audio in parts] + ends)
    assert ([number for number, _ in parts], len(ends), np.array_equal(recorded, np.concatenate(frames))) == (
        [1, 2], 1, True)


def test_parts_are_numbered_and_each_split_waits_for_the_word_after_a_pause():
    segmenter = UtteranceSegmenter(PARTS)
    sentence = _spoken(12) + _quiet(10)  # 360 ms of words, a 300 ms pause
    frames = sentence * 4 + ENDING

    parts, ends = _record(segmenter, frames)

    # Every part ends on a pause and the next opens on a spoken frame.
    assert [(number, len(audio) // PARTS.frame_samples) for number, audio in parts] == [
        (1, 21 + 1), (2, 22), (3, 22)]
    assert (len(ends), segmenter.part) == (1, 0)


def test_a_message_that_falls_silent_at_the_mark_ends_whole():
    segmenter = UtteranceSegmenter(PARTS)

    parts, ends = _record(segmenter, _spoken(12) + ENDING)

    assert (parts, len(ends)) == ([], 1)


def test_the_length_limit_counts_every_part_of_the_message():
    segmenter = UtteranceSegmenter(PARTS)
    segmenter.max_utterance_ms_override = 1_500

    parts, ends = _record(segmenter, _spoken(50))

    handed_out = sum(len(audio) for _, audio in parts) + sum(len(audio) for audio in ends)
    assert (len(parts), len(ends), handed_out) == (2, 1, 1_500 // PARTS.frame_ms * PARTS.frame_samples)


def test_scratch_drops_only_the_part_in_progress():
    segmenter = UtteranceSegmenter(PARTS)
    parts, _ = _record(segmenter, _spoken(25))

    scratched = segmenter.discard()

    assert ([number for number, _ in parts], scratched, segmenter.part, segmenter.take_part()) == ([1], True, 0, None)


def test_a_short_last_part_is_kept_because_it_opened_on_speech():
    segmenter = UtteranceSegmenter(VadConfig(part_ms=300, part_grace_ms=300))
    _record(segmenter, _spoken(21))

    last = segmenter.flush()

    assert last is not None and len(last) == 1 * PARTS.frame_samples


def test_a_close_requested_while_idle_cannot_end_the_next_utterance_at_its_first_pause():
    segmenter = UtteranceSegmenter(VadConfig())
    segmenter.request_close()  # a stream of an earlier turn, delivered late (#208)
    # 450 ms of quiet: enough for a requested close, too short to end on silence.
    words = _spoken(10) + _quiet(15) + _spoken(10, seed=8)

    parts, ends = _record(segmenter, words + ENDING)

    assert (parts, [len(end) for end in ends]) == ([], [len(np.concatenate(words + ENDING))])
