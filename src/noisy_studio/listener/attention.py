"""What is wrong right now and needs the user - the footer's status.

A warning is a moment, and most are nothing a user can act on: those go to
the trail (warning_log.py). This holds the few that are a lasting state with
a fix only the user can make. Each is open from the moment it goes wrong
until it works again, so the footer clears itself; nothing here is ever
dismissed. The sentences live in the dashboard (dashboard/src/attention.ts);
docs/warnings.md says which warnings count as what.
"""
from __future__ import annotations

import threading

from noisy_studio.listener.warning_log import KEY_REFUSED

# In the order they are shown: what keeps the app from hearing you comes first.
CODES = (
    "no_microphone", "microphone_stuck", "api_key_rejected",
    "history_unsaved", "settings_unsaved",
    "input_monitoring_missing", "accessibility_missing", "shortcut_unreadable", "shortcuts_off",
)
# A refused key is refused per direction: hearing can work while speaking fails.
_KEY_USED_BY = {"stt_error": "stt", "speak_error": "tts"}


class Attention:
    """Thread-safe; calls nothing else, so any thread may use it under any lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._open: dict[str, str] = {}  # what it is about -> code
        self._told: dict[str, set[str]] = {}  # what it is about -> what was warned of since it last worked

    def open(self, about: str, code: str) -> None:
        with self._lock:
            self._open[about] = code

    def resolve(self, about: str) -> None:
        with self._lock:
            self._open.pop(about, None)
            self._told.pop(about, None)

    def is_news(self, about: str, warning: str) -> bool:
        """True the first time this is said since `about` last worked. What is
        retried for hours is one warning, not one per attempt."""
        with self._lock:
            told = self._told.setdefault(about, set())
            if warning in told:
                return False
            told.add(warning)
            return True

    def is_open(self, about: str) -> bool:
        with self._lock:
            return about in self._open

    def note_warning(self, kind: str, detail: dict) -> None:
        """A speech call failed: was it the key? `detail` is the trail's."""
        direction = _KEY_USED_BY.get(kind)
        if direction and (detail.get("http_status") in (401, 403) or detail.get("message") == KEY_REFUSED):
            self.open(f"{direction} key", "api_key_rejected")

    def note_speech_worked(self, direction: str) -> None:
        self.resolve(f"{direction} key")

    def note_checks(self, checks: dict) -> None:
        """The live checks behind a new key or Settings > Run checks."""
        for direction in ("stt", "tts"):
            if all(checks.get(name, {}).get("ok") for name in ("api_key", f"{direction}_batch")):
                self.note_speech_worked(direction)

    def codes(self, hotkeys: dict, dictation: dict, *, unreadable: bool = False) -> list[str]:
        """Everything open now, in CODES order. The permissions are read from
        the status itself (`hotkeys`, `dictation`), which probes them."""
        from noisy_studio.listener.hotkey import DEFAULT_HOTKEYS

        with self._lock:
            found = set(self._open.values())
        stored = hotkeys.get("stored", {})
        # Everyone has the default keys. Without the permission they matter
        # only to someone who picked a key, and expects it to work.
        picked = any(chord and chord != DEFAULT_HOTKEYS.get(action) for action, chord in stored.items())
        if hotkeys.get("permission") == "missing" and (picked or hotkeys.get("talk_keys")):
            found.add("input_monitoring_missing")
        if dictation.get("permission") == "missing" and stored.get("dictate"):
            found.add("accessibility_missing")
        if unreadable:
            found.add("shortcut_unreadable")
        return [code for code in CODES if code in found]
