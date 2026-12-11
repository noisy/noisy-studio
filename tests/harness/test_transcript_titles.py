import json

from noisy_studio.harness.claude_hooks import transcript_titles
from noisy_studio.harness.claude_hooks.transcript_titles import TranscriptTitles


def _line(row: dict) -> str:
    return json.dumps(row) + "\n"


def test_the_title_follows_the_transcript_reading_only_what_was_appended(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text(_line({"type": "summary", "summary": "Voice fixes"}) + _line({"type": "user", "message": "hi"}))
    titles = TranscriptTitles()
    first = titles.title(str(path))
    with path.open("a") as log:
        log.write(_line({"type": "custom-title", "customTitle": "noisy-studio main"}))
    second = titles.title(str(path))

    assert (first, second, titles._progress[str(path)].offset) == ("Voice fixes", "noisy-studio main", path.stat().st_size)


def test_a_half_written_line_waits_for_its_end(tmp_path):
    path = tmp_path / "session.jsonl"
    half = _line({"type": "custom-title", "customTitle": "renamed"})
    path.write_text(half[:20])
    titles = TranscriptTitles()
    before = titles.title(str(path))
    path.write_text(half)

    assert (before, titles.title(str(path))) == ("", "renamed")


def test_a_rewritten_transcript_is_read_again_from_the_start(tmp_path):
    path = tmp_path / "session.jsonl"
    path.write_text(_line({"type": "summary", "summary": "Long old session"}) * 3)
    titles = TranscriptTitles()
    titles.title(str(path))
    path.write_text(_line({"type": "summary", "summary": "Fresh"}))

    assert titles.title(str(path)) == "Fresh"


def test_a_big_transcript_is_first_read_in_the_background(tmp_path, monkeypatch):
    # No hook may wait on a first read of a huge transcript: the title is
    # simply not known until the background read has finished.
    monkeypatch.setattr(transcript_titles, "BACKGROUND_FROM_BYTES", 10)
    path = tmp_path / "session.jsonl"
    path.write_text(_line({"type": "summary", "summary": "Big session"}))
    started = []
    titles = TranscriptTitles(start=started.append)
    during = titles.title(str(path))
    started[0]()  # the background read runs

    assert (during, titles.title(str(path))) == ("", "Big session")


def test_a_missing_transcript_has_no_title(tmp_path):
    assert TranscriptTitles().title(str(tmp_path / "gone.jsonl")) == ""
