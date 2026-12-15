import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRAIL = ROOT / "tests" / "fixtures" / "delivery" / "delivery.jsonl"
SENTINEL = "secret sentinel words"


@pytest.fixture(scope="module")
def report():
    spec = importlib.util.spec_from_file_location("delivery_report", ROOT / "tools" / "delivery_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_delivery_report_summarises_steps_outcomes_and_dates_across_rotated_files(report):
    summary = report.summarise(TRAIL)

    assert summary == {
        "files": 2,
        "records": 19,
        "unreadable_lines": 1,
        "skipped_with_text": 1,
        "first": 1000.0,
        "last": 2032.0,
        "steps": {
            "interpret": {"n": 3, "p50": 2.0, "p95": 3.0},
            "registry": {"n": 3, "p50": 4.0, "p95": 6.0},
            "places_usage": {"n": 1, "p50": 0.5, "p95": 0.5},
            "provider": {"n": 3, "p50": 10.0, "p95": 20.0},
            "register": {"n": 2, "p50": 1.0, "p95": 2.0},
            "events": {"n": 1, "p50": 0.5, "p95": 0.5},
            "listener": {"n": 1, "p50": 2.0, "p95": 2.0},
        },
        "unnamed_steps": 1,
        "hook_event": {"n": 3, "p50": 20.0, "p95": 30.0},
        "hook_answered": {"n": 3, "p50": 25.0, "p95": 40.0},
        # 1 and 8 waited, then a hook took them; 3 stays confirmed despite a late "sent".
        "outcomes": {"handed to a hook": 3, "confirmed": 1, "uncertain": 1, "unavailable": 1,
                     "accepted": 1, "cancelled": 1, "other": 1},
        "counted": 8,
        "uncertain_or_undelivered": 2,
        "unconfirmed": 1,
    }


def test_delivery_report_never_prints_a_string_from_the_trail(report, capsys):
    report.main([str(TRAIL)])

    captured = capsys.readouterr()
    printed = captured.out + captured.err
    assert "Uncertain or undelivered: 2 of 8 (25.0%)" in printed
    assert SENTINEL not in printed and "abc12345" not in printed and "provider not registered" not in printed
