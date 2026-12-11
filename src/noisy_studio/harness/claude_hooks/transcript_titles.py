"""A session's title from its transcript, without rereading the transcript.

Every Claude hook event asks for the title (a /rename customTitle, else
Claude Code's own summary). It used to read the whole transcript each
time: 2026-12-11 a 90 MB session spent a median ~390 ms (up to ~870 ms) of
each hook event on that, the hooks gave up on the daemon after their one
second, and a message the daemon had already handed out was lost.
Now each transcript is read once and then only from where reading stopped;
a big one is read the first time in the background, so no hook waits on
it - the title is simply not known yet.
"""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from dataclasses import dataclass

# A first read above this runs in the background (a 90 MB transcript took
# ~400 ms); below it, it is quick enough to do in line.
BACKGROUND_FROM_BYTES = 4_000_000


@dataclass
class _Progress:
    offset: int = 0
    custom: str = ""
    summary: str = ""
    scanning: bool = False


class TranscriptTitles:
    def __init__(self, start: Callable[[Callable[[], None]], object] | None = None) -> None:
        self._start = start or (lambda work: threading.Thread(target=work, daemon=True).start())
        self._progress: dict[str, _Progress] = {}
        self._lock = threading.Lock()

    def title(self, path: str) -> str:
        """The latest title, reading only what was appended since last time."""
        try:
            size = os.path.getsize(path)
        except OSError:
            return ""
        with self._lock:
            progress = self._progress.setdefault(path, _Progress())
            if size < progress.offset:  # rewritten or replaced: start over
                self._progress[path] = progress = _Progress()
            first_big_read = progress.offset == 0 and size >= BACKGROUND_FROM_BYTES
            if progress.scanning:
                return progress.custom or progress.summary
            if first_big_read:
                progress.scanning = True
        if first_big_read:
            self._start(lambda: self._read(path, background=True))
            return ""
        self._read(path)
        with self._lock:
            return progress.custom or progress.summary

    def _read(self, path: str, background: bool = False) -> None:
        with self._lock:
            progress = self._progress[path]
            offset = progress.offset
        custom, summary, consumed = "", "", 0
        try:
            with open(path, "rb") as handle:
                handle.seek(offset)
                data = handle.read()
            end = data.rfind(b"\n") + 1  # a half-written last line waits for its end
            for raw in data[:end].splitlines():
                line = raw.decode("utf-8", errors="replace")
                if '"customTitle"' in line or '"session-title"' in line:
                    row = _row(line)
                    custom = str(row.get("customTitle") or row.get("title") or custom)
                elif '"type": "summary"' in line or '"type":"summary"' in line:
                    row = _row(line)
                    if row.get("type") == "summary" and row.get("summary"):
                        summary = str(row["summary"])
            consumed = end
        except OSError:
            pass
        with self._lock:
            progress.offset = offset + consumed
            progress.custom = custom or progress.custom
            progress.summary = summary or progress.summary
            if background:
                progress.scanning = False


def _row(line: str) -> dict:
    try:
        row = json.loads(line)
    except ValueError:
        return {}
    return row if isinstance(row, dict) else {}
