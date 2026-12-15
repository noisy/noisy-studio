"""Audio lifetime checks without a microphone, speakers or paid services."""

import subprocess
import sys
import threading
from types import SimpleNamespace

import pytest

from noisy_studio.listener import audio_cache, speech
from noisy_studio.listener import state as state_module
from noisy_studio.listener.state import ListenerState


def test_importing_speech_does_not_start_workers():
    subprocess.run([sys.executable, "-c", """
import threading
from types import SimpleNamespace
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

    def fail_loading_characters(state):
        listeners.append(state)
        assert not state.live_sessions.agents
        state.speech.synth.submit(1, lambda: None).result(timeout=2)
        state.speech.playback.submit(1, lambda: None).result(timeout=2)
        assert any(t.name == "live-sessions" for t in set(threading.enumerate()) - before)
        raise OSError("unreadable character settings")

    monkeypatch.setattr(daemon, "load_saved_characters", fail_loading_characters)
    for _ in range(2):
        with pytest.raises(OSError, match="unreadable character settings"):
            daemon.run()
        assert listeners[-1].speech.closed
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
    state.live_sessions.bind(state)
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
    exit_codes = []
    monkeypatch.setattr(daemon, "os", SimpleNamespace(_exit=exit_codes.append))
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _: pytest.fail("idle shutdown stalled")))
    listener = http_api.start_http_api(state, 0)
    monkeypatch.setenv(server.LISTENER_PORT_ENV_VAR, str(listener.server_address[1]))
    try:
        call = asyncio.create_task(server.speak("Keep this reply", agent_id="agent-1"))
        assert await asyncio.to_thread(rendering.wait, 2)
        assert await asyncio.to_thread(waiting.wait, 2)
        # A late render must not report success through the muted-speaker path.
        state.set_voice_muted(True)
        state.schedule_shutdown(0)
        daemon._shutdown_watcher(state)
        assert exit_codes == [0]
        assert finish.is_set()
        result = await asyncio.wait_for(call, timeout=3)
    finally:
        finish.set()
        daemon._shutdown_audio(state)
        listener.shutdown()
        listener.server_close()

    restored = ListenerState()
    daemon._load_history(restored)
    assert [(row["text"], row["status"]) for row in restored.utterances()] == [
        ("Keep this reply", "unheard — daemon restarted")
    ]
    assert result == server.UNCONFIRMED_MESSAGE
    assert "do not send it again" in result


def test_scheduled_shutdown_closes_admission_before_saving_and_discards_deferred_resumes(monkeypatch):
    from noisy_studio.listener import daemon

    state = ListenerState()
    state.live_sessions.bind(state, tick=False)
    card = state.create_utterance("claude", "played", text="First")
    release = threading.Event()
    monkeypatch.setattr(speech, "_prepare_audio", lambda *_: None)
    monkeypatch.setattr(speech, "_play_prepared", lambda *_: release.wait(3))
    observed = []

    def save(listener):
        # Runs on the exit thread, where a failed assertion would be swallowed: record instead.
        closed, resumes = listener.speech.closed, dict(listener.speech.deferred_resumes)
        try:
            speech.submit(listener, "Too late")
            late = "accepted"
        except speech.SpeechClosed:
            late = "refused"
        observed.append(("save", closed, resumes, late))
        release.set()

    monkeypatch.setattr(daemon, "_save_history", save)
    monkeypatch.setattr(daemon, "os", SimpleNamespace(_exit=lambda code: observed.append(("exit", code))))
    monkeypatch.setattr(daemon, "time", SimpleNamespace(sleep=lambda _: pytest.fail("idle shutdown stalled")))
    try:
        speech.submit(state, "First", card=False, source_id=card)
        speech.submit(state, "First", card=False, source_id=card, automatic_resume=True)
        assert card in state.speech.deferred_resumes
        state.schedule_shutdown(0)
        daemon._shutdown_watcher(state)
        assert observed == [("save", True, {}, "refused"), ("exit", 0)]
    finally:
        release.set()
        state.shutdown_speech()


def test_shutdown_stops_speech_before_guarding_the_live_device_close(monkeypatch):
    from noisy_studio.listener import daemon

    state = ListenerState()
    observed = []

    def guarded_close(_label, close):
        observed.append((state.speech.closed, close))
        return False, None  # simulate the device call timing out

    monkeypatch.setattr(daemon, "AudioCallGuard", lambda _log: SimpleNamespace(run=guarded_close))
    daemon._shutdown_audio(state)
    assert observed == [(True, state.live_sessions.shutdown)]


def test_scheduled_shutdown_waits_for_the_deadline_and_an_idle_turn():
    state = ListenerState()
    assert not state.claim_scheduled_shutdown()
    state.schedule_shutdown(60)
    assert not state.claim_scheduled_shutdown()
    state.schedule_shutdown(0)
    state.set_recording(True)
    assert not state.claim_scheduled_shutdown()
    state.set_recording(False)
    card = state.create_utterance("claude", "queued", text="Hello")
    state.set_playing_utterance_id(card)
    assert state.begin_playback(card, "agent-1")
    assert not state.claim_scheduled_shutdown()
    assert not state.speech.closed
    state.release_playback(card, "agent-1")
    state.set_playing_utterance_id(card)  # a second handoff has not yet started playing
    assert state.claim_scheduled_shutdown()
    assert not state.begin_playback(card, "agent-1")


def test_scheduled_shutdown_waits_a_bounded_time_for_speech_being_recognized(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(state_module, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: clock[0]))
    state = ListenerState()
    state.create_utterance("user", "transcribing (Grok)…", status_code="transcribing")
    state.schedule_shutdown(0)

    waiting = state.claim_scheduled_shutdown()
    clock[0] += state_module.SHUTDOWN_RECOGNITION_GRACE_SECONDS
    gave_up = state.claim_scheduled_shutdown()

    assert (waiting, gave_up) == (False, True)


def test_scheduled_shutdown_goes_once_recognition_is_done():
    state = ListenerState()
    card = state.create_utterance("user", "transcribing (Grok)…", status_code="transcribing")
    state.schedule_shutdown(0)
    assert not state.claim_scheduled_shutdown()

    state.add_transcript("words", card)

    assert state.claim_scheduled_shutdown()


def _paused_clip(state: ListenerState) -> int:
    clip = state.create_utterance("claude", "queued", text="Paused answer", agent="agent-1")
    state.wait_for_user_silence(playback_id=clip)
    assert state.begin_playback(clip, "agent-1")
    state.set_playback_paused(lambda: True)
    return clip


def _cards(state: ListenerState) -> list[tuple[str, str]]:
    return [(card["text"], card["status"]) for card in state.utterances()]


def test_a_paused_clip_that_is_never_resumed_does_not_hold_a_restart_and_stays_replayable():
    state = ListenerState()
    _paused_clip(state)
    state.schedule_shutdown(0)

    claimed = state.claim_scheduled_shutdown()
    restored = ListenerState()
    restored.load_history(state.snapshot_for_restart())

    unheard = [("Paused answer", "unheard — daemon restarted")]
    assert (claimed, _cards(state), _cards(restored)) == (True, unheard, unheard)


@pytest.mark.parametrize("busy", ["resumed", "recording"])
def test_a_paused_clip_still_holds_a_restart_once_resumed_or_while_the_user_records(busy):
    state = ListenerState()
    _paused_clip(state)
    if busy == "resumed":
        state.set_playback_paused(lambda: False)
    else:
        state.set_recording(True)
    state.schedule_shutdown(0)

    claimed = state.claim_scheduled_shutdown()

    assert (claimed, _cards(state)) == (False, [("Paused answer", "playing through speakers…")])
