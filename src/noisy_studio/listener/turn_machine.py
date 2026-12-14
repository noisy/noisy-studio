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


class ClipAction(Enum):
    PARK_UNHEARD = auto()
    REQUEUE = auto()
    REPLACE = auto()
    WAIT = auto()


def user_interrupt(*, owner: str | None, addressee: str | None) -> ClipAction:
    """Only another conversation's answer should resume. Dictation has no addressee."""
    if owner and owner != addressee:
        return ClipAction.REQUEUE
    return ClipAction.PARK_UNHEARD


def agent_interrupt(*, owner: str | None, requester: str | None) -> ClipAction:
    """An agent can replace its own speech. A missing owner permits the legacy stop."""
    if owner is None or owner == requester:
        return ClipAction.REPLACE
    return ClipAction.WAIT
