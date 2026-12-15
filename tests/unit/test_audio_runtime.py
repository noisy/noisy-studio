"""Audio lifetime checks without a microphone, speakers or paid services."""

import subprocess
import sys
import threading

import pytest

from noisy_studio.listener import audio_cache, speech
from noisy_studio.listener.state import ListenerState


def test_importing_speech_does_not_start_workers():
    subprocess.run([sys.executable, "-c", """
import threading
from noisy_studio.listener import speech, live_sessions
assert not any(t.name.startswith(("tts-synth", "playback", "live-sessions")) for t in threading.enumerate())
"""], check=True, timeout=10)


def test_same_card_id_can_be_queued_in_separate_listeners(monkeypatch):
    first, second = ListenerState(), ListenerState()
    release = threading.Event()
    monkeypatch.setattr(speech, "_prepare_audio", lambda *_: None)
    monkeypatch.setattr(speech, "_play_prepared", lambda *_: release.wait(3))
    try:
        for state in (first, second):
            state.speech.cache = audio_cache.AudioCache(directory=None)
            card = state.create_utterance("claude", "played", text="Hello")
            assert speech.submit(state, "Hello", card=False, source_id=card) is not None
            assert speech.submit(state, "Hello", card=False, source_id=card) is None
        first.speech.cache.put("clip", b"first")
        assert second.speech.cache.get("clip") is None
    finally:
        release.set()
        first.shutdown_speech()
        second.shutdown_speech()


def test_shutdown_releases_a_held_turn_cancels_the_queue_and_stops_all_workers(monkeypatch):
    waiting = threading.Event()
    state = ListenerState()
    state.set_recording(True)
    monkeypatch.setattr(speech, "_prepare_audio", lambda *_: speech._PreparedSpeech("eve", "", 1, stream=True))
    wait = state.wait_for_user_silence

    def hold(**kwargs):
        waiting.set()
        return wait(**kwargs)

    monkeypatch.setattr(state, "wait_for_user_silence", hold)
    before = set(threading.enumerate())
    try:
        current = speech.submit(state, "one")
        assert waiting.wait(2)
        queued = speech.submit(state, "two")
        workers = [t for t in threading.enumerate() if t not in before and t.name.startswith(("tts-synth", "playback"))]
        assert len(workers) == 3
    finally:
        state.shutdown_speech()
    assert current.done() and queued.cancelled()
    assert not any(t.is_alive() for t in workers)
    assert not state.speech.pending_cards
    with pytest.raises(RuntimeError, match="closed"):
        speech.submit(state, "three")
    assert len(state.utterances()) == 2


def test_two_daemon_runs_release_audio_even_after_startup_failure(monkeypatch):
    from noisy_studio.listener import daemon

    listeners = []
    before = set(threading.enumerate())

    def run_without_devices(state, config):
        listeners.append(state)
        assert not state.live_sessions.agents
        state.speech.synth.submit(1, lambda: None).result(timeout=2)
        state.speech.playback.submit(1, lambda: None).result(timeout=2)
        assert any(t.name == "live-sessions" for t in set(threading.enumerate()) - before)
        if len(listeners) == 1:
            raise OSError("no input")

    monkeypatch.setattr(daemon, "_run", run_without_devices)
    with pytest.raises(OSError, match="no input"):
        daemon.run()
    daemon.run()
    first, second = listeners
    assert first.live_sessions is not second.live_sessions
    assert first.speech.cache is not second.speech.cache
    assert not any(t.name.startswith(("tts-synth", "playback", "live-sessions"))
                   for t in set(threading.enumerate()) - before)


@pytest.mark.asyncio
async def test_accepted_speech_cancelled_during_synthesis_is_unconfirmed_and_survives_restart(monkeypatch, tmp_path):
    import asyncio

    from noisy_studio import server
    from noisy_studio.listener import daemon, http_api

    state = ListenerState()
    rendering = threading.Event()
    waiting = threading.Event()
    finish = threading.Event()
    play = speech._play_prepared
    join = state.speech.join

    def slow_render(*_args):
        rendering.set()
        assert finish.wait(5)
        return speech._PreparedSpeech("eve", "", 1, stream=True)

    def await_render(*args):
        waiting.set()
        return play(*args)

    def finish_after_close():
        finish.set()
        join()

    monkeypatch.setattr(speech, "_prepare_audio", slow_render)
    monkeypatch.setattr(speech, "_play_prepared", await_render)
    monkeypatch.setattr(state.speech, "join", finish_after_close)
    monkeypatch.setattr(daemon, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(daemon, "PENDING_FILE", tmp_path / "pending.json")
    monkeypatch.setattr(server, "_ensure_daemon", lambda: pytest.fail("accepted speech must not be retried"))
    listener = http_api.start_http_api(state, 0)
    monkeypatch.setenv(server.LISTENER_PORT_ENV_VAR, str(listener.server_address[1]))
    try:
        call = asyncio.create_task(server.speak("Keep this reply", agent_id="agent-1"))
        assert await asyncio.to_thread(rendering.wait, 2)
        assert await asyncio.to_thread(waiting.wait, 2)
        # A late render must not report success through the muted-speaker path.
        state.set_voice_muted(True)
        daemon._save_history(state)
        state.shutdown_speech()
        result = await asyncio.wait_for(call, timeout=3)
    finally:
        finish.set()
        state.shutdown_speech()
        listener.shutdown()
        listener.server_close()

    restored = ListenerState()
    daemon._load_history(restored)
    assert [(row["text"], row["status"]) for row in restored.utterances()] == [
        ("Keep this reply", "unheard — daemon restarted")
    ]
    assert result == server.UNCONFIRMED_MESSAGE
    assert "do not send it again" in result
