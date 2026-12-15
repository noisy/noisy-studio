"""A trail of every warning the app raised, for the daily review.

A warning used to live only in memory: the dashboard showed the last one, and
a restart forgot them all. Each is now one JSON line in
<config>/logs/warnings.jsonl: when, which version, what kind, which module,
and a detail that is safe to read aloud or share. See docs/warnings.md.

The raw text of a warning can quote anything - your words, a path, a
conversation's name, a provider's reply with a key in it. So the detail is
built from allowlists and never from the text itself: every string written
here is a constant from this file, the name of an exception class, or a
module name. Text that matches nothing is left out; the kind and the
exception type still tell the story.

Writing it must never disturb the app: every failure is swallowed.
"""
from __future__ import annotations

import errno
import json
import logging
import queue
import re
import sys
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from types import TracebackType

from noisy_studio.listener.utterance_status import status_code
from noisy_studio.trail_file import open_trail
from noisy_studio.version import DAEMON_VERSION

MAX_BYTES = 1_000_000
BACKUPS = 3
# The dashboard and the widget both watch the conversation and both report
# what they see: the same report this soon is the same fact.
SAME_REPORT_SECONDS = 10.0
# How much of a text is looked at; what matters is at its start.
MAX_TEXT = 500

DAEMON_KINDS = frozenset({
    "credentials_check", "credentials_rejected", "delivery_storage_error", "dictation_error",
    "history_save_error", "hotkey_error", "mic_error", "realtime_error", "settings_error",
    "speak_error", "speak_retry", "stt_error", "unhandled_exception", "voice_identity_error",
})
# What only the dashboard can see: an action the daemon refused or never
# confirmed, and a card that changed in a way the chat machine cannot explain.
DASHBOARD_KINDS = frozenset({
    "character_save_error", "command_error", "credentials_error", "devices_error",
    "machine_violation", "preference_error", "tab_restore_failed", "tab_switch_failed",
})
KINDS = DAEMON_KINDS | DASHBOARD_KINDS
# A warning of a kind nobody listed: the name came from outside, so it is
# counted and not repeated.
UNKNOWN_KIND = "unlisted_warning"

# How a warning's text may begin. The trail gets the entry, never the text.
MESSAGES = (
    # microphone
    "No native microphone is available", "The audio system is not responding",
    "Could not save the current microphone", "cannot open the selected microphone",
    "input reopened: no audio frames", "input reopened: no input stream",
    # settings and history
    "Could not save preferences", "Could not save settings", "Could not save conversation history",
    "Ignored invalid saved preference", "Ignored invalid saved shortcut",
    "Settings saved, but keyboard shortcuts could not be activated",
    # speech engines
    "Grok TTS request failed", "Grok STT request failed", "Cannot open streaming STT session",
    "Streaming TTS failed", "No xAI API key configured", "Local transcription failed",
    "Local TTS (kokoro) failed", "Local TTS (say) failed", "Local TTS does not stream",
    "Local TTS needs the macOS `say` command", "Local TTS needs the optional kokoro-onnx dependency",
    "Local STT needs the optional faster-whisper dependency", "Downloading the Kokoro model failed",
    "Kokoro currently supports English", "Unknown speech provider", "Unknown recognition provider",
    "Saved speech settings are unreadable or invalid",
    "Audio player failed", "No audio player found",
    # dictation
    "Dictation needs the microphone: it is muted", "Dictation needs the Accessibility permission",
    "Accessibility permission missing", "text insertion needs macOS",
    # agents' hooks and deliveries
    "Voice session identity is missing", "hook input must be an object",
    "Codex hook payload names no session", "Claude hook payload names no session",
    "Hook pickup completed; its final receipt could not be saved",
    # real-time
    "real-time session could not start: no microphone is open", "real-time session could not start",
    "real-time session ticker failed",
    # the dashboard's own: offline, no answer, or a refusal
    "Voice service offline", "No confirmation from the voice service",
    "The voice service refused the request", "Request failed", "Failed to fetch",
    "API key verification failed", "Could not refresh microphones",
    "Could not load character settings", "Could not confirm the preference change",
    "Could not save shortcut", "Could not confirm the switch",
    "The requested conversation is unavailable", "The microphone hold changed",
    "The brief could not be removed", "This transcript can no longer be recalled",
    "This message is already queued or playing", "No unheard messages were skipped",
    "No unheard messages were summarized", "No restart was scheduled", "Playback changed",
    "Access is still required",
)
# Worth knowing wherever the text says it, and more telling than how it begins.
KEY_REFUSED = "Incorrect API key"
PHRASES = (KEY_REFUSED, "is still in progress", "is already bound to", "is also bound to")

