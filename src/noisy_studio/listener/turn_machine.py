"""Pure microphone and playback decisions. The listener remains the source of state."""

from enum import Enum, auto


class MicState(Enum):
    LISTENING = auto()
    ECHO_PAUSED = auto()
    MUTED = auto()
    HANDOVER = auto()


def mic_step(*, echo_paused: bool, user_muted: bool, ptt: bool, held: bool) -> MicState:
    """A deliberate key press can take the mic from playback, even during its echo tail."""
    if user_muted:
        return MicState.MUTED
    if not echo_paused:
        return MicState.LISTENING
    if ptt and held:
        return MicState.HANDOVER
    return MicState.ECHO_PAUSED
