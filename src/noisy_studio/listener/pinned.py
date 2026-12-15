"""Pinned conversations: the ones you hear in Pinned mode, beside the mic's.

The pins are a list kept through mode changes and daemon restarts (saved with
the other preferences). They are heard only while Pinned mode is on; Focus and
ADHD keep them, unused. A pin may name a conversation that has not registered
yet: after a restart the sessions return one by one. Settling or snoozing a
conversation takes its pin off, as it takes its mute off (dismiss_agent).
"""

import threading
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from noisy_studio.listener.state import ListenerState

NOT_PINNED = "not pinned"
MUTED_REFUSAL = "A muted conversation cannot be pinned. Unmute it first."
STORAGE_FAILURE = "Could not save the pinned conversations. Check storage and retry."


class PinnedSet:
    """The pins, oldest first. One immutable tuple swapped whole, so the mute
    rule reads it without a lock. Writers go through `apply`, which holds a
    small lock of its own: two changes at once never lose one."""

    def __init__(self) -> None:
        self._names: tuple[str, ...] = ()
        self._write = threading.Lock()

    def __contains__(self, name: object) -> bool:
        return name in self._names

    def snapshot(self) -> list[str]:
        return list(self._names)

    def changed(self, name: str, pinned: bool) -> list[str]:
        """The list after pinning or unpinning `name`, without applying it."""
        if pinned:
            return [*self._names] if name in self._names else [*self._names, name]
        return [kept for kept in self._names if kept != name]

    def apply(self, name: str, pinned: bool) -> list[str]:
        """Pin or unpin one conversation: read, change and swap as one step."""
        with self._write:
            self._names = tuple(self.changed(name, pinned))
            return list(self._names)

    def replace(self, names: object) -> None:
        if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
            raise ValueError("pinned_agents must be a list of conversation names")
        with self._write:
            self._names = tuple(dict.fromkeys(names))


def set_pinned(state: "ListenerState", name: str, pinned: bool) -> list[str]:
    """Pin or unpin in memory. Unpinning the conversation on the speakers
    while Pinned mode is on cuts its clip, which parks as unheard - the same
    as leaving it in Focus."""
    names = state.pins.apply(name, pinned)
    if not pinned and state.agent_mute_reason(name) == NOT_PINNED and state.interrupt_playing_as_unheard(NOT_PINNED, agent=name):
        state.stop_playback()
    return names


def pin_agent(state: "ListenerState", settings_file: Path, body: object) -> tuple[dict, int]:
    """POST /pin-agent {agent, pinned}. Idempotent; saved before it applies.
    `pinned` is a JSON boolean, true when absent."""
    from noisy_studio.listener import settings

    presented = str(body.get("agent", "")).strip() if isinstance(body, dict) else ""
    if not presented:
        return {"error": "agent required"}, 400
    name = state.conversations.resolve(presented) or presented
    pinned = body.get("pinned", True)
    if not isinstance(pinned, bool):
        return {"error": "pinned must be true or false"}, 400
    if pinned and name not in state.agents:
        return {"error": "unknown conversation"}, 404
    if pinned and name in state.muted_agents:
        return {"error": MUTED_REFUSAL}, 409
    try:
        names = settings.update_pinned(state, settings_file, name, pinned)
    except OSError:
        state.add_event("settings_error", STORAGE_FAILURE)
        return {"error": STORAGE_FAILURE}, 503
    state.add_event("agent", f"'{name}' {'pinned' if pinned else 'unpinned'}")
    return {"pinned_agents": names}, 200