# What the user tried, as the dashboard labels it ("Replay · Voice service offline…").
ACTIONS = frozenset({
    "Accessibility", "Agent audio", "Agent speech", "Cancel message", "Cancel restart", "Catch up",
    "Character",
    "Conversation mute", "Conversation shortcut", "Default speed", "Diagnostics", "End silence",
    "Input Monitoring", "Key terms", "Keyboard shortcut", "Language", "Listening mode",
    "Maximum voice message length", "Microphone", "Microphone mute", "Microphone sample · cancel",
    "Microphone sample · finish", "Microphone sample · start", "Pause microphone for preview",
    "Pause playback", "Pin conversation", "Postpone", "Preview voice", "Push to talk", "Real-time closes after",
    "Real-time end silence", "Real-time talk to the reasoning model", "Real-time · End",
    "Real-time · Forget", "Real-time · Keep open", "Real-time · Start", "Recall transcript",
    "Recognition", "Release microphone", "Replay", "Restart", "Restore conversation",
    "Restore speech settings", "Resume playback", "Review conversation", "Send message",
    "Sensitivity", "Settle conversation", "Skip unheard", "Smart turn", "Snooze conversation",
    "Speech engines", "Speech settings", "Stop playback", "Summarize", "Switch conversation",
    "Tab order", "Task review", "Test recognition", "Turn detection", "Unpin conversation",
    "Verify API key", "Voice",
    "Your speech",
})
_LONGEST_ACTION_FIRST = sorted(ACTIONS, key=len, reverse=True)

# The live checks behind "API key accepted, but …".
CHECKS = ("api_key", "tts_batch", "tts_stream", "stt_batch", "stt_stream", "voices", "billing")

_HTTP_STATUS = re.compile(r"\bHTTP ([45]\d\d)\b")
_VIOLATION = re.compile(r'#\d+ (user|claude): "(.*)" → "(.*)"', re.S)

_logger: logging.Logger | None = None
_reported: dict[tuple[str, str], float] = {}
_reported_lock = threading.Lock()


def is_warning(kind: str) -> bool:
    return kind in KINDS or kind.endswith(("_error", "_failed"))


def sanitise(kind: str, text: str = "", error: BaseException | None = None) -> dict:
    """What may be kept of a warning: allowlisted facts, never its text."""
    text = str(text)[:MAX_TEXT]
    if kind == "machine_violation":
        return _violation(text)
    detail: dict[str, object] = {}
    action = next((a for a in _LONGEST_ACTION_FIRST if text.startswith(f"{a} · ")), None)
    if action:
        detail["action"] = action
        text = text[len(action) + len(" · "):]
    if error is not None:
        detail["exception"] = type(error).__name__
        if error.__cause__ is not None:
            detail["cause"] = type(error.__cause__).__name__
        if isinstance(error, OSError) and error.errno in errno.errorcode:
            detail["errno"] = errno.errorcode[error.errno]  # ENOSPC: the disk is full
    status = _HTTP_STATUS.search(text)
    if status:
        detail["http_status"] = int(status.group(1))
    if kind == "credentials_check":
        detail["failing"] = [check for check in CHECKS if re.search(rf"\b{check}\b", text)]
    message = next((p for p in PHRASES if p in text), None) or next((m for m in MESSAGES if text.startswith(m)), None)
    if message:
        detail["message"] = message
    return detail


def _violation(text: str) -> dict:
    """Which card states followed each other, by their codes: the wording
    around them can name an app, a conversation or a file."""
    seen = _VIOLATION.fullmatch(text)
    if seen is None:
        return {}
    role, before, after = seen.groups()
    return {"role": role, "from": status_code(role, before) or "other", "to": status_code(role, after) or "other"}


