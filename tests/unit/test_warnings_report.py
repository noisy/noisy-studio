import importlib.util
import json
from pathlib import Path

import pytest

from noisy_studio.listener import warning_log

ROOT = Path(__file__).resolve().parents[2]
TRAIL = ROOT / "tests" / "fixtures" / "warnings" / "warnings.jsonl"
SENTINEL = "sentinel"


@pytest.fixture(scope="module")
def report():
    spec = importlib.util.spec_from_file_location("warnings_report", ROOT / "tools" / "warnings_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_report_counts_each_kind_per_day_across_rotated_files(report):
    summary = report.summarise(TRAIL, days=3)

    assert {key: summary[key] for key in ("files", "records", "unreadable_lines", "not_the_trails", "days", "kinds")} == {
        "files": 2,
        "records": 11,
        "unreadable_lines": 2,
        "not_the_trails": 3,
        "days": ["2026-12-12", "2026-12-13", "2026-12-14"],
        "kinds": {
            "stt_error": [1, 0, 3],
            "command_error": [0, 0, 1],
            "credentials_check": [0, 0, 1],
            "machine_violation": [0, 0, 1],
            "settings_error": [0, 0, 1],
            "unhandled_exception": [0, 0, 1],
            "unlisted_warning": [0, 0, 1],
        },
    }


def test_the_report_groups_equal_details_and_says_what_each_was(report):
    summary = report.summarise(TRAIL, days=3, top=8)

    assert [(same["count"], same["kind"], same["said"]) for same in summary["details"]] == [
        (3, "stt_error", "Grok STT request failed · HTTP 503 · GrokSTTError"),
        (1, "command_error", "Replay · No confirmation from the voice service"),
        (1, "credentials_check", "failing: tts_batch, voices"),
        (1, "machine_violation", "user card: delivered → recording"),
        (1, "settings_error", "Could not save preferences · OSError · ENOSPC"),
        (1, "stt_error", "Cannot open streaming STT session · GrokStreamError ← TimeoutError"),
        (1, "unhandled_exception", "IndexError · line 183"),
        (1, "unlisted_warning", "(no detail)"),
    ]
    assert (summary["details"][0]["versions"], summary["more_details"]) == (["3.0.0-beta.2", "3.0.0-beta.3"], 0)


def test_the_report_never_prints_what_is_not_the_trails_own(report, capsys):
    status = report.main([str(TRAIL), "--days", "30"])

    printed = "".join(capsys.readouterr())
    assert (status, "stt_error" in printed, SENTINEL in printed) == (0, True, False)


def test_a_missing_trail_is_said_so(report, tmp_path, capsys):
    status = report.main([str(tmp_path / "warnings.jsonl")])

    assert (status, capsys.readouterr().err.startswith("No warnings trail at")) == (1, True)


def test_the_report_accepts_everything_the_trail_can_write(report):
    texts = [
        *warning_log.MESSAGES, *warning_log.PHRASES, "failing: tts_batch, voices", "HTTP 503",
        *(f"{action} · No confirmation from the voice service" for action in warning_log.ACTIONS),
        '#7 user: "delivered to Claude" → "recording…"', "",
    ]
    error = OSError(28, "No space left")
    error.__cause__ = TimeoutError()
    records = [
        {"t": 1.0, "version": "3.0.0-beta.3", "kind": kind, "source": "listener.capture",
         "detail": json.loads(json.dumps(warning_log.sanitise(kind, text, error)))}
        for kind in (*warning_log.KINDS, warning_log.UNKNOWN_KIND) for text in texts
    ]

    assert [record for record in records if not report._is_ours(record)] == []
