"""Runs the Grok realtime voice front for one conversation (proof of concept).

The front itself is `scripts/realtime_poc.py`: the daemon starts it as a
child process for the conversation picked on the dashboard and stops it
with SIGTERM, on which the script restores the mic and the conversation's
voice. Only a source checkout has the script, so a packaged app reports
it unavailable.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from noisy_studio.config_dir import CONFIG_DIR

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "realtime_poc.py"
# The script restores two mutes over HTTP when told to stop; past this it is killed.
STOP_TIMEOUT_SECONDS = 5.0
# The script reports every few seconds; a report older than this is a session gone.
STATS_FRESH_SECONDS = 15.0


class RealtimeLauncher:
    def __init__(self, script: Path = SCRIPT, python: str = sys.executable,
                 log_dir: Path = CONFIG_DIR / "logs") -> None:
        self._script = script
        self._python = python
        self._log_dir = log_dir
        self._process: subprocess.Popen | None = None
        self._agent = ""
        self._stats: dict = {}
        self._stats_at = 0.0
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return self._script.is_file()

    @property
    def agent(self) -> str:
        """The conversation Grok is fronting right now, or "" when none."""
        with self._lock:
            running = self._process is not None and self._process.poll() is None
            return self._agent if running else ""

    @property
    def stats(self) -> dict | None:
        """The live session's last report (context estimate, minutes, cost), if fresh."""
        with self._lock:
            fresh = self._stats and time.monotonic() - self._stats_at < STATS_FRESH_SECONDS
            return dict(self._stats) if fresh else None

    def report(self, stats: dict) -> None:
        """A running front's periodic report. The API itself says nothing about
        context fill (usage is always zero), so these are the script's estimates."""
        with self._lock:
            self._stats, self._stats_at = dict(stats), time.monotonic()

    def start(self, agent: str, port: int) -> None:
        self.stop()  # one front at a time: it owns the one microphone
        self._log_dir.mkdir(parents=True, exist_ok=True)
        log_path = self._log_dir / f"realtime-{time.strftime('%Y%m%d-%H%M%S')}.log"
        env = {**os.environ, "NOISY_STUDIO_CONFIG_DIR": str(CONFIG_DIR),
               "NOISY_STUDIO_LISTENER_PORT": str(port), "PYTHONUNBUFFERED": "1"}
        with open(log_path, "ab") as log:
            process = subprocess.Popen(
                [self._python, str(self._script), "--agent", agent],
                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env,
            )
        with self._lock:
            self._process, self._agent = process, agent

    def stop(self) -> None:
        with self._lock:
            process, self._process, self._agent = self._process, None, ""
            self._stats = {}
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(STOP_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()


LAUNCHER = RealtimeLauncher()
