import pytest

from noisy_studio.listener.turn_machine import (
    ClipAction, MicState, agent_interrupt, mic_step, user_interrupt,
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
