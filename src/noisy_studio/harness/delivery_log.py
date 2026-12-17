"""A trail of every hand-off of your speech to an agent, for diagnosis.

2026-12-11: a message the daemon marked delivered never reached its agent,
and speech said while the agent was idle waited unpicked - and nothing in
the logs said which hook, path or provider was involved. Each record is one
JSON line in <config>/logs/delivery.jsonl: event kind, short conversation
and session ids, utterance ids, the path taken. Never the words themselves.
Writing it must never disturb delivery: every failure is swallowed.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

from noisy_studio.trail_file import open_trail

MAX_BYTES = 2_000_000
BACKUPS = 3
SHORT_ID = 8

_logger: logging.Logger | None = None
_retelling = threading.local()


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        _logger = open_trail("noisy_studio.delivery", "delivery.jsonl", max_bytes=MAX_BYTES, backups=BACKUPS)
    return _logger


def short(value: object) -> str:
    """The first characters of an id - enough to match records, not more."""
    return str(value or "")[:SHORT_ID]


@contextmanager
def retold() -> Iterator[None]:
    """Outcomes told again at boot were written when they happened; written
    again they flooded the trail with thousands of old lines per restart."""
    _retelling.on = True
    try:
        yield
    finally:
        _retelling.on = False


def record(kind: str, **fields: object) -> None:
    if getattr(_retelling, "on", False):
        return
    try:
        _get_logger().info(json.dumps({"t": round(time.time(), 3), "kind": kind, **fields}, ensure_ascii=False, default=str))
    except Exception:  # noqa: BLE001 - diagnosis must never break delivery
        pass
