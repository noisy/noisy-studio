"""Voice routes: characters, speaker styles and voice previews."""

import base64
import json
from types import SimpleNamespace

import pytest

from noisy_studio import providers
from noisy_studio.listener import http_api
from noisy_studio.providers import config as provider_config
from noisy_studio.providers import selection


def test_each_conversation_shows_its_own_character(get, state):
    for agent, voice in (("builder", "luna"), ("reviewer", "rex")):
        state.register_agent(agent)
        state.set_character({"voice": voice}, agent)
    state.set_active_agent("builder")

    voices = [get(path)[1]["character"]["voice"] for path in ("/character?agent=reviewer", "/character")]

    assert voices == ["rex", "luna"]


@pytest.mark.parametrize("route", ["/speaker-style", "/speaker-color"])
def test_a_speaker_gets_a_color_and_a_title_that_survive_a_restart(post, state, route):
    answer = post(route, {"speaker": "chat", "color": "purple", "label": "Stream chat"})

    assert answer == (200, {"ok": True, "speaker": "chat", "color": "purple", "label": "Stream chat"})
    assert (state.speaker_colors(), state.speaker_labels()) == ({"chat": "purple"}, {"chat": "Stream chat"})
    assert json.loads(http_api.SPEAKER_COLORS_FILE.read_text()) == {
        "colors": {"chat": "purple"}, "labels": {"chat": "Stream chat"}}


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"color": "purple"}, id="no_speaker"),
        pytest.param({"speaker": "chat", "color": "teal"}, id="color_outside_the_palette"),
    ],
)
def test_an_unusable_speaker_style_is_refused_and_not_saved(post, state, body):
    status, answer = post("/speaker-style", body)

    assert (status, "one of default/normal/green/purple/red" in answer["error"]) == (400, True)
    assert (state.speaker_colors(), http_api.SPEAKER_COLORS_FILE.exists()) == ({}, False)


class _Voice:
    """A voice engine that returns a fixed clip and remembers what it was asked to say."""

    def __init__(self, options: dict):
        self.options = options
        self.spoken = []

    async def synthesize(self, text, voice, language, speed):
        self.spoken.append((voice, language, speed))
        return SimpleNamespace(audio=b"a short clip", content_type="audio/mpeg")


@pytest.fixture
def voice_engine(monkeypatch):
    engines = []
    monkeypatch.setattr(selection, "readiness", lambda candidate: ("ready", ""))
    monkeypatch.setattr(providers, "tts_provider", lambda name, options: engines.append(_Voice(options)) or engines[-1])
    return engines


def test_a_preview_plays_the_chosen_voice_itself_not_its_speaker_mapping(post, voice_engine):
    provider_config.save_selection("tts", "grok", {"voice_bindings": {"ara": "eve"}})

    status, answer = post("/speech-settings/preview", {"choice": "grok:tts", "voice": "ara"})

    assert (status, answer["content_type"], base64.b64decode(answer["audio"])) == (200, "audio/mpeg", b"a short clip")
    [engine] = voice_engine
    assert ("voice_bindings" in engine.options, engine.spoken) == (False, [("ara", "en", 1.0)])


@pytest.mark.parametrize(
    "body, error",
    [
        pytest.param({"choice": "grok:tts", "voice": "nobody"}, "Choose a voice from this engine.", id="foreign_voice"),
        pytest.param({"choice": "grok:stt", "voice": "ara"}, "Prepare the voice engine before previewing it.", id="not_a_voice_engine"),
        pytest.param({"choice": "parrot:1", "voice": "ara"}, "This speech engine is not available.", id="unknown_engine"),
    ],
)
def test_a_preview_explains_why_it_cannot_play(post, voice_engine, body, error):
    assert (post("/speech-settings/preview", body), voice_engine) == ((400, {"error": error}), [])


def test_a_preview_from_an_engine_that_is_not_ready_asks_to_prepare_it(post, voice_engine, monkeypatch):
    monkeypatch.setattr(selection, "readiness", lambda candidate: ("setup", "Add a key"))

    answer = post("/speech-settings/preview", {"choice": "grok:tts", "voice": "ara"})

    assert (answer, voice_engine) == ((400, {"error": "Prepare the voice engine before previewing it."}), [])


def test_a_failed_preview_shows_the_engines_own_reason(post, monkeypatch):
    def broken(name, options):
        raise providers.TTSError("The voice service is down")

    monkeypatch.setattr(selection, "readiness", lambda candidate: ("ready", ""))
    monkeypatch.setattr(providers, "tts_provider", broken)

    answer = post("/speech-settings/preview", {"choice": "grok:tts", "voice": "ara"})

    assert answer == (400, {"error": "The voice service is down"})
