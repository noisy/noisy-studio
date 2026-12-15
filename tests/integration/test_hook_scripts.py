"""The thin hook scripts against a real daemon, as subprocesses.

What Claude Code / Codex see: stdout JSON, stderr text and the exit code.
The daemon is the real HTTP handler on a random port; speech never plays.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from noisy_studio.listener import http_api
from noisy_studio.listener.http_api import start_http_api
from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.waiting_for_user import WaitingForUser

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "harness" / "claude-hooks"
CLAUDE_HOOK = REPO / "hooks" / "claude_hook.py"
CODEX_HOOK = REPO / "hooks" / "codex_hook.py"


def _rows(name: str) -> list[dict]:
    return [json.loads(l) for l in (FIXTURES / name).read_text().splitlines() if l.strip()]


@pytest.fixture
def daemon(tmp_path, monkeypatch):
    # Retained hook implementation remains independently executable for rollback.
    from noisy_studio.harness import agent_provider
    monkeypatch.setattr(agent_provider, "CLAUDE_DELIVERY", "hooks")
    monkeypatch.setattr(http_api, "DIST_DIR", tmp_path / "missing")
    monkeypatch.setattr(http_api, "SETTINGS_FILE", tmp_path / "settings.json")
    state = ListenerState()
    server = start_http_api(state, 0)
    yield state, server.server_address[1]
    server.shutdown()


# conftest.py's throwaway folders: a hook without them would write its log
# into ~/Library/Logs and its state into the installed app's config folder.
_ISOLATION = ("NOISY_STUDIO_CONFIG_DIR", "NOISY_STUDIO_HOOK_LOG")


def _hook_environment() -> dict[str, str]:
    """This machine's environment without any Noisy Studio setting of its
    own, except the test isolation."""
    environment = {k: v for k, v in os.environ.items() if not k.startswith("NOISY_STUDIO_")}
    environment.update({k: os.environ[k] for k in _ISOLATION})
    return environment


def _run(script: Path, payload: dict, port: int, env_extra: dict | None = None, timeout: float = 10.0):
    environment = _hook_environment()
    environment.update(NOISY_STUDIO_LISTENER_PORT=str(port), NOISY_STUDIO_REWAKE_GRACE_SECONDS="0")
    environment.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(script)], input=json.dumps(payload), capture_output=True,
        text=True, env=environment, timeout=timeout,
    )


def _queue(state: ListenerState, key: str, text: str) -> int:
    utterance_id = state.create_utterance("user", "recording…", agent=key)
    state.add_transcript(text, utterance_id)
    return utterance_id


def test_session_start_registers_the_tab_and_listens_until_the_window_ends(daemon):
    state, port = daemon
    start = _rows("session.jsonl")[0]
    began = time.time()
    result = _run(CLAUDE_HOOK, start, port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "1"})
    assert result.returncode == 0 and result.stdout == ""
    assert 1.0 <= time.time() - began < 5.0
    key = start["session_id"]
    assert state.agent_labels[key] == "New conversation"
    # The window ran out: the tab is deaf and says so.
    assert state.conversations.status(key) == "deaf"
    assert state.conversations.deaf_reason(key) == "timeout"


def test_post_tool_use_delivers_queued_voice_as_context(daemon):
    state, port = daemon
    rows = _rows("session.jsonl")
    _run(CLAUDE_HOOK, rows[0], port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "0"})
    key = rows[0]["session_id"]
    _queue(state, key, "please add a test")
    post = next(r for r in rows if r["hook_event_name"] == "PostToolUse")
    result = _run(CLAUDE_HOOK, post, port)
    output = json.loads(result.stdout)
    assert "please add a test" in output["hookSpecificOutput"]["additionalContext"]
    assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"
    assert "please add a test" in output["systemMessage"]
    assert state.utterances()[-1]["status"] == "delivered to New conversation"  # the recipient is named, never an id


def test_a_subagents_post_tool_use_leaves_the_parents_queue_alone(daemon):
    state, port = daemon
    rows = _rows("participant.jsonl")
    _run(CLAUDE_HOOK, rows[0], port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "0"})
    key = rows[0]["session_id"]
    _queue(state, key, "for the main thread only")
    child = next(r for r in rows if r.get("agent_id") and r["hook_event_name"] == "PostToolUse")
    result = _run(CLAUDE_HOOK, child, port)
    assert result.returncode == 0 and result.stdout == ""
    assert state.queued_count == 1
    assert list(state.agents) == [key]


def test_stop_wakes_the_model_with_the_spoken_text(daemon):
    state, port = daemon
    rows = _rows("session.jsonl")
    _run(CLAUDE_HOOK, rows[0], port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "0"})
    key = rows[0]["session_id"]
    _queue(state, key, "what did you change")
    stop = next(r for r in rows if r["hook_event_name"] == "Stop")
    result = _run(CLAUDE_HOOK, stop, port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "5"})
    assert result.returncode == 2
    assert "[VOICE] The user said (spoken): what did you change" in result.stderr
    assert "what did you change" in json.loads(result.stdout.splitlines()[0])["systemMessage"]
    assert state.activity[key]["text"] == "THINKING…"


def test_a_stale_stop_listener_stands_down_when_a_newer_one_starts(daemon):
    state, port = daemon
    rows = _rows("session.jsonl")
    _run(CLAUDE_HOOK, rows[0], port, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "0"})
    key = rows[0]["session_id"]
    stop = next(r for r in rows if r["hook_event_name"] == "Stop")
    environment = _hook_environment()
    environment.update(NOISY_STUDIO_LISTENER_PORT=str(port), NOISY_STUDIO_REWAKE_WAIT_SECONDS="20",
                       NOISY_STUDIO_REWAKE_GRACE_SECONDS="0")
    stale = subprocess.Popen([sys.executable, str(CLAUDE_HOOK)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
    stale.stdin.write(json.dumps(stop)); stale.stdin.close()
    deadline = time.time() + 5
    while state.conversations.get(key).listener is None:  # SessionStart with window 0 started none
        assert time.time() < deadline
        time.sleep(0.05)
    # A new turn ended: a fresh listener takes over.
    fresh = subprocess.Popen([sys.executable, str(CLAUDE_HOOK)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=environment)
    fresh.stdin.write(json.dumps(stop)); fresh.stdin.close()
    assert stale.wait(timeout=5) == 0
    assert (stale.stdout.read(), stale.stderr.read()) == ("", "")
    _queue(state, key, "only the fresh one hears this")
    assert fresh.wait(timeout=10) == 2
    assert "only the fresh one hears this" in fresh.stderr.read()


def test_pre_tool_use_injects_the_conversation_identity_into_speak(daemon):
    _state, port = daemon
    rows = _rows("session.jsonl")
    speak = next(r for r in rows if r["hook_event_name"] == "PreToolUse" and "speak" in r["tool_name"])
    forged = {**speak, "tool_input": {**speak["tool_input"], "agent_id": "forged"}}
    result = _run(CLAUDE_HOOK, forged, port)
    output = json.loads(result.stdout)
    assert output["hookSpecificOutput"]["permissionDecision"] == "allow"
    assert output["hookSpecificOutput"]["updatedInput"]["agent_id"] == speak["session_id"]
    assert output["hookSpecificOutput"]["updatedInput"]["text"] == "Hello from the fixture"
    assert "Hello from the fixture" in output["systemMessage"]
    ordinary = next(r for r in rows if r["hook_event_name"] == "PreToolUse" and r["tool_name"] == "Agent")
    assert _run(CLAUDE_HOOK, ordinary, port).stdout == ""


def test_without_a_daemon_every_hook_is_silent_and_exits_zero():
    for row in _rows("session.jsonl"):
        result = _run(CLAUDE_HOOK, row, 1, {"NOISY_STUDIO_REWAKE_WAIT_SECONDS": "1"}, timeout=5)
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_speech_without_session_identity_is_blocked(daemon):
    _state, port = daemon
    result = _run(CLAUDE_HOOK, {"hook_event_name": "PreToolUse", "tool_name": "mcp__noisy-studio__speak",
                                "tool_input": {"text": "x"}}, port)
    output = json.loads(result.stdout)
    assert output["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "session" in output["systemMessage"]


def test_codex_hook_reads_its_endpoint_from_the_settings_file(daemon, tmp_path):
    state, port = daemon
    settings = tmp_path / "codex.json"
    settings.write_text(json.dumps({"port": port, "listen_seconds": 1}))
    env = {"NOISY_STUDIO_CODEX_CONFIG": str(settings), "HOME": str(tmp_path)}
    payload = {"hook_event_name": "SessionStart", "session_id": "codex-abc12345", "cwd": str(tmp_path)}
    # The port comes from the settings file; the env var is only an override.
    result = _run(CODEX_HOOK, payload, port, env)
    assert result.returncode == 0
    # Named by project (the cwd basename) plus a short id, not a bare hash.
    assert state.agent_labels["codex-abc12345"] == "New conversation"
    _queue(state, "codex-abc12345", "codex, are you there")
    began = time.time()
    result = _run(CODEX_HOOK, {**payload, "hook_event_name": "Stop"}, port, env)
    assert result.returncode == 2 and "codex, are you there" in result.stderr
    assert time.time() - began < 3.0
    assert not (tmp_path / ".config/noisy-studio/sessions.json").exists()


@pytest.mark.parametrize("recording, kind", [
    ("permission-approved.jsonl", "permission"),
    ("question-answered.jsonl", "question"),
    ("plan-changed-then-approved.jsonl", "plan"),
])
def test_reporting_a_dialog_never_decides_it(daemon, recording, kind):
    """Anything on stdout here could approve a command or answer for the user."""
    state, port = daemon
    now = [1000.0]
    state.waiting_for_user = WaitingForUser(clock=lambda: now[0])
    rows = _rows(recording)
    request = next(i for i, r in enumerate(rows) if r["hook_event_name"] == "PermissionRequest")

    before = _run(CLAUDE_HOOK, rows[request - 1], port)  # PreToolUse of the same call
    asked = _run(CLAUDE_HOOK, rows[request], port)
    now[0] += 5

    assert [(r.returncode, r.stdout, r.stderr) for r in (before, asked)] == [(0, "", ""), (0, "", "")]
    assert state.waiting_for_user.snapshot(state.agents)[rows[0]["session_id"]]["kind"] == kind


def test_a_permission_prompt_passes_untouched_without_a_daemon():
    request = next(r for r in _rows("permission-approved.jsonl") if r["hook_event_name"] == "PermissionRequest")

    result = _run(CLAUDE_HOOK, request, port=1)

    assert (result.returncode, result.stdout) == (0, "")
