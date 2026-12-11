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
import logging.handlers
import time
from pathlib import Path

MAX_BYTES = 2_000_000
BACKUPS = 3
SHORT_ID = 8

_logger: logging.Logger | None = None


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        from noisy_studio.config_dir import CONFIG_DIR
        path = Path(CONFIG_DIR) / "logs" / "delivery.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger("noisy_studio.delivery")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler)
        _logger = logger
    return _logger


def short(value: object) -> str:
    """The first characters of an id - enough to match records, not more."""
    return str(value or "")[:SHORT_ID]


def record(kind: str, **fields: object) -> None:
    try:
        _get_logger().info(json.dumps({"t": round(time.time(), 3), "kind": kind, **fields}, ensure_ascii=False, default=str))
    except Exception:  # noqa: BLE001 - diagnosis must never break delivery
        pass
