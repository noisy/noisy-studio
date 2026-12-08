"""Assembling one utterance's text from the live STT server's segments.

The message shapes mirror a captured session: interim guesses per chunk,
a final per chunk that may move the guessed start, and a turn final that
spans the turn's chunks. Text here is synthetic.
"""

import json

import pytest

from noisy_studio.listener import stt_stream
from noisy_studio.listener.stt_stream import Transcript


def interim(start, duration, text):
    return {"type": "transcript.partial", "start": start, "duration": duration,
            "text": text, "is_final": False, "speech_final": False}


def chunk_final(start, duration, text):
    return {"type": "transcript.partial", "start": start, "duration": duration,
            "text": text, "is_final": True, "speech_final": False}


def turn_final(start, duration, text):
    return {"type": "transcript.partial", "start": start, "duration": duration,
            "text": text, "is_final": True, "speech_final": True}


# The final of the second chunk lands 0.1 s before its guess (6.6 -> 6.5)
# with a corrected word - the shape that used to repeat the sentence.
MOVED_FINAL_TURN = [
    chunk_final(0.0, 4.0, "Opening line."),
    turn_final(0.0, 4.5, "Opening line."),
    interim(4.5, 3.0, "Then we should"),
    chunk_final(4.5, 2.0, "Then we should,"),
    interim(6.6, 1.0, "move the whole thing to Cloud Scrapper?"),
    chunk_final(6.5, 2.0, "move the whole thing to Cloud Scrapers?"),
    turn_final(4.5, 4.0, "Then we should, move the whole thing to Cloud Scrapers?"),
]


def assembled(messages):
    transcript = Transcript()
    for message in messages:
        transcript.apply(message["start"], message["duration"], message["text"],
                         message["is_final"])
    return transcript.text()


def test_a_final_that_moves_its_guess_replaces_it_instead_of_repeating_it():
    assert assembled(MOVED_FINAL_TURN) == (
        "Opening line. Then we should, move the whole thing to Cloud Scrapers?"
    )


def test_the_chunk_final_already_drops_the_stale_guess_before_the_turn_closes():
    assert assembled(MOVED_FINAL_TURN[:-1]) == (
        "Opening line. Then we should, move the whole thing to Cloud Scrapers?"
    )


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        pytest.param(
            [chunk_final(0.0, 2.0, "Settled part."), interim(2.0, 1.0, "and the tail")],
            "Settled part. and the tail",
            id="stream ends on an unsettled guess",
        ),
        pytest.param(
            [chunk_final(0.0, 2.0, "Kept."), chunk_final(2.0, 1.2, "")],
            "Kept.",
            id="an empty final erases nothing before it",
        ),
        pytest.param(
            [chunk_final(16.55, 2.224, "Left."), chunk_final(18.774, 5.436, "Right.")],
            "Left. Right.",
            id="chunks that touch exactly both stay",
        ),
    ],
)
def test_nothing_said_is_lost(messages, expected):
    assert assembled(messages) == expected


class FakeSocket:
    def __init__(self, messages):
        self._messages = [json.dumps(message) for message in messages]

    def __iter__(self):
        return iter(self._messages)

    def send(self, _data):
        pass

    def close(self):
        pass


@pytest.fixture
def stream_replying(monkeypatch):
    def open_session(messages):
        monkeypatch.setattr(stt_stream.tts, "_api_key", lambda: "test")
        monkeypatch.setattr(stt_stream, "connect", lambda *a, **kw: FakeSocket(messages))
        return stt_stream.StreamingSession(16_000, "pl", lambda text: None)

    return open_session


def test_a_live_session_returns_the_turn_once(stream_replying):
    session = stream_replying([*MOVED_FINAL_TURN, {"type": "transcript.done"}])
    assert session.finish() == (
        "Opening line. Then we should, move the whole thing to Cloud Scrapers?"
    )


def test_a_longer_closing_transcript_wins(stream_replying):
    session = stream_replying([
        chunk_final(0.0, 2.0, "Short."),
        {"type": "transcript.done", "text": "Short. And the rest the server kept."},
    ])
    assert session.finish() == "Short. And the rest the server kept."
