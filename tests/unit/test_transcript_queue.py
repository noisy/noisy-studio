import pytest

from noisy_studio.listener.transcript_queue import Transcript, TranscriptQueue


@pytest.mark.parametrize("state, sendable, pickup", [
    ("queued", True, True),
    ("unavailable", True, True),
    ("rejected", False, True),
    ("uncertain", False, False),
    ("unknown", False, False),
    ("accepted", False, False),
    ("sent", False, False),
])
def test_eligibility_by_operation(state, sendable, pickup):
    queue = TranscriptQueue()
    item = Transcript("hello", 1, 1, "a1", state)
    queue.append(item)
    assert bool(queue.cancellable(1)) is pickup
    assert bool(queue.pickup("a1", "a2")) is pickup
    assert bool(queue.pending_send("a1")) is sendable
    assert queue.sendable_count() == int(sendable)
    assert queue.reserve(item.speech()) is sendable


def test_a_reservation_beats_an_in_flight_cancellation():
    queue = TranscriptQueue()
    item = Transcript("hello", 1, 1, "a1")
    queue.append(item)
    approved = queue.cancellable(1)
    assert queue.reserve(item.speech())
    assert not queue.finish_cancel(approved)
    assert not queue.reserve(item.speech())
    assert queue.snapshot()[0].delivery_state == "uncertain"


def test_recovery_and_receipts_distinguish_legacy_ids_by_time_and_conversation():
    queue = TranscriptQueue()
    target = Transcript("one", 1, 0, "a1")
    later = Transcript("two", 2, 0, "a1")
    other = Transcript("three", 1, 0, "a2")
    for item in (target, later, other, target):
        queue.restore(item.speech(), "queued")
    queue.record(target.speech(), "accepted")
    assert queue.pending_send("a1") == [later.speech()]
    queue.record(target.speech(), "confirmed")
    assert queue.snapshot() == (later, other)


def test_claimed_pickup_can_finish_after_claim_but_cannot_widen_its_batch():
    queue = TranscriptQueue()
    first = Transcript("one", 1, 1)
    second = Transcript("two", 2, 2, "a1")
    queue.append(first)
    assert not queue.pickup("a1", "a2")
    claimed = {t.speech() for t in queue.pickup("a1", "a1")}
    queue.record(first.speech(), "uncertain")
    queue.append(second)
    assert queue.drain("a1", "a1", claimed)[0].speech() == first.speech()
    assert queue.snapshot() == (second,)


@pytest.mark.parametrize("agent, active, taken", [
    ("a1", "a1", ["for a1", "unstamped"]),
    ("a1", "a2", ["for a1"]),
    (None, "a2", ["for a1", "for a2", "unstamped"]),  # the legacy unnamed poll takes all
], ids=["unstamped follows the active tab", "unstamped stays for another active tab", "unnamed poll"])
def test_a_claimed_pickup_takes_only_speech_addressed_to_the_poller(agent, active, taken):
    queue = TranscriptQueue()
    items = [Transcript("for a1", 1, 1, "a1"), Transcript("for a2", 2, 2, "a2"), Transcript("unstamped", 3, 3)]
    for item in items:
        queue.append(item)
    claimed = {item.speech() for item in items}  # a claim naming another conversation's speech

    picked = queue.drain(agent, active, claimed)

    assert ([t.text for t in picked], [t.text for t in queue.snapshot()]) == (
        taken, [item.text for item in items if item.text not in taken])
