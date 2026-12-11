#!/usr/bin/env python3
"""The hook's half of the delivery trail (the daemon keeps the other half
in <config>/logs/delivery.jsonl).

2026-12-11: a message the daemon handed to a hook never reached the agent,
and nothing showed whether the hook ran, was cut off by its timeout, or
printed. Each step is appended as one JSON line the moment it happens, so a
hook killed mid-way still leaves the steps it reached. Ids and timings
only, never the words. Every failure is swallowed: diagnosis must never
block a tool call or a turn. Stdlib only.
"""

from __future__ import annotations

import json
import os
import time

MAX_BYTES = 2_000_000
SHORT_ID = 8
_started = time.monotonic()
_context: dict = {}


def _path() -> str:
    override = os.environ.get("NOISY_STUDIO_HOOK_LOG")
    if override:
        return override
    port = os.environ.get("NOISY_STUDIO_LISTENER_PORT", "8765")
    folder = os.path.join(os.path.expanduser("~"), "Library", "Logs", "Noisy Studio")
    return os.path.join(folder, f"hooks-{port}.jsonl")


def begin(payload: dict) -> None:
    _context.update(
        pid=os.getpid(),
        event=str(payload.get("hook_event_name") or ""),
        tool=str(payload.get("tool_name") or "")[-24:],
        session=str(payload.get("session_id") or "")[:SHORT_ID],
    )
    note("start")


def note(step: str, **fields: object) -> None:
    try:
        path = _path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
            os.replace(path, path + ".1")
        line = {"t": round(time.time(), 3), "ms": round((time.monotonic() - _started) * 1000), "step": step, **_context, **fields}
        with open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    except Exception:  # noqa: BLE001 - never let diagnosis break delivery
        pass
