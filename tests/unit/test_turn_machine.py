import pytest

from noisy_studio.listener.turn_machine import (
    ClipAction, FrameRoute, MicState, TurnAction, agent_interrupt, frame_route, mic_step,
    turn_state, turn_step, user_interrupt, user_turn_wait_seconds,
)


@pytest.mark.parametrize(("echo", "muted", "ptt", "held", "expected"), [
    (False, False, False, False, MicState.LISTENING),
    (False, False, True, True, MicState.LISTENING),
    (True, False, False, True, MicState.ECHO_PAUSED),
    (True, False, True, False, MicState.ECHO_PAUSED),
    (True, False, True, True, MicState.HANDOVER),
    (False, True, True, True, MicState.MUTED),
    (True, True, True, True, MicState.MUTED),
])
def test_microphone_handover(echo, muted, ptt, held, expected):
    assert mic_step(echo_paused=echo, user_muted=muted, ptt=ptt, held=held) is expected


@pytest.mark.parametrize(("owner", "addressee", "expected"), [
    ("agent1", "agent1", ClipAction.PARK_UNHEARD),
    ("agent2", "agent1", ClipAction.REQUEUE),
    ("agent1", None, ClipAction.REQUEUE),
    (None, "agent1", ClipAction.PARK_UNHEARD),
    ("", None, ClipAction.PARK_UNHEARD),
])
def test_user_interrupt(owner, addressee, expected):
    assert user_interrupt(owner=owner, addressee=addressee) is expected


@pytest.mark.parametrize(("owner", "requester", "expected"), [
    ("agent1", "agent1", ClipAction.REPLACE),
    ("agent2", "agent1", ClipAction.WAIT),
    ("agent1", None, ClipAction.WAIT),
    (None, "agent1", ClipAction.REPLACE),
    ("", "agent1", ClipAction.WAIT),
])
def test_agent_interrupt(owner, requester, expected):
    assert agent_interrupt(owner=owner, requester=requester) is expected


@pytest.mark.parametrize(
    "recording, lease_remaining, seconds_since_end, expected",
    [
        (True, -1, 10, None),
        (True, 2, 10, None),
        (False, 2, 10, 2),
        (False, -1, 0.5, 1),
        (False, -1, 2, 0),
    ],
)
def test_turn_wait_requires_capture_and_lease_to_end_before_grace(
    recording, lease_remaining, seconds_since_end, expected,
):
    assert user_turn_wait_seconds(
        recording, lease_remaining, seconds_since_end, 1.5,
    ) == expected


@pytest.mark.parametrize(("mic", "recording", "realtime", "ready", "route"), [
    (MicState.MUTED, False, True, True, FrameRoute.IDLE),
    (MicState.MUTED, True, True, True, FrameRoute.FINISH_MUTED),
    (MicState.ECHO_PAUSED, True, True, True, FrameRoute.HOLD),
    (MicState.ECHO_PAUSED, False, False, True, FrameRoute.IDLE),
    (MicState.LISTENING, False, True, False, FrameRoute.REALTIME),
    (MicState.LISTENING, True, True, True, FrameRoute.REALTIME),
    (MicState.LISTENING, False, False, False, FrameRoute.IDLE),
    (MicState.LISTENING, True, False, False, FrameRoute.LOCAL),
    (MicState.LISTENING, False, False, True, FrameRoute.LOCAL),
])
def test_frame_routing(mic, recording, realtime, ready, route):
    assert frame_route(mic, recording=recording, realtime=realtime, ready=ready) is route


@pytest.mark.parametrize(("recording", "abort", "changed", "ptt", "held", "action"), [
    (True, True, True, True, True, TurnAction.CANCEL),
    (True, False, True, True, True, TurnAction.CUT_AT_DICTATION_BOUNDARY),
    (True, False, True, False, False, TurnAction.CUT_AT_DICTATION_BOUNDARY),
    (False, True, False, False, False, TurnAction.AUTO),
    (False, False, True, True, True, TurnAction.HOLD_PTT),
    (False, False, False, True, False, TurnAction.IGNORE),
    (True, False, False, True, False, TurnAction.RELEASE_PTT),
    (True, False, False, True, True, TurnAction.HOLD_PTT),
    (True, False, False, False, True, TurnAction.AUTO),
])
def test_local_turn(recording, abort, changed, ptt, held, action):
    assert turn_step(
        recording=recording, abort=abort, dictation_changed=changed, ptt=ptt, held=held,
    ) is action


@pytest.mark.parametrize("echo, muted, ptt, held, recording, speaking, expected", [
    (False, False, False, False, False, False, "idle"),
    (True, False, False, False, False, False, "idle"),  # echo tail or manual pause
    (False, False, False, True, False, False, "idle"),  # stale lease in auto
    (False, False, False, False, True, False, "user_speaking"),
    (False, False, True, True, False, False, "user_speaking"),
    (False, False, True, False, True, True, "user_speaking"),
    (True, False, False, True, False, True, "agent_speaking"),
    (False, False, False, False, False, True, "agent_speaking"),
    (True, False, True, True, False, True, "handover"),
    (True, True, True, True, True, True, "muted"),
])
def test_public_turn(echo, muted, ptt, held, recording, speaking, expected):
    assert turn_state(
        echo_paused=echo, user_muted=muted, ptt=ptt, held=held,
        recording=recording, agent_speaking=speaking,
    ) == expected
