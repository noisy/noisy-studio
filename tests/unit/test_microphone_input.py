import threading

import pytest

from noisy_studio.listener.audio_guard import AudioCallGuard
from noisy_studio.listener.microphone_input import MicrophoneInput, OpenedInput


class SlowMicrophone:
    """Every open outlasts the deadline until `let_open` is called."""

    def __init__(self):
        self.opened: list[str] = []
        self.closed: list[str] = []
        self._ready = threading.Event()
        self.input = MicrophoneInput(
            AudioCallGuard(lambda _m: None, timeout=0.02), lambda _m: None, self._open, self.closed.append,
        )

    def _open(self, wanted: str) -> OpenedInput:
        assert self._ready.wait(10)
        stream = f"stream {len(self.opened) + 1}"
        self.opened.append(stream)
        return OpenedInput(stream, wanted, wanted, wanted)

    def let_open(self):
        self._ready.set()
        for worker in threading.enumerate():
            if worker.name.startswith("audio-call"):
                worker.join(10)


@pytest.fixture
def slow():
    slow = SlowMicrophone()
    yield slow
    slow.let_open()


def test_a_late_stream_is_closed_when_another_one_is_already_in_use(slow):
    assert not slow.input.open("Headset")
    active = slow.input.current = OpenedInput("active", "Headset", "Headset", "Headset")
    slow.let_open()

    assert not slow.input.adopt_late("Headset")
    assert (slow.input.current, slow.closed) == (active, ["stream 1"])


def test_opening_again_takes_the_stream_that_came_late_instead_of_a_second_one(slow):
    assert not slow.input.open("Headset")
    assert not slow.input.open("Headset")  # still pending: nothing new starts
    slow.let_open()

    assert slow.input.open("Headset")
    assert (slow.input.current.stream, slow.opened, slow.closed) == ("stream 1", ["stream 1"], [])


def test_a_late_stream_still_waiting_for_its_owner_is_handed_over_at_the_end(slow):
    slow.input.open("Headset")
    slow.let_open()

    assert (slow.input.retire(), slow.closed) == (["stream 1"], [])


def test_a_stream_that_arrives_after_the_end_is_closed_by_its_opener(slow):
    slow.input.open("Headset")
    assert slow.input.retire() == []
    slow.let_open()

    assert (slow.opened, slow.closed) == (["stream 1"], ["stream 1"])
