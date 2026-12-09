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


def test_closing_stops_and_closes_its_stream_and_counts_what_played():
    stream = FakeStream()
    speaker = LiveSpeaker(24_000, open_stream=lambda _rate, _callback: stream)
    speaker.play(b"\x01\x00" * 100)
    out = bytearray(120)

    speaker._fill(out, 60, None, None)  # what CoreAudio asks for: 60 samples
    speaker.close()

    assert (speaker.played_bytes, speaker.busy, stream.calls) == (120, True, ["start", "stop", "close"])
