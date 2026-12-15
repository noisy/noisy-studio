"""Choosing speech engines: the catalog, switching, and fetching local models."""

import pytest

from noisy_studio.providers import config as provider_config
from noisy_studio.providers import local as local_provider


def test_the_engine_catalog_names_the_active_engines_and_their_downloads(get, monkeypatch):
    provider_config.save(tts="local")
    downloads = [{"name": "whisper-base", "state": "missing"}]
    monkeypatch.setattr(local_provider, "download_status", lambda: downloads)

    status, answer = get("/providers")

    assert (status, answer["active"], answer["downloads"]) == (200, {"tts": "local", "stt": "grok"}, downloads)
    assert [engine["name"] for engine in answer["catalog"]] == ["grok", "local"]


@pytest.fixture
def prefetches(monkeypatch):
    calls = []
    monkeypatch.setattr(local_provider, "prefetch_models", lambda **kwargs: calls.append(kwargs) or True)
    return calls


def _active_engines() -> dict:
    return {"tts": provider_config.tts_provider_name(), "stt": provider_config.stt_provider_name()}


def test_switching_engines_takes_effect_at_once_and_fetches_the_local_weights(post, prefetches, monkeypatch):
    monkeypatch.setattr(local_provider, "models_present", lambda **kwargs: True)

    answer = post("/providers", {"tts": "local", "local": {"tts_engine": "say"}})

    assert answer == (200, {"tts": "local", "stt": "grok"})
    assert (_active_engines(), provider_config.local_options()["tts_engine"]) == ({"tts": "local", "stt": "grok"}, "say")
    assert len(prefetches) == 1


def test_switching_to_missing_local_models_downloads_them_first_and_keeps_the_current_engines(
    post, prefetches, monkeypatch,
):
    monkeypatch.setattr(local_provider, "models_present", lambda **kwargs: False)

    status, answer = post("/providers", {"stt": "local", "local": {"stt_model": "small"}})

    assert (status, "current engines remain active" in answer["error"]) == (409, True)
    assert _active_engines() == {"tts": "grok", "stt": "grok"}
    [fetched] = prefetches
    assert (fetched["tts"], fetched["stt"], fetched["options"]["stt_model"]) == (False, True, "small")


def test_retry_starts_the_downloads_again_without_changing_engines(post, prefetches):
    answer = post("/providers", {"prefetch": True})

    assert (answer, prefetches) == ((200, {"tts": "grok", "stt": "grok"}), [{}])


@pytest.mark.parametrize(
    "body, error",
    [
        pytest.param({}, "nothing to change", id="empty"),
        pytest.param({"stt": "parrot"}, "unknown stt provider 'parrot'", id="unknown_engine"),
        pytest.param({"local": {"gpu": "on"}}, "Unsupported local speech option.", id="unknown_option"),
        pytest.param({"local": {"stt_model": "enormous"}}, "Choose an available local model.", id="unknown_model"),
        pytest.param({"local": {"tts_engine": "robot"}}, "Choose an available local model.", id="unknown_voice_engine"),
    ],
)
def test_an_unusable_engine_choice_is_refused_and_changes_nothing(post, body, error):
    answer = post("/providers", body)

    assert (answer, provider_config.PROVIDERS_FILE.exists()) == ((400, {"error": error}), False)
