import ast
import itertools
import json
import re
import threading
from pathlib import Path

import httpx
import pytest

from noisy_studio import config_dir
from noisy_studio.listener import warning_log
from noisy_studio.listener.state import ListenerState
from noisy_studio.providers.base import STTError, TTSError
from noisy_studio.version import DAEMON_VERSION

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "src" / "noisy_studio"
DASHBOARD = REPO / "dashboard" / "src"


@pytest.fixture
def trail(monkeypatch, tmp_path):
    """The trail in a folder of its own; call it to read what was written."""
    monkeypatch.setattr(config_dir, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(warning_log, "_logger", None)
    monkeypatch.setattr(warning_log, "_reported", {})
    logger = warning_log.logging.getLogger("noisy_studio.warnings")
    monkeypatch.setattr(logger, "handlers", [])
    path = tmp_path / "logs" / "warnings.jsonl"
    yield lambda: [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
    for handler in logger.handlers:
        handler.close()


def without_time(records: list[dict]) -> list[dict]:
    return [{key: value for key, value in record.items() if key not in ("t", "version")} for record in records]


# -- what a record holds ------------------------------------------------------


def test_a_daemon_warning_is_kept_with_its_version_module_and_facts(trail):
    state = ListenerState()
    failure = STTError('Grok STT request failed with HTTP 503: {"error": "the words you said"}')

    from noisy_studio.listener.capture import _recognition_failed
    try:
        raise failure
    except STTError as error:
        _recognition_failed(state, 0, error)

    (record,) = trail()
    assert (set(record), record["version"], without_time([record])) == (
        {"t", "version", "kind", "source", "detail"},
        DAEMON_VERSION,
        [{"kind": "stt_error", "source": "listener.capture", "detail": {
            "exception": "STTError", "http_status": 503, "message": "Grok STT request failed"}}],
    )


def test_an_ordinary_event_leaves_no_record(trail):
    ListenerState().add_event("transcript", "the words you said")

    assert trail() == []


def test_the_text_still_reaches_the_live_event_log_unchanged(trail):
    state = ListenerState()

    state.add_event("mic_error", "cannot open the selected microphone 'Desk mic' — retrying")

    assert [e["detail"] for e in state.events_since(0)] == ["cannot open the selected microphone 'Desk mic' — retrying"]


def test_a_failed_wait_is_not_named_as_the_cause(trail):
    try:
        raise warning_log.queue.Empty
    except warning_log.queue.Empty:
        warning_log.record("mic_error", "input reopened: no audio frames (stream stalled), attempt 3")

    assert trail()[0]["detail"] == {"message": "input reopened: no audio frames"}


def test_a_full_disk_is_named_by_its_error_code():
    assert warning_log.sanitise("settings_error", "Could not save preferences. Check storage", OSError(28, "No space", "/Users/anna/x")) == {
        "exception": "OSError", "errno": "ENOSPC", "message": "Could not save preferences"}


def test_the_reason_behind_a_wrapped_failure_is_named_too():
    error = STTError("Cannot open streaming STT session: timed out")
    error.__cause__ = TimeoutError()

    assert warning_log.sanitise("stt_error", str(error), error) == {
        "exception": "STTError", "cause": "TimeoutError", "message": "Cannot open streaming STT session"}


def test_the_trail_is_capped_and_rotated(trail, monkeypatch, tmp_path):
    monkeypatch.setattr(warning_log, "MAX_BYTES", 1_000)
    monkeypatch.setattr(warning_log, "BACKUPS", 2)

    for _ in range(60):
        warning_log.record("stt_error")

    files = sorted((tmp_path / "logs").iterdir())
    assert ([f.name for f in files], all(f.stat().st_size <= 1_000 for f in files)) == (
        ["warnings.jsonl", "warnings.jsonl.1", "warnings.jsonl.2"], True)


def test_writing_the_trail_never_raises(monkeypatch):
    monkeypatch.setattr(warning_log, "_get_logger", lambda: (_ for _ in ()).throw(OSError("disk full")))

    assert warning_log.record("stt_error", "HTTP 500") == {"http_status": 500}


# -- nothing private gets through --------------------------------------------

SECRETS = {
    "spoken words": "please call Anna about the biopsy results",
    "a path": "/Users/anna.kowalska/Clients/acme/merger.docx",
    "a conversation": "acme / fix-the-merger-leak",
    "an API key": "xai-Zk39sPqLmN0vB7wXyT2",
    "a bearer token": "Bearer eyJhbGciOiJIUzI1NiJ9.payload.signature",
    "an address": "anna@example.com",
    "a device": "Anna's AirPods Pro",
    "other scripts": "zażółć gęślą jaźń 秘密 🤫",
    "new lines": "line one\nline two {\"t\": 1, \"kind\": \"forged\"}",
}
# Every place a warning's text quotes something: the secret goes where the
# device name, the provider's reply or the status wording goes.
CARRIERS = (
    "{}",
    "Grok STT request failed with HTTP 400: {}",
    "Cannot open streaming STT session: {} — HTTP 403",
    "cannot open the selected microphone '{}' — system default for now, retrying",
    "Ignored invalid saved preference: {}",
    "Local TTS (say) failed: {}",
    "Incorrect API key provided: {}",
    "Replay · {}",
    "{} · No confirmation from the voice service.",
    "{} is still in progress.",
    "F13 is already bound to {}",
    '#7 user: "{}" → "delivered to Claude"',
    '#7 user: "dictation — inserted into {}" → "{}"',
    "failing: {}",
)


@pytest.mark.parametrize("secret", SECRETS.values(), ids=SECRETS.keys())
def test_a_warning_never_keeps_what_its_text_quotes(secret):
    words = [word for word in re.split(r"[\s/{}\":,']+", secret) if len(word) > 3 and word != "line"]
    for kind, carrier in itertools.product(warning_log.KINDS, CARRIERS):
        text = carrier.replace("{}", secret)
        kept = json.dumps(warning_log.sanitise(kind, text, TTSError(text)), ensure_ascii=False)
        assert [word for word in words if word in kept] == [], (kind, carrier)


@pytest.mark.parametrize("text", [*SECRETS.values(), "", "x" * 100_000, "\x00\x1b[31m", "HTTP 9999", "HTTP 200", "#7 user:"])
def test_a_text_nobody_listed_leaves_only_the_exception_type(text):
    assert warning_log.sanitise("speak_error", text, TTSError(text)) == {"exception": "TTSError"}


def test_a_kind_from_outside_is_counted_but_not_repeated(trail):
    ListenerState().add_event("anna_kowalska_error", "anything")

    assert without_time(trail()) == [{"kind": "unlisted_warning", "source": "unknown", "detail": {}}]


def test_everything_the_sanitiser_can_say_comes_from_its_own_tables():
    allowed = {*warning_log.MESSAGES, *warning_log.PHRASES, *warning_log.ACTIONS, *warning_log.CHECKS}
    texts = [carrier.replace("{}", secret) for carrier in CARRIERS for secret in SECRETS.values()]

    said = {
        value
        for text in texts for kind in warning_log.KINDS - {"machine_violation"}
        for field in warning_log.sanitise(kind, text).values()
        for value in (field if isinstance(field, list) else [field]) if isinstance(value, str)
    }

    assert said <= allowed


# -- exceptions nobody catches ------------------------------------------------


def _fails() -> None:
    raise httpx.ReadTimeout("the words you said")


def test_an_exception_that_ends_a_thread_is_kept_with_where_it_was(trail, monkeypatch):
    printed = []
    monkeypatch.setattr(threading, "excepthook", printed.append)
    monkeypatch.setattr(warning_log.sys, "excepthook", lambda *_: None)
    warning_log.watch_unhandled_exceptions()

    # The innermost frame of ours is named, not this test's: here, trail_file's.
    thread = threading.Thread(target=lambda: warning_log.open_trail("any", None, max_bytes=0, backups=0))
    thread.start()
    thread.join()

    (record,) = trail()
    line = record["detail"].pop("line")
    assert (without_time([record]), isinstance(line, int), len(printed)) == (
        [{"kind": "unhandled_exception", "source": "trail_file", "detail": {"exception": "TypeError"}}], True, 1)


def test_a_background_job_that_fails_unseen_is_kept(trail):
    with warning_log.WatchedExecutor(max_workers=1) as pool:
        pool.submit(_fails)
        pool.submit(lambda: "fine")

    assert without_time(trail()) == [
        {"kind": "unhandled_exception", "source": "unknown", "detail": {"exception": "ReadTimeout"}}]


# -- reports from the dashboard -----------------------------------------------


def test_a_dashboard_report_is_kept_once_however_many_windows_saw_it(trail):
    report = {"kind": "machine_violation", "detail": '#7 user: "dictation — inserted into Mail" → "delivered to Claude"'}

    answers = [warning_log.record_report(report) for _ in range(2)]

    assert (answers, without_time(trail())) == ([({"ok": True}, 200)] * 2, [
        {"kind": "machine_violation", "source": "dashboard", "detail": {"role": "user", "from": "other", "to": "delivered"}}])


def test_the_same_failure_later_is_a_new_one(trail, monkeypatch):
    report = {"kind": "command_error", "detail": "Replay · No confirmation from the voice service. Check the current state and retry."}
    clock = iter([0.0, warning_log.SAME_REPORT_SECONDS])
    monkeypatch.setattr(warning_log.time, "monotonic", lambda: next(clock))

    warning_log.record_report(report)
    warning_log.record_report(report)

    assert [record["detail"] for record in trail()] == [
        {"action": "Replay", "message": "No confirmation from the voice service"}] * 2


@pytest.mark.parametrize("body", [
    None, [], {}, {"kind": "stt_error", "detail": "only the daemon reports these"},
    {"kind": "anna_error", "detail": ""}, {"kind": "command_error"}, {"kind": ["command_error"], "detail": ""},
])
def test_a_report_the_daemon_does_not_expect_is_refused(trail, body):
    assert (warning_log.record_report(body)[1], trail()) == (400, [])


# -- the tables keep up with the code ------------------------------------------


def _static_start(node: ast.expr) -> str | None:
    """The literal text a warning begins with, or None when it is all data."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr) and isinstance(node.values[0], ast.Constant):
        return node.values[0].value
    return None


def _raised_in_the_daemon() -> list[tuple[str, str, str | None]]:
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_event"
                    and node.args and isinstance(node.args[0], ast.Constant) and warning_log.is_warning(node.args[0].value)):
                text = _static_start(node.args[1]) if len(node.args) > 1 else None
                found.append((f"{path.name}:{node.lineno}", node.args[0].value, text))
    return found


def test_every_warning_the_daemon_raises_is_listed():
    raised = _raised_in_the_daemon()
    assert len(raised) > 10, "found almost no warnings: if add_event was renamed, update this test"

    unlisted = [where for where, kind, text in raised if kind not in warning_log.DAEMON_KINDS
                or (text and text != "failing: " and not warning_log.sanitise(kind, text))]

    assert unlisted == [], "add the kind or the message to listener/warning_log.py (docs/warnings.md)"


def _dashboard_sources() -> str:
    files = [p for p in DASHBOARD.rglob("*") if p.suffix in (".ts", ".vue")
             and not p.name.endswith((".spec.ts", ".stories.ts", ".fixture.ts")) and "lab" not in p.parts]
    return "\n".join(p.read_text() for p in files)


def test_every_failure_the_dashboard_reports_is_listed():
    source = _dashboard_sources()
    kinds = set(re.findall(r"""(?:kind: |reportError\(|\breport\()["'](\w+_(?:error|failed))["']""", source))
    actions = set(re.findall(r"""(?:\bcommand|\.request|\bpermission|preference)\((?:intents, )?["']([^"']+)["']""", source))
    for intent in re.findall(r"\.run\(\{(.*?)\bsend\b", source, re.S):
        for label in re.findall(r"label: (.*)", intent):
            actions |= set(re.findall(r"""["']([A-Z][^"'$]+)["']""", label.split("policy:")[0].split("kind:")[0]))
    controls = (DASHBOARD / "components" / "audioControls.ts").read_text()
    actions |= set(re.findall(r"\{id:'(?!cues)\w+',label:'([^']+)'", controls))
    assert len(kinds) > 5 and len(actions) > 20, "found almost none: update the patterns in this test"

    missing = {"kinds": kinds - warning_log.KINDS, "actions": actions - warning_log.ACTIONS}

    assert missing == {"kinds": set(), "actions": set()}, "add it to listener/warning_log.py (docs/warnings.md)"
