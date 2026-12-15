"""Summarise a delivery trail: hook step times and how hand-offs of speech ended.

Usage: uv run --frozen python tools/delivery_report.py <config folder>/logs/delivery.jsonl

Reads that file and its rotated siblings (``delivery.jsonl.1`` and up, as
``harness/delivery_log.py`` rotates them), oldest first, and prints:

- p50 and p95 of each hook step (the ``clock.lap`` steps in
  ``harness/hook_gateway.py``) and of the whole hook event, both inside the
  gateway (``hook_event.ms``) and from arrival to answer
  (``hook_event_answered.ms``);
- how each utterance ended, and the share that ended uncertain or
  undelivered;
- the dates the trail covers.

An utterance ends with its last ``provider_receipt`` or ``drain_handout``.
A hand-out to a hook is a delivery. Once confirmed or handed out it stays
delivered, as in ``ListenerState.record_delivery``: an acknowledgement can
beat the end of the socket write. Uncertain means ``uncertain`` or
``unknown``; undelivered means ``rejected``, ``unavailable`` or still
``queued`` when the trail ends. ``sent`` and ``accepted`` that never got
confirmed are shown separately, and ``cancelled`` (by you) is not counted.
The share covers only utterances the trail mentions: one that never
reached a hand-off writes nothing to it. Utterance ids continue across
restarts, so they are unique unless the history was wiped.

The trail should hold only ids and milliseconds. The script still never
prints a string it read: not ids, details, reasons or tool names. Step
names are shown only if they look like the code's own; a record with a
field that could carry words (such as ``text``) is counted and skipped.
Only the standard library is used, so no config folder is ever opened
except through the path you give.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

STEP_ORDER = ("interpret", "registry", "places_usage", "provider", "register", "events", "listener")
STEP_NAME = re.compile(r"^[a-z][a-z_]{0,31}$")
TEXT_FIELDS = frozenset({"text", "transcript", "transcripts", "words", "prompt", "message", "messages", "content"})
DELIVERED = ("handed to a hook", "confirmed")
UNCONFIRMED = ("sent", "accepted")
UNCERTAIN = ("uncertain", "unknown")
UNDELIVERED = ("rejected", "unavailable", "queued")
CANCELLED = "cancelled"
STATES = frozenset({*DELIVERED, *UNCONFIRMED, *UNCERTAIN, *UNDELIVERED, CANCELLED})


def trail_files(path: Path) -> list[Path]:
    """The rotated siblings, oldest (highest number) first, then the file itself."""
    rotated = [p for p in path.parent.glob(path.name + ".*") if p.suffix[1:].isdigit()]
    rotated.sort(key=lambda p: int(p.suffix[1:]), reverse=True)
    return [*rotated, *([path] if path.exists() else [])]


def percentiles(values: list[float]) -> dict:
    """Nearest-rank p50 and p95."""
    ordered = sorted(values)
    rank = lambda q: ordered[max(0, math.ceil(q * len(ordered)) - 1)]  # noqa: E731
    return {"n": len(ordered), "p50": rank(0.50), "p95": rank(0.95)}


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def _utterance_id(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def read(files: list[Path]) -> tuple[list[dict], int, int]:
    """Records in trail order; unreadable lines; records skipped for carrying words."""
    records, unreadable, with_text = [], 0, 0
    for file in files:
        with file.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    unreadable += 1
                    continue
                if not isinstance(record, dict) or not _number(record.get("t")):
                    unreadable += 1
                elif TEXT_FIELDS & record.keys():
                    with_text += 1
                else:
                    records.append(record)
    return records, unreadable, with_text


def summarise(path: Path) -> dict:
    files = trail_files(path)
    records, unreadable, with_text = read(files)
    steps: dict[str, list[float]] = {}
    unnamed_steps = 0
    gateway, answered = [], []
    outcome: dict[int, str] = {}
    for record in sorted(records, key=lambda r: r["t"]):  # stable: equal times keep trail order
        kind = record.get("kind")
        if kind == "hook_event":
            if _number(record.get("ms")):
                gateway.append(record["ms"])
            laps = record.get("laps")
            for name, ms in (laps.items() if isinstance(laps, dict) else ()):
                if STEP_NAME.match(name) and _number(ms):
                    steps.setdefault(name, []).append(ms)
                else:
                    unnamed_steps += 1
        elif kind == "hook_event_answered" and _number(record.get("ms")):
            answered.append(record["ms"])
        elif kind == "provider_receipt" and _utterance_id(record.get("utterance")):
            state = record.get("state")
            ended = state if isinstance(state, str) and state in STATES - {"handed to a hook"} else "other"
            if outcome.get(record["utterance"]) not in DELIVERED:
                outcome[record["utterance"]] = ended
        elif kind == "drain_handout" and isinstance(record.get("utterances"), list):
            for utterance in filter(_utterance_id, record["utterances"]):
                outcome[utterance] = "handed to a hook"
    ended = Counter(outcome.values())
    counted = sum(n for state, n in ended.items() if state != CANCELLED)
    return {
        "files": len(files),
        "records": len(records),
        "unreadable_lines": unreadable,
        "skipped_with_text": with_text,
        "first": min((r["t"] for r in records), default=None),
        "last": max((r["t"] for r in records), default=None),
        "steps": {name: percentiles(values) for name, values in steps.items()},
        "unnamed_steps": unnamed_steps,
        "hook_event": percentiles(gateway) if gateway else None,
        "hook_answered": percentiles(answered) if answered else None,
        "outcomes": dict(ended),
        "counted": counted,
        "uncertain_or_undelivered": sum(ended[s] for s in (*UNCERTAIN, *UNDELIVERED)),
        "unconfirmed": sum(ended[s] for s in UNCONFIRMED),
    }


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.1f}%)" if whole else f"{part} of 0"


def render(summary: dict) -> str:
    out = [f"Delivery trail: {summary['files']} files, {summary['records']} records"
           f" (unreadable lines: {summary['unreadable_lines']};"
           f" records skipped for a text field: {summary['skipped_with_text']})"]
    if summary["first"] is None:
        return "\n".join([*out, "No records."])
    first, last = (datetime.fromtimestamp(summary[k]) for k in ("first", "last"))
    days = (summary["last"] - summary["first"]) / 86400
    out += [f"Covers {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} local time ({days:.1f} days)", ""]
    row = lambda label, p: f"  {label:<18}{p['n']:>7}{p['p50']:>9.1f}{p['p95']:>9.1f}"  # noqa: E731
    out.append(f"{'Hook steps, ms':<20}{'n':>7}{'p50':>9}{'p95':>9}")
    names = [n for n in STEP_ORDER if n in summary["steps"]] + sorted(set(summary["steps"]) - set(STEP_ORDER))
    out += [row(name, summary["steps"][name]) for name in names]
    if summary["unnamed_steps"]:
        out.append(f"  (step times with an unexpected name or value, not shown: {summary['unnamed_steps']})")
    out.append("Whole hook event, ms")
    for label, key in (("in the gateway", "hook_event"), ("arrival to answer", "hook_answered")):
        if summary[key]:
            out.append(row(label, summary[key]))
    outcomes = summary["outcomes"]
    out += ["", f"Utterances: {sum(outcomes.values())}"
                f" ({outcomes.get(CANCELLED, 0)} cancelled by you, not counted below)"]
    for state in (*DELIVERED, *UNCONFIRMED, *UNCERTAIN, *UNDELIVERED, "other"):
        if outcomes.get(state):
            out.append(f"  {state:<18}{outcomes[state]:>7}")
    out += [f"Uncertain or undelivered: {_share(summary['uncertain_or_undelivered'], summary['counted'])}",
            "  with sent or accepted never confirmed: "
            + _share(summary["uncertain_or_undelivered"] + summary["unconfirmed"], summary["counted"]),
            "  (uncertain: uncertain, unknown; undelivered: rejected, unavailable, still queued;"
            " only utterances the trail mentions)"]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="a delivery.jsonl file; its rotated siblings are read too")
    path = parser.parse_args(argv).path
    if not trail_files(path):
        print(f"No delivery trail at {path}", file=sys.stderr)
        return 1
    print(render(summarise(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
