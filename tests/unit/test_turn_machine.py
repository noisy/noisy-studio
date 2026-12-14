import pytest

from noisy_studio.listener.turn_machine import MicState, mic_step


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
