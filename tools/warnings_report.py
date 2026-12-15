"""Summarise the warnings trail: how many of each kind a day, and what they said.

Usage: uv run --frozen python tools/warnings_report.py <config folder>/logs/warnings.jsonl [--days N] [--top N]

Reads that file and its rotated siblings (``warnings.jsonl.1`` and up), as
``src/noisy_studio/listener/warning_log.py`` writes them, and prints:

- a table of kinds by local day, for the last N days up to the newest
  record (7 unless given), most frequent first, with each kind's total;
- the most frequent details in those days: kind, module, what the record
  holds, how often, when last, and in which versions;
- the dates the trail covers.

A daily review starts here: a kind that is new or growing, then its details.
docs/warnings.md says what each field means.

The trail holds only constants from the app's own code. The script still
checks that: a record with a field the trail does not have, or a value that
does not look like one of its own, is counted and skipped, never printed.
Only the standard library is used, so no config folder is ever opened
except through the path you give.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

NAME = re.compile(r"[A-Za-z_][\w.]{0,63}", re.ASCII)
VERSION = re.compile(r"[\w.+-]{1,32}", re.ASCII)
# Prose of ours: letters, digits and the punctuation our messages use. No
# slash, no @ and no quotes, so no path, address or quotation fits.
SENTENCE = re.compile(r"[\w ,;:()`·-]{1,80}", re.ASCII)
# detail field -> what a value may look like; None is a whole number.
DETAIL_FIELDS = {
    "action": SENTENCE, "message": SENTENCE, "exception": NAME, "cause": NAME, "errno": NAME,
    "role": NAME, "from": NAME, "to": NAME, "failing": NAME, "http_status": None, "line": None,
}
FIELDS = {"t", "version", "kind", "source", "detail"}


def trail_files(path: Path) -> list[Path]:
    """The rotated siblings, oldest (highest number) first, then the file itself."""
    rotated = [p for p in path.parent.glob(path.name + ".*") if p.suffix[1:].isdigit()]
    rotated.sort(key=lambda p: int(p.suffix[1:]), reverse=True)
    return [*rotated, *([path] if path.exists() else [])]


def _is(pattern: re.Pattern | None, value: object) -> bool:
    if pattern is None:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _is_ours(record: dict) -> bool:
    detail = record.get("detail")
    if record.keys() != FIELDS or not isinstance(detail, dict) or not detail.keys() <= DETAIL_FIELDS.keys():
        return False
    values = [(DETAIL_FIELDS[field], item) for field, value in detail.items()
              for item in (value if field == "failing" and isinstance(value, list) else [value])]
    return (_is(NAME, record["kind"]) and _is(NAME, record["source"]) and _is(VERSION, record["version"])
            and all(_is(pattern, item) for pattern, item in values))


def read(files: list[Path]) -> tuple[list[dict], int, int]:
    """Records in trail order; unreadable lines; records that are not the trail's."""
    records, unreadable, foreign = [], 0, 0
    for file in files:
        with file.open(encoding="utf-8", errors="replace") as lines:
            for line in filter(str.strip, lines):
                try:
                    record = json.loads(line)
                    at = record["t"]
                    datetime.fromtimestamp(at)
                except (ValueError, TypeError, KeyError, OverflowError, OSError):
                    unreadable += 1
                    continue
                if isinstance(at, bool) or not math.isfinite(at) or not _is_ours(record):
                    foreign += 1
                else:
                    records.append(record)
    return records, unreadable, foreign


def _day(record: dict) -> date:
    return datetime.fromtimestamp(record["t"]).date()


def describe(record: dict) -> str:
    """A record's detail on one line, in a fixed order."""
    detail = record["detail"]
    said = [str(detail[field]) for field in ("action", "message") if field in detail]
    if "role" in detail:
        said.append(f"{detail['role']} card: {detail.get('from')} → {detail.get('to')}")
    if "failing" in detail:
        said.append("failing: " + ", ".join(detail["failing"]))
    if "http_status" in detail:
        said.append(f"HTTP {detail['http_status']}")
    if "exception" in detail:
        said.append(" ← ".join([detail["exception"], *([detail["cause"]] if "cause" in detail else [])]))
    if "errno" in detail:
        said.append(detail["errno"])
    if "line" in detail:
        said.append(f"line {detail['line']}")
    return " · ".join(said) or "(no detail)"


def summarise(path: Path, days: int = 7, top: int = 15) -> dict:
    files = trail_files(path)
    records, unreadable, foreign = read(files)
    last_day = max(map(_day, records), default=None)
    shown_days = [last_day - timedelta(days=back) for back in reversed(range(days))] if last_day else []
    recent = [record for record in records if _day(record) in shown_days]
    by_kind: dict[str, Counter] = defaultdict(Counter)
    details: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for record in recent:
        by_kind[record["kind"]][_day(record)] += 1
        details[record["kind"], record["source"], describe(record)].append(record)
    return {
        "files": len(files),
        "records": len(records),
        "unreadable_lines": unreadable,
        "not_the_trails": foreign,
        "first": min((record["t"] for record in records), default=None),
        "last": max((record["t"] for record in records), default=None),
        "days": [day.isoformat() for day in shown_days],
        "kinds": {kind: [counts[day] for day in shown_days]
                  for kind, counts in sorted(by_kind.items(), key=lambda item: (-item[1].total(), item[0]))},
        "details": [
            {"count": len(same), "kind": kind, "source": source, "said": said,
             "last": max(record["t"] for record in same), "versions": sorted({record["version"] for record in same})}
            for (kind, source, said), same in sorted(details.items(), key=lambda item: (-len(item[1]), item[0]))[:top]
        ],
        "more_details": max(0, len(details) - top),
    }


def render(summary: dict) -> str:
    out = [f"Warnings trail: {summary['files']} files, {summary['records']} records"
           f" (unreadable lines: {summary['unreadable_lines']};"
           f" skipped as not the trail's own: {summary['not_the_trails']})"]
    if summary["first"] is None:
        return "\n".join([*out, "No warnings."])
    first, last = (datetime.fromtimestamp(summary[key]) for key in ("first", "last"))
    out += [f"Covers {first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M} local time", ""]
    width = max(len("kind"), *map(len, summary["kinds"]))
    out.append(f"{'kind':<{width}}" + "".join(f"{day[5:]:>7}" for day in summary["days"]) + f"{'total':>8}")
    for kind, counts in summary["kinds"].items():
        out.append(f"{kind:<{width}}" + "".join(f"{count or '·':>7}" for count in counts) + f"{sum(counts):>8}")
    out += ["", "Most frequent in these days:"]
    for same in summary["details"]:
        seen = datetime.fromtimestamp(same["last"])
        out += [f"{same['count']:>5} × {same['kind']} in {same['source']}: {same['said']}",
                f"        last {seen:%Y-%m-%d %H:%M}, {', '.join(same['versions'])}"]
    if summary["more_details"]:
        out.append(f"      and {summary['more_details']} more (--top)")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="a warnings.jsonl file; its rotated siblings are read too")
    parser.add_argument("--days", type=int, default=7, help="how many days to show, up to the newest record (default 7)")
    parser.add_argument("--top", type=int, default=15, help="how many details to list (default 15)")
    args = parser.parse_args(argv)
    if args.days < 1 or args.top < 1:
        parser.error("--days and --top must be at least 1")
    if not trail_files(args.path):
        print(f"No warnings trail at {args.path}", file=sys.stderr)
        return 1
    print(render(summarise(args.path, args.days, args.top)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
