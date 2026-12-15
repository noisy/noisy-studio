"""The footer asks for a microphone while there is none, and only then."""
import queue
from unittest.mock import Mock

import pytest

from noisy_studio.listener import daemon

from .replay import CONFIG, silence

QUIET = "no frame arrives"
SOUND = "a frame arrives"


def listen(replay, monkeypatch, steps, *, opens: bool) -> list[list[str]]:
    """Run the capture loop through `steps`; what needed attention before each."""
    seen, script = [], iter(steps)

    def open_input(listener, *_args, **_kwargs):
        replay.state = listener
        if not opens:
            return open_selected(listener, CONFIG, None)
        return Mock(), listener.input_device

    def next_frame(timeout):
        seen.append(replay.state.attention.codes({}, {}))
        step = next(script, None)
        replay.now += daemon.FRAME_WAIT_SECONDS * 64  # past every retry delay
        if step is None:
            raise KeyboardInterrupt
        if step is QUIET:
            raise queue.Empty
        return silence(1)[0], 0.0

    open_selected = daemon._open_selected_input_stream
    monkeypatch.setattr(daemon.sd, "InputStream", Mock(side_effect=daemon.sd.PortAudioError("no device")))
    monkeypatch.setattr(daemon, "_open_input_stream", open_input)
    monkeypatch.setattr(replay.frames, "get", next_frame)
    daemon.run(CONFIG)
    return seen


def test_no_microphone_is_open_from_the_start_until_sound_arrives(replay, monkeypatch):
    seen = listen(replay, monkeypatch, [QUIET, SOUND, SOUND], opens=False)

    assert seen == [["no_microphone"], ["no_microphone"], [], []]


@pytest.mark.parametrize(("steps", "expected"), [
    ([SOUND, QUIET, SOUND], [[], [], [], []]),  # one reopen cured it: nothing to say
    ([QUIET, QUIET, QUIET, SOUND], [[], [], ["microphone_stuck"], ["microphone_stuck"], []]),
])
def test_a_silent_microphone_is_named_only_when_reopening_does_not_help(replay, monkeypatch, steps, expected):
    assert listen(replay, monkeypatch, steps, opens=True) == expected
