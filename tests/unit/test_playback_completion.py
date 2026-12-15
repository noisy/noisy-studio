from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import asyncio

import pytest

from noisy_studio import playback, tts_stream
from noisy_studio.listener import speech
from noisy_studio.listener.speech import ptt_barge_in
from noisy_studio.listener.state import ListenerState
from noisy_studio.providers.base import SynthesizedAudio


@pytest.fixture
def completion_case(monkeypatch):
    state = ListenerState()
    state.register_agent('a1')
    state.set_active_agent('a1')
    clip = state.create_utterance('claude', 'queued', text='complete reply', agent='a1')
    monkeypatch.setattr(speech, 'ECHO_TAIL_SECONDS', 0)
    return state, clip


def run_prepared(state, clip, stream=False):
    future = Future()
    future.set_result(speech._PreparedSpeech(
        'orion', 'en', 1.0, stream=stream,
        audio=None if stream else SynthesizedAudio(b'audio', 'audio/mpeg', 1.0),
    ))
    return speech._play_prepared(state, 'complete reply', 'a1', clip, clip, future)


def card_status(state, clip):
    return next(u['status'] for u in state.utterances() if u['id'] == clip)


def test_ptt_during_echo_guard_keeps_completed_batch_reply_played(monkeypatch, completion_case):
    state, clip = completion_case
    monkeypatch.setattr(speech, '_play_audio', AsyncMock())
    observed = []

    def echo_guard(_seconds):
        observed.append((ptt_barge_in(state), card_status(state, clip)))

    monkeypatch.setattr(speech.time, 'sleep', echo_guard)
    run_prepared(state, clip)

    assert observed == [(False, 'played')]
    assert card_status(state, clip) == 'played'


@pytest.mark.parametrize('cleanup_failure', [False, True])
def test_stream_completion_releases_card_and_mic_before_cleanup(monkeypatch, completion_case, cleanup_failure):
    state, clip = completion_case
    observed = []

    async def stream(*args):
        args[-1]()
        observed.append((state.playing_clip(), state.paused, ptt_barge_in(state)))
        if cleanup_failure:
            raise OSError('connection cleanup failed after playback')

    monkeypatch.setattr(speech, '_stream_and_play', stream)
    run_prepared(state, clip, stream=True)

    assert observed == [(None, False, False)]
    assert card_status(state, clip) == 'played'


@pytest.mark.parametrize('label', ['unheard', 'skipped'])
def test_completion_does_not_overwrite_an_earlier_interruption(monkeypatch, completion_case, label):
    state, clip = completion_case

    async def stream(*args):
        state.interrupt_playing_as_unheard('user action', label=label)
        args[-1]()

    monkeypatch.setattr(speech, '_stream_and_play', stream)
    run_prepared(state, clip, stream=True)

    assert card_status(state, clip) == f'{label} — user action'


@pytest.mark.parametrize('buffered', [False, True])
@pytest.mark.parametrize('returncode', [0, -9, 1])
async def test_stream_player_reports_only_successful_completion(monkeypatch, buffered, returncode):
    process = SimpleNamespace(
        returncode=returncode, wait=AsyncMock(),
        stdin=SimpleNamespace(write=Mock(), drain=AsyncMock(), close=Mock()),
    )
    monkeypatch.setattr(tts_stream, '_stream_player_command', lambda: None if buffered else ['player'])
    monkeypatch.setattr(asyncio, 'create_subprocess_exec', AsyncMock(return_value=process))
    registered = []
    monkeypatch.setattr(playback, 'register_player', lambda p: registered.append('start'))
    monkeypatch.setattr(playback, 'unregister_player', lambda p: registered.append('end'))
    callback = Mock()
    queue = asyncio.Queue()
    queue.put_nowait(None)

    if returncode != 0:
        with pytest.raises(playback.PlaybackError):
            await tts_stream._play_from_stream(queue, callback)
    else:
        await tts_stream._play_from_stream(queue, callback)

    assert (registered, callback.call_count) == (['start', 'end'], int(returncode == 0))


@pytest.mark.parametrize('stream', [False, True])
def test_player_crash_never_marks_card_played(monkeypatch, completion_case, stream):
    state, clip = completion_case

    async def failed_player(*args):
        playback.report_completion(-6)

    monkeypatch.setattr(speech, '_stream_and_play' if stream else '_play_audio', failed_player)
    with pytest.raises(playback.PlaybackError):
        run_prepared(state, clip, stream=stream)

    assert card_status(state, clip) == 'unheard — audio player failed'
    assert any(e['kind'] == 'playback_exit' and 'returncode=-6' in e['detail']
               for e in state.events_since(0))
    assert warnings(state) == ['Audio player failed (returncode=-6)']


def warnings(state) -> list[str]:
    """What the dashboard footer would show as a warning."""
    return [e['detail'] for e in state.events_since(0) if e['kind'].endswith('_error')]


def test_generation_cancelled_stream_remains_unheard(monkeypatch, completion_case):
    state, clip = completion_case

    async def cancelled_player(*args):
        playback.stop_all_players()
        playback.report_completion(-9)

    monkeypatch.setattr(speech, '_stream_and_play', cancelled_player)
    run_prepared(state, clip, stream=True)

    assert card_status(state, clip) == 'unheard — playback interrupted'
    # The user cut it (push-to-talk, stop, mute): not a warning to clear.
    assert warnings(state) == []


@pytest.mark.parametrize("owner", ["a1", "a2"])
def test_late_stream_completion_cannot_interrupt_or_release_a_successor(monkeypatch, completion_case, owner):
    state, first = completion_case
    second = state.create_utterance("claude", "queued", text="new reply", agent=owner)

    async def stream(*args):
        assert ptt_barge_in(state)
        # Progress from the old player can still arrive after the cut.
        state.update_utterance(first, status="playing through speakers…")
        state.set_playing_utterance_id(second)
        assert state.begin_playback(second, owner)
        args[-1]()

    monkeypatch.setattr(speech, "_stream_and_play", stream)
    run_prepared(state, first, stream=True)

    assert card_status(state, first) == "unheard — interrupted by push-to-talk"
    assert state.playing_utterance_id == second
    assert state.paused
    assert state.consume_interrupted(second) is None
    assert state.speaking_agents == [owner]
