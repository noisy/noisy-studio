"""Pure microphone and playback decisions. The listener remains the source of state."""

from enum import Enum, StrEnum, auto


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


class TurnState(StrEnum):
    IDLE = auto()
    USER_SPEAKING = auto()
    AGENT_SPEAKING = auto()
    HANDOVER = auto()
    MUTED = auto()


def uses_ptt(detection_mode: str, dictation_session: int) -> bool:
    """Dictation uses the key lease even in auto mode."""
    return detection_mode == "ptt" or bool(dictation_session)


def turn_state(
    *, echo_paused: bool, user_muted: bool, ptt: bool, held: bool,
    recording: bool, agent_speaking: bool,
) -> TurnState:
    """Who has the floor? A held key claims it before a segment opens."""
    mic = mic_step(echo_paused=echo_paused, user_muted=user_muted, ptt=ptt, held=held)
    if mic is MicState.MUTED:
        return TurnState.MUTED
    if mic is MicState.HANDOVER:
        return TurnState.HANDOVER
    if recording or (ptt and held):
        return TurnState.USER_SPEAKING
    if agent_speaking:
        return TurnState.AGENT_SPEAKING
    return TurnState.IDLE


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


class FrameRoute(Enum):
    IDLE = auto()
    HOLD = auto()
    FINISH_MUTED = auto()
    REALTIME = auto()
    LOCAL = auto()


def frame_route(mic: MicState, *, recording: bool, realtime: bool, ready: bool) -> FrameRoute:
    """Route the frame after handover. Closing a turn checks cancellation separately."""
    if mic is not MicState.LISTENING:
        if not recording:
            return FrameRoute.IDLE
        return FrameRoute.FINISH_MUTED if mic is MicState.MUTED else FrameRoute.HOLD
    if realtime:
        return FrameRoute.REALTIME
    # An open turn retains the recognizer it started with.
    if not ready and not recording:
        return FrameRoute.IDLE
    return FrameRoute.LOCAL


class TurnAction(Enum):
    CANCEL = auto()
    CUT_AT_DICTATION_BOUNDARY = auto()
    IGNORE = auto()
    AUTO = auto()
    HOLD_PTT = auto()
    RELEASE_PTT = auto()


def turn_step(
    *, recording: bool, abort: bool, dictation_changed: bool, ptt: bool, held: bool,
) -> TurnAction:
    """Decide how to feed the local segmenter. It alone detects voice onset and end."""
    if recording and abort:
        return TurnAction.CANCEL
    if recording and dictation_changed:
        return TurnAction.CUT_AT_DICTATION_BOUNDARY
    if not ptt:
        return TurnAction.AUTO
    if held:
        return TurnAction.HOLD_PTT
    return TurnAction.RELEASE_PTT if recording else TurnAction.IGNORE


def user_turn_wait_seconds(
    recording: bool, lease_remaining: float, seconds_since_end: float, grace_s: float,
) -> float | None:
    """None waits for capture, a duration waits for lease/grace, zero may play."""
    if recording:
        return None
    if lease_remaining > 0:
        return lease_remaining
    return max(0.0, grace_s - seconds_since_end)
