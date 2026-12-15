"""A JSON-lines file in <config>/logs that never outgrows its size cap."""

import logging
import logging.handlers
from pathlib import Path


def open_trail(name: str, filename: str, *, max_bytes: int, backups: int) -> logging.Logger:
    """A logger whose messages are the lines of <config>/logs/<filename>,
    rotated to <filename>.1 and up. Kept out of the daemon's own output."""
    from noisy_studio.config_dir import CONFIG_DIR  # at call time: tests point it elsewhere

    path = Path(CONFIG_DIR) / "logs" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    return logger
