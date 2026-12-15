"""Speech recognition routes: the speech test bench and trying an engine on a sample."""

import base64
import io
import json
import wave

import pytest

from noisy_studio import providers
from noisy_studio.listener import stt_lab
from noisy_studio.providers import selection


def _wav(*, seconds: float = 1.0, channels: int = 1, rate: int = 16000) -> bytes:
    recording = io.BytesIO()
    with wave.open(recording, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\0\0" * channels * int(rate * seconds))
    return recording.getvalue()


class _Recognizer:
    label = "Test recognizer"

    def __init__(self, heard: str | Exception):
        self._heard = heard
        self.heard_audio = []

    def transcribe(self, audio: bytes, language: str, keyterms=()) -> str:
        self.heard_audio.append((audio, language))
        if isinstance(self._heard, Exception):
            raise self._heard
        return self._heard


@pytest.fixture
def recordings():
    stt_lab.AUDIO_DIR.mkdir(parents=True)
    (stt_lab.AUDIO_DIR / "greeting.wav").write_bytes(_wav())
    return stt_lab.AUDIO_DIR


@pytest.fixture
def active_recognizer(monkeypatch):
    def activate(heard: str | Exception) -> _Recognizer:
        recognizer = _Recognizer(heard)
        monkeypatch.setattr(providers, "active_stt", lambda: recognizer)
        return recognizer

    return activate


def _expectations() -> dict:
    return json.loads(stt_lab.EXPECTATIONS_FILE.read_text()) if stt_lab.EXPECTATIONS_FILE.exists() else {}


def test_the_test_bench_lists_recordings_with_their_expected_words(get, recordings, active_recognizer):
    active_recognizer("")
    (recordings / "notes.txt").write_text("not a recording")
    stt_lab.EXPECTATIONS_FILE.write_text(json.dumps({"greeting.wav": "hello there"}))

    assert get("/tests/speech") == (200, {
        "engine": "Test recognizer",
        "tests": [{"file": "greeting.wav", "seconds": 1.0, "expected": "hello there"}],
    })


def test_the_first_run_of_a_recording_becomes_its_expectation(post, recordings, active_recognizer):
    active_recognizer("hello there")

    status, row = post("/tests/speech/run", {"file": "greeting.wav"})

    assert (status, row["engine"], row["expected"], row["ok"]) == (200, "Test recognizer", "hello there", True)
    assert _expectations() == {"greeting.wav": "hello there"}


def test_a_run_that_heard_other_words_fails_and_shows_the_difference(post, recordings, active_recognizer):
    stt_lab.EXPECTATIONS_FILE.write_text(json.dumps({"greeting.wav": "run the tests"}))
    active_recognizer("ruin the toast")

    _status, row = post("/tests/speech/run", {"file": "greeting.wav"})

    assert (row["ok"], row["diff"]) == (False, "[-run|+ruin] [-tests|+toast]")
    assert _expectations() == {"greeting.wav": "run the tests"}


@pytest.mark.parametrize(
    "body, expected_row",
    [
        pytest.param({"file": "greeting.wav"}, {"file": "greeting.wav", "path": "batch", "error": "engine offline"}, id="engine_failure"),
        pytest.param({"file": "../greeting.wav"}, {"error": "unknown file"}, id="file_outside_the_bench"),
    ],
)
def test_a_run_that_cannot_finish_says_why_in_its_own_row(post, recordings, active_recognizer, body, expected_row):
    active_recognizer(RuntimeError("engine offline"))

    assert post("/tests/speech/run", body) == (200, expected_row)


def test_blessing_a_recording_replaces_its_expected_words(post, recordings):
    stt_lab.EXPECTATIONS_FILE.write_text(json.dumps({"greeting.wav": "hello their"}))

    answer = post("/tests/speech/bless", {"file": "greeting.wav", "text": " hello there "})

    assert (answer, _expectations()) == ((200, {"ok": True}), {"greeting.wav": "hello there"})


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"file": "greeting.wav", "text": "  "}, id="blank_words"),
        pytest.param({"file": "missing.wav", "text": "hello"}, id="unknown_recording"),
    ],
)
def test_blessing_needs_a_recording_and_words(post, recordings, body):
    answer = post("/tests/speech/bless", body)

    assert (answer, _expectations()) == ((400, {"error": "file and non-empty text required"}), {})


def test_the_old_speech_lab_address_leads_to_the_status_page(request_daemon):
    status, headers, _payload = request_daemon("GET", "/stt-lab")

    assert (status, headers["Location"]) == (302, "/next/status")


@pytest.fixture
def ready_recognizer(monkeypatch):
    recognizer = _Recognizer("run the tests")
    monkeypatch.setattr(selection, "readiness", lambda candidate: ("ready", ""))
    monkeypatch.setattr(providers, "stt_provider", lambda name, options: recognizer)
    return recognizer


def _sample(audio: bytes) -> str:
    return base64.b64encode(audio).decode()


def test_trying_an_engine_transcribes_the_sample_in_the_users_language(post, state, ready_recognizer):
    state.set_language("pl")
    audio = _wav()

    status, answer = post("/speech-settings/transcribe", {"choice": "whisper:base", "audio": _sample(audio)})

    assert (status, answer["text"], answer["elapsed_ms"] >= 0) == (200, "run the tests", True)
    assert ready_recognizer.heard_audio == [(audio, "pl")]


@pytest.mark.parametrize(
    "choice, audio, error",
    [
        pytest.param("whisper:base", _sample(_wav(channels=2)), "Use a short mono 16 kHz speech sample.", id="stereo"),
        pytest.param("whisper:base", _sample(_wav(rate=44100)), "Use a short mono 16 kHz speech sample.", id="wrong_rate"),
        pytest.param("whisper:base", _sample(_wav(seconds=17)), "Use a short mono 16 kHz speech sample.", id="over_16_seconds"),
        pytest.param("whisper:base", "A" * 1_400_001, "Record a sample shorter than 15 seconds.", id="too_large_to_decode"),
        pytest.param("grok:tts", _sample(_wav()), "Prepare recognition before testing it.", id="a_voice_engine"),
        pytest.param("parrot:1", _sample(_wav()), "This speech engine is not available.", id="unknown_engine"),
    ],
)
def test_an_unusable_sample_is_refused_before_any_engine_hears_it(post, ready_recognizer, choice, audio, error):
    answer = post("/speech-settings/transcribe", {"choice": choice, "audio": audio})

    assert (answer, ready_recognizer.heard_audio) == ((400, {"error": error}), [])


@pytest.mark.parametrize(
    "audio",
    [pytest.param(_sample(b"not a recording"), id="not_a_wav"), pytest.param("%%%", id="not_base64"), pytest.param("", id="empty")],
)
def test_a_sample_that_is_not_audio_is_refused(post, ready_recognizer, audio):
    status, answer = post("/speech-settings/transcribe", {"choice": "whisper:base", "audio": audio})

    assert (status, "error" in answer, ready_recognizer.heard_audio) == (400, True, [])