def record(kind: str, text: str = "", *, error: BaseException | None = None,
           source: str | None = None, line: int | None = None) -> dict:
    """Append one warning; returns its detail, written or not. Called inside an
    `except` block it names the exception being handled by itself."""
    detail: dict = {}
    try:
        if error is None:
            error = sys.exc_info()[1]
            if isinstance(error, queue.Empty):
                error = None  # a wait that ran out, not what went wrong
        kind = kind if kind in KINDS else UNKNOWN_KIND
        detail = sanitise(kind, text, error)
        if line is not None:
            detail["line"] = line
        _get_logger().info(json.dumps({
            "t": round(time.time(), 3), "version": DAEMON_VERSION, "kind": kind,
            "source": source or _calling_module(), "detail": detail,
        }))
    except Exception:  # noqa: BLE001 - the trail must never break what it watches
        pass
    return detail


def record_report(body: object) -> tuple[dict, int]:
    """POST /warnings: a failure only the dashboard saw. (answer, HTTP status)"""
    kind = body.get("kind") if isinstance(body, dict) else None
    text = body.get("detail") if isinstance(body, dict) else None
    if not isinstance(kind, str) or kind not in DASHBOARD_KINDS or not isinstance(text, str):
        return {"error": "a listed kind and a detail are required"}, 400
    if _first_report(kind, text[:MAX_TEXT], time.monotonic()):
        record(kind, text, source="dashboard")
    return {"ok": True}, 200


def _first_report(kind: str, text: str, now: float) -> bool:
    with _reported_lock:
        for key, at in list(_reported.items()):
            if now - at >= SAME_REPORT_SECONDS:
                del _reported[key]
        if (kind, text) in _reported:
            return False
        _reported[kind, text] = now
        return True


# -- exceptions nobody catches ---------------------------------------------


def record_unhandled(error: BaseException) -> None:
    """An exception that ended a thread, a request or a background job."""
    source, line = _raised_in(error.__traceback__)
    record("unhandled_exception", error=error, source=source, line=line)


def watch_unhandled_exceptions() -> None:
    """Record what kills a thread (or the daemon) before Python prints it."""
    previous_thread_hook, previous_hook = threading.excepthook, sys.excepthook

    def on_thread_exception(args) -> None:
        if args.exc_value is not None and not isinstance(args.exc_value, SystemExit):
            record_unhandled(args.exc_value)
        previous_thread_hook(args)

    def on_exception(kind: type[BaseException], error: BaseException, traceback: TracebackType | None) -> None:
        if not isinstance(error, KeyboardInterrupt):
            record_unhandled(error)
        previous_hook(kind, error, traceback)

    threading.excepthook, sys.excepthook = on_thread_exception, on_exception


class WatchedExecutor(ThreadPoolExecutor):
    """A pool for jobs nobody waits on. A plain pool keeps their exceptions in
    futures nobody reads, so a bug in one leaves no sign at all."""

    def submit(self, fn, /, *args, **kwargs) -> Future:
        future = super().submit(fn, *args, **kwargs)
        future.add_done_callback(_record_failed_job)
        return future


def _record_failed_job(future: Future) -> None:
    if not future.cancelled() and future.exception() is not None:
        record_unhandled(future.exception())


# -- where it happened -------------------------------------------------------


def _module_of(name: object) -> str | None:
    """"listener.capture" for our own modules; a library is not named."""
    name = str(name)
    return name.removeprefix("noisy_studio.") if name.startswith("noisy_studio.") else None


def _calling_module() -> str:
    """The module that raised the warning: the first one outside this file
    and the state that passed it on."""
    frame = sys._getframe(1)
    while frame is not None:
        module = _module_of(frame.f_globals.get("__name__"))
        if module not in (None, "listener.warning_log", "listener.state"):
            return module
        frame = frame.f_back
    return "unknown"


def _raised_in(traceback: TracebackType | None) -> tuple[str, int | None]:
    """The innermost line of OUR code an exception went through."""
    place: tuple[str, int | None] = ("unknown", None)
    while traceback is not None:
        module = _module_of(traceback.tb_frame.f_globals.get("__name__"))
        if module is not None:
            place = module, traceback.tb_lineno
        traceback = traceback.tb_next
    return place


def _get_logger() -> logging.Logger:
    global _logger
    if _logger is None:
        _logger = open_trail("noisy_studio.warnings", "warnings.jsonl", max_bytes=MAX_BYTES, backups=BACKUPS)
    return _logger
