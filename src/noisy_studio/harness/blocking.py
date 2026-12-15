"""What one hook payload says about the agent waiting for the user.

Three things stop a turn until the user acts in the agent's own window: a
question with options, a plan to approve and a permission prompt. Claude Code
and Codex send the same payload shape, so both adapters read it here.
Recorded on Claude Code 2.1.347 (docs/research/2026-12-15-blocked-agent-detection.md):

- a question and a plan arrive as PreToolUse of their tool. PermissionRequest
  repeats them 0.1 s later and says nothing new, so it is skipped for them;
- any other PermissionRequest is a permission prompt. It carries no
  tool_use_id, and approving it sends nothing: the next sign is the tool's end;
- Esc or "No" ends the turn with Interrupt alone - no PostToolUse, no Stop.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Literal

from noisy_studio.harness.hook_common import activity_line

AskKind = Literal["question", "plan", "permission"]

QUESTION_TOOLS = frozenset({"AskUserQuestion", "request_user_input"})  # Claude Code, Codex
PLAN_TOOLS = frozenset({"ExitPlanMode"})
TOOL_FINISHED = frozenset({"PostToolUse", "PostToolUseFailure"})
TURN_OVER = frozenset({"Stop", "StopFailure", "SubagentStop"})
EVERYTHING_OVER = frozenset({"UserPromptSubmit", "Interrupt", "SessionStart", "SessionEnd"})

# /status travels to every dashboard on each change: a line, never a document.
MAX_TEXT_CHARS = 300
MAX_OPTION_CHARS = 60
MAX_OPTIONS = 8


@dataclass(frozen=True)
class Ask:
    """What the user is asked for, short enough for a row."""
    kind: AskKind
    text: str = ""
    options: tuple[str, ...] = ()
    more: int = 0  # further questions in the same dialog


@dataclass(frozen=True)
class ToolCall:
    tool: str
    id: str  # "" when the payload names none (PermissionRequest)
    input_hash: str  # matches a PermissionRequest to its PreToolUse


@dataclass(frozen=True)
class Signal:
    """started/asked/finished concern `call`; turn_over ends the sender's own
    turn (a subagent's or the main one), everything_over the whole session's."""
    phase: Literal["started", "asked", "finished", "turn_over", "everything_over"]
    call: ToolCall | None = None
    ask: Ask | None = None


def read(payload: dict) -> Signal | None:
    event = str(payload.get("hook_event_name") or "")
    if event in EVERYTHING_OVER:
        return Signal("everything_over")
    if event in TURN_OVER:
        return Signal("turn_over")
    call = _call(payload)
    if event in TOOL_FINISHED:
        return Signal("finished", call)
    if event == "PreToolUse":
        return Signal("started", call, _question_or_plan(call.tool, payload.get("tool_input")))
    if event == "PermissionRequest" and call.tool not in QUESTION_TOOLS | PLAN_TOOLS:
        return Signal("asked", call, Ask("permission", _short(activity_line(payload))))
    return None


def _call(payload: dict) -> ToolCall:
    written = json.dumps(payload.get("tool_input"), sort_keys=True, default=str)
    return ToolCall(
        tool=str(payload.get("tool_name") or ""),
        id=str(payload.get("tool_use_id") or ""),
        input_hash=hashlib.sha1(written.encode()).hexdigest(),
    )


def _question_or_plan(tool: str, tool_input: object) -> Ask | None:
    fields = tool_input if isinstance(tool_input, dict) else {}
    if tool in PLAN_TOOLS:
        return Ask("plan", _plan_title(fields.get("plan")))
    if tool not in QUESTION_TOOLS:
        return None
    listed = fields.get("questions")
    questions = [q for q in listed if isinstance(q, dict)] if isinstance(listed, list) else []
    if not questions:
        return Ask("question")
    options = questions[0].get("options")
    labels = [o.get("label") for o in options if isinstance(o, dict)] if isinstance(options, list) else []
    return Ask(
        "question",
        _short(questions[0].get("question")),
        tuple(_short(label, MAX_OPTION_CHARS) for label in labels if label)[:MAX_OPTIONS],
        more=len(questions) - 1,
    )


def _plan_title(plan: object) -> str:
    """The plan's first line of words: its heading, without "#" and "Plan:"."""
    for line in str(plan or "").splitlines():
        title = line.strip().lstrip("#").strip()
        if title.lower().startswith("plan:"):
            title = title[len("plan:"):].strip()
        if title:
            return _short(title)
    return ""


def _short(text: object, limit: int = MAX_TEXT_CHARS) -> str:
    line = " ".join(str(text or "").split())
    return line if len(line) <= limit else line[: limit - 1] + "…"
