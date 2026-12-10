"""The live speaker never leaves an orphaned PortAudio stream behind."""

import pytest

from noisy_studio.listener.live_speaker import LiveSpeaker


class FakeStream:
    def __init__(self, fail_start=False):
        self.fail_start = fail_start
        self.calls = []

    def start(self):
        self.calls.append("start")
        if self.fail_start:
            raise RuntimeError("Error starting stream: Internal PortAudio error [PaErrorCode -9986]")

    def stop(self, ignore_errors=True):
        self.calls.append("stop")

    def close(self, ignore_errors=True):
        self.calls.append("close")


def test_a_stream_that_fails_to_start_is_closed_before_the_error_goes_up():
    stream = FakeStream(fail_start=True)

    with pytest.raises(RuntimeError):
        LiveSpeaker(24_000, open_stream=lambda _rate, _callback, _device: stream, find_output=lambda: None)

    assert stream.calls == ["start", "close"]


class Clock:
    def __init__(self):
        self.now = 10.0

    def __call__(self):
        return self.now


class Flags:
    def __init__(self, underflow):
        self.output_underflow = underflow


def test_a_reply_starts_playing_once_enough_has_arrived_or_the_first_chunk_waited_long_enough():
    clock = Clock()
    speaker = LiveSpeaker(24_000, open_stream=lambda _rate, _callback, _device: FakeStream(), clock=clock, find_output=lambda: None)
    out = bytearray(480)

    speaker.play(b"\x01\x00" * 1_000)  # 42 ms: less than the 120 ms to start with
    speaker._fill(out, 240, None, None)
    held = speaker.played_bytes
    clock.now += 0.2  # ...but it has waited past 150 ms
    speaker._fill(out, 240, None, None)

    assert (held, speaker.played_bytes, bytes(out[:2])) == (0, 480, b"\x01\x00")


def test_closing_stops_and_closes_its_stream_counts_what_played_and_the_late_callbacks():
    stream = FakeStream()
    speaker = LiveSpeaker(24_000, open_stream=lambda _rate, _callback, _device: stream, find_output=lambda: None)
    speaker.play(b"\x01\x00" * 4_000)  # 167 ms: enough to start at once
    out = bytearray(120)

    speaker._fill(out, 60, None, Flags(underflow=True))  # what CoreAudio asks for: 60 samples, late
    speaker.close()

    assert (speaker.played_bytes, speaker.busy, speaker.underflows, stream.calls) == (
        120, True, 1, ["start", "stop", "close"])


class Outputs:
    """The Mac's default output as PortAudio indexes it, changed by the test."""

    def __init__(self, device):
        self.device = device
        self.opened = []  # (device, stream, callback) per stream the speaker opened

    def find(self):
        return self.device

    def open(self, _rate, callback, device):
        stream = FakeStream()
        self.opened.append((device, stream, callback))
        return stream


def follow_after(speaker, clock, outputs, device):
    outputs.device = device
    clock.now += 1.0
    return speaker.follow_default_output()


def test_it_plays_on_the_macs_current_default_output():
    outputs = Outputs(device=7)

    LiveSpeaker(24_000, open_stream=outputs.open, find_output=outputs.find)

    assert [device for device, _stream, _callback in outputs.opened] == [7]


def test_it_moves_to_a_new_default_output_with_what_is_queued_and_the_old_stream_falls_silent():
    clock, outputs = Clock(), Outputs(device=7)
    speaker = LiveSpeaker(24_000, open_stream=outputs.open, clock=clock, find_output=outputs.find)
    speaker.play(b"\x01\x00" * 4_000)  # more than the 120 ms it waits for before playing

    moved = follow_after(speaker, clock, outputs, device=11)
    (_, old_stream, old_fill), (device, new_stream, new_fill) = outputs.opened
    old_out, new_out = bytearray(480), bytearray(480)
    old_fill(old_out, 240, None, None)
    new_fill(new_out, 240, None, None)

    assert (moved, device, old_stream.calls, new_stream.calls, bytes(old_out[:2]), bytes(new_out[:2])) == (
        True, 11, ["start", "stop", "close"], ["start"], b"\x00\x00", b"\x01\x00")


def test_it_stays_on_its_output_when_the_default_is_unchanged_or_unknown_and_checks_once_a_second():
    clock, outputs = Clock(), Outputs(device=7)
    speaker = LiveSpeaker(24_000, open_stream=outputs.open, clock=clock, find_output=outputs.find)

    results = [follow_after(speaker, clock, outputs, device=7), follow_after(speaker, clock, outputs, device=None)]
    outputs.device = 11
    results.append(speaker.follow_default_output())  # less than a second since the last check

    assert (results, len(outputs.opened)) == ([False, False, False], 1)


def test_a_new_output_that_will_not_start_leaves_the_old_one_playing():
    clock, outputs = Clock(), Outputs(device=7)
    speaker = LiveSpeaker(24_000, open_stream=outputs.open, clock=clock, find_output=outputs.find)
    old_stream = outputs.opened[0][1]

    def failing_open(_rate, _callback, _device):
        return FakeStream(fail_start=True)

    speaker._open_stream = failing_open
    with pytest.raises(RuntimeError):
        follow_after(speaker, clock, outputs, device=11)
    speaker.play(b"\x01\x00" * 4_000)
    out = bytearray(480)
    outputs.opened[0][2](out, 240, None, None)

    assert (old_stream.calls, bytes(out[:2])) == (["start"], b"\x01\x00")
