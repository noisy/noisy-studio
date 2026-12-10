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
        LiveSpeaker(24_000, open_stream=lambda _rate, _callback: stream)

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
    speaker = LiveSpeaker(24_000, open_stream=lambda _rate, _callback: FakeStream(), clock=clock)
    out = bytearray(480)

    speaker.play(b"\x01\x00" * 1_000)  # 42 ms: less than the 120 ms to start with
    speaker._fill(out, 240, None, None)
    held = speaker.played_bytes
    clock.now += 0.2  # ...but it has waited past 150 ms
    speaker._fill(out, 240, None, None)

    assert (held, speaker.played_bytes, bytes(out[:2])) == (0, 480, b"\x01\x00")


def test_closing_stops_and_closes_its_stream_counts_what_played_and_the_late_callbacks():
    stream = FakeStream()
    speaker = LiveSpeaker(24_000, open_stream=lambda _rate, _callback: stream)
    speaker.play(b"\x01\x00" * 4_000)  # 167 ms: enough to start at once
    out = bytearray(120)

    speaker._fill(out, 60, None, Flags(underflow=True))  # what CoreAudio asks for: 60 samples, late
    speaker.close()

    assert (speaker.played_bytes, speaker.busy, speaker.underflows, stream.calls) == (
        120, True, 1, ["start", "stop", "close"])
