"""Scratch my words: the scratch hotkey and POST /abort-recording (#27).

The capture scratches a turn it is still recording. Words whose recording
already ended may still be in recognition: they are cancelled at once and
never reach the agent. For a part of a long message, the agent then hears
of it as of a recall (#38), so it never waits for a part that will not come.
"""

from noisy_studio.listener import unfinished_parts
from noisy_studio.listener.state import ListenerState


def scratch(state: ListenerState, reason: str) -> None:
    cancelled = state.request_recording_abort(reason)
    if cancelled:
        unfinished_parts.after_recall(state, cancelled)
