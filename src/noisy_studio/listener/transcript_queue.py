"""Pending instructions. Callers hold the listener lock, never across provider I/O."""

from dataclasses import dataclass, replace

from noisy_studio.harness.provider import HOOK_PICKUP, SENDABLE, Speech


@dataclass(frozen=True)
class Transcript:
    text: str
    timestamp: float
    utterance_id: int = 0
    # Which agent this speech was addressed TO — the agent active when the
    # utterance STARTED (#17). Switching tabs while a sentence is finishing
    # or transcribing must not reroute it. Empty = legacy/unstamped.
    addressee: str = ""
    delivery_state: str = "queued"

    def speech(self) -> Speech:
        return Speech(self.utterance_id, self.addressee, self.text, self.timestamp)

    def matches(self, speech: Speech) -> bool:
        # Legacy cards can share id zero, including within a single conversation.
        return (self.utterance_id == speech.utterance_id and self.addressee == speech.conversation
                and self.timestamp == speech.created_at)


class TranscriptQueue:
    def __init__(self) -> None:
        self._items: list[Transcript] = []

    def append(self, item: Transcript) -> None:
        self._items.append(item)

    def snapshot(self) -> tuple[Transcript, ...]:
        return tuple(self._items)

    def holds(self, speech: Speech) -> bool:
        return any(t.matches(speech) for t in self._items)

    def restore(self, speech: Speech, state: str) -> None:
        if not self.holds(speech):
            self.append(Transcript(speech.text, speech.created_at, speech.utterance_id, speech.conversation, state))

    def sendable_count(self) -> int:
        return sum(t.delivery_state in SENDABLE for t in self._items)

    def pending_send(self, agent: str) -> list[Speech]:
        return [t.speech() for t in self._items if t.addressee == agent and t.delivery_state in SENDABLE]

    def reserve(self, speech: Speech) -> bool:
        for index, item in enumerate(self._items):
            if item.matches(speech) and item.delivery_state in SENDABLE:
                self._items[index] = replace(item, delivery_state="uncertain")
                return True
        return False

    def record(self, speech: Speech, state: str) -> None:
        if state in ("confirmed", "cancelled"):
            self._items = [t for t in self._items if not t.matches(speech)]
        else:
            self._items = [replace(t, delivery_state=state) if t.matches(speech) else t for t in self._items]

    def cancellable(self, utterance_id: int) -> list[Transcript]:
        return [t for t in self._items if t.utterance_id == utterance_id and t.delivery_state in HOOK_PICKUP]

    def finish_cancel(self, approved: list[Transcript]) -> bool:
        # Reservation replaces an immutable item. Recheck after cancellation I/O.
        before = len(self._items)
        self._items = [t for t in self._items if t not in approved]
        return len(self._items) != before

    def pickup(self, agent: str | None, active: str | None, claimed: set[Speech] | None = None) -> list[Transcript]:
        # A legacy unnamed poll takes all. Unstamped speech follows the active conversation.
        addressed = [t for t in self._items
                     if agent is None or t.addressee == agent or (not t.addressee and active == agent)]
        if claimed is None:
            return [t for t in addressed if t.delivery_state in HOOK_PICKUP]
        # A durable claim can already show up as uncertain. Its holder may finish it.
        return [t for t in addressed if t.speech() in claimed]

    def drain(self, agent: str | None, active: str | None, claimed: set[Speech] | None) -> list[Transcript]:
        picked = self.pickup(agent, active, claimed)
        if picked:
            delivered = set(picked)
            self._items = [t for t in self._items if t not in delivered]
        return picked
