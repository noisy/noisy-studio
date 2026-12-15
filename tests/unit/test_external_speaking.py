"""A client that reports speaking over POST /speaking and drops before its
``false`` must not hold the turn or a graceful restart forever (#214)."""

from types import SimpleNamespace

import pytest

from noisy_studio.listener import state as state_module
from noisy_studio.listener.external_speaking import EXTERNAL_SPEAKING_TTL_SECONDS
from noisy_studio.listener.state import ListenerState

TTL = EXTERNAL_SPEAKING_TTL_SECONDS


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(state_module, "time", SimpleNamespace(time=lambda: now[0], monotonic=lambda: now[0]))
    return now


def _speaking(state: ListenerState) -> dict:
    snapshot = state.turn_snapshot()
    return {key: snapshot[key] for key in ("turn", "claude_speaking", "speaking_agents")}


def test_a_claim_nobody_ends_leaves_the_turn_once_it_lapses(clock):
    state = ListenerState()
    state.set_claude_speaking(True, "a1")

    clock[0] += TTL - 1
    held = _speaking(state)
    clock[0] += 1
    lapsed = _speaking(state)

    assert (held, lapsed) == (
        {"turn": {"state": "agent_speaking", "playback_active": True, "owner": "a1"},
         "claude_speaking": True, "speaking_agents": ["a1"]},
        {"turn": {"state": "idle", "playback_active": False, "owner": None},
         "claude_speaking": False, "speaking_agents": []},
    )


def test_a_restart_waits_for_a_claim_only_until_it_lapses(clock):
    state = ListenerState()
    state.set_claude_speaking(True, "a1")
    state.schedule_shutdown(0)

    clock[0] += TTL - 1
    waiting = state.claim_scheduled_shutdown()
    clock[0] += 1
    gone = state.claim_scheduled_shutdown()

    assert (waiting, gone) == (False, True)


def test_each_report_renews_the_claim(clock):
    state = ListenerState()
    state.set_claude_speaking(True, "a1")
    clock[0] += TTL - 1

    state.set_claude_speaking(True, "a1")
    clock[0] += TTL - 1

    assert state.turn_snapshot()["turn"]["owner"] == "a1"


def test_a_lapsed_claims_speaker_does_not_come_back_with_the_next_claim(clock):
    state = ListenerState()
    state.set_claude_speaking(True, "a1")
    clock[0] += TTL

    state.set_claude_speaking(True, "a2")

    assert _speaking(state) == {
        "turn": {"state": "agent_speaking", "playback_active": True, "owner": "a2"},
        "claude_speaking": True, "speaking_agents": ["a2"],
    }


@pytest.mark.parametrize("elapsed, mic_muted", [(TTL - 1, True), (TTL, False)], ids=["live", "lapsed"])
def test_resuming_playback_mutes_the_mic_only_for_a_live_claim(clock, elapsed, mic_muted):
    state = ListenerState()
    state.set_claude_speaking(True, "a1")
    clock[0] += elapsed

    state.set_playback_paused(lambda: False)

    assert state.paused is mic_muted


@pytest.mark.parametrize("busy", ["native clip", "recording"])
def test_native_playback_and_recording_hold_a_restart_past_any_claim_lifetime(clock, busy):
    state = ListenerState()
    if busy == "recording":
        state.set_recording(True)
    else:
        clip = state.create_utterance("claude", "queued", agent="a1")
        state.wait_for_user_silence(playback_id=clip)
        assert state.begin_playback(clip, "a1")
    state.schedule_shutdown(0)

    clock[0] += 10 * TTL

    assert not state.claim_scheduled_shutdown()
