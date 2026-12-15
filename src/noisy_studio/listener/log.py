"""The daemon's log: one line per message on stdout, stamped with local time."""

import time


def log(message: str) -> None:
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}", flush=True)
