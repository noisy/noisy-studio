"""When a conversation counts as stuck on the user, replayed from recordings.

The payloads are Claude Code 2.1.347's own (tests/fixtures/harness), passed
through the real adapter; only the clock is fake.
"""

import json
from pathlib import Path

import pytest

from noisy_studio.harness.claude_hooks.adapter import ClaudeHooks
from noisy_studio.harness.codex_hooks.adapter import CodexHooks
from noisy_studio.listener.waiting_for_user import (
    GIVE_UP_AFTER_SECONDS,
    NEXT_STEP_AFTER_SECONDS,
    REPORT_AFTER_SECONDS,
    WaitingForUser,
)

RECORDINGS = Path(__file__).resolve().parents[1] / "fixtures" / "harness" / "claude-hooks"
SESSION = "6eef14ed-f7a3-4bf5-b268-03eba86b85f3"
START = 1000.0


def recorded(name: str) -> list[dict]:
    return [json.loads(line) for line in (RECORDINGS / f"{name}.jsonl").read_text().splitlines()]


class Desk:
    """The tracker, fed by an adapter, at a time the test chooses."""

    def __init__(self, adapter=None) -> None:
        self.now = START
        self.adapter = adapter or ClaudeHooks(read_text=lambda _path: "")
        self.waiting = WaitingForUser(clock=lambda: self.now)

    def send(self, *payloads: dict) -> None:
        for payload in payloads:
            result = self.adapter.interpret({"session_id": SESSION, **payload})
            if result.waiting is not None:
                self.waiting.apply(result.conversation, result.participant, result.waiting)

    def after(self, seconds: float) -> dict | None:
        """What the dashboard shows this much later."""
        self.now += seconds
        return self.waiting.snapshot(listed={SESSION}).get(SESSION)


@pytest.fixture
def desk():
    return Desk()


def tool(event: str, name: str, call: str = "", **fields) -> dict:
    return {"hook_event_name": event, "tool_name": name, "tool_use_id": call, "tool_input": {}, **fields}


def up_to(rows: list[dict], event: str, name: str) -> int:
    """Index just past the first such row."""
    return 1 + next(i for i, row in enumerate(rows) if (row["hook_event_name"], row.get("tool_name")) == (event, name))


def test_a_question_is_shown_with_its_options_until_it_is_answered(desk):
    rows = recorded("question-answered")
    asked = up_to(rows, "PermissionRequest", "AskUserQuestion")
    answered = up_to(rows, "PostToolUse", "AskUserQuestion")

    desk.send(*rows[:asked])
    assert desk.after(60) == {
        "kind": "question", "since": START, "text": "Which colour do you prefer?",
        "options": ["Red", "Green", "Blue"], "more": 0,
    }
    desk.send(*rows[asked:answered])
    assert desk.after(0) is None


def test_the_second_event_about_one_question_does_not_restart_its_wait(desk):
    rows = recorded("question-answered")
    repeated = up_to(rows, "PermissionRequest", "AskUserQuestion")

    desk.send(*rows[:repeated - 1])
    desk.now += 5
    desk.send(rows[repeated - 1])

    assert desk.after(1)["since"] == START


def test_a_permission_prompt_names_the_call_and_ends_with_it(desk):
    rows = recorded("permission-approved")
    asked = up_to(rows, "PermissionRequest", "Bash")
    finished = up_to(rows, "PostToolUse", "Bash")

    desk.send(*rows[:asked])
    assert desk.after(30) == {
        "kind": "permission", "since": START, "text": "Bash · sleep 6; touch made.txt", "options": [], "more": 0,
    }
    desk.send(*rows[asked:finished])
    assert desk.after(0) is None


def test_a_plan_is_named_by_its_title_and_approving_it_ends_the_wait(desk):
    rows = recorded("plan-changed-then-approved")
    asked = up_to(rows, "PermissionRequest", "ExitPlanMode")
    approved = up_to(rows, "PostToolUse", "ExitPlanMode")

    desk.send(*rows[:asked])
    assert desk.after(30) == {"kind": "plan", "since": START, "text": "create hello.txt", "options": [], "more": 0}
    desk.send(*rows[asked:approved])
    assert desk.after(0) is None


def test_asking_for_changes_to_a_plan_ends_the_wait_at_the_agents_next_step(desk):
    rows = recorded("plan-changed-then-approved")
    asked = up_to(rows, "PermissionRequest", "ExitPlanMode")

    desk.send(*rows[:asked])
    desk.now += NEXT_STEP_AFTER_SECONDS
    desk.send(rows[asked])  # PreToolUse of the Edit that changes the plan: no event said "answered"

    assert desk.after(1) is None


@pytest.mark.parametrize("ending", [
    recorded("question-escaped")[-1],  # Interrupt, the only event Esc sends
    {"hook_event_name": "UserPromptSubmit"},
    {"hook_event_name": "Stop"},
    {"hook_event_name": "SessionEnd"},
    {"hook_event_name": "SessionStart", "source": "resume"},
], ids=lambda payload: payload["hook_event_name"])
def test_the_wait_ends_with_the_turn_a_new_prompt_or_the_session(desk, ending):
    desk.send(*recorded("question-escaped")[:-1])
    assert desk.after(60) is not None

    desk.send(ending)

    assert desk.after(0) is None


def test_calls_sent_together_with_a_question_do_not_hide_it(desk):
    desk.send(
        tool("PreToolUse", "Grep", "before"),
        tool("PreToolUse", "AskUserQuestion", "question"),
        tool("PreToolUse", "Read", "beside"),
    )
    desk.now += NEXT_STEP_AFTER_SECONDS * 3
    desk.send(tool("PostToolUse", "Grep", "before"), tool("PostToolUse", "Read", "beside"))

    assert desk.after(0)["kind"] == "question"


def test_a_subagent_working_on_does_not_hide_the_main_agents_question(desk):
    desk.send(tool("PreToolUse", "AskUserQuestion", "question"))
    desk.now += 60
    desk.send(
        tool("PreToolUse", "Bash", "child", agent_id="child"),
        tool("PostToolUse", "Bash", "child", agent_id="child"),
        {"hook_event_name": "SubagentStop", "agent_id": "child"},
    )

    assert desk.after(0)["kind"] == "question"


def test_a_subagents_permission_prompt_outlives_the_main_agents_turn(desk):
    desk.send(tool("PreToolUse", "Bash", "child", agent_id="child"), tool("PermissionRequest", "Bash", agent_id="child"))
    desk.send({"hook_event_name": "Stop"})
    assert desk.after(60)["kind"] == "permission"

    desk.send({"hook_event_name": "SubagentStop", "agent_id": "child"})

    assert desk.after(0) is None


def test_a_permission_prompt_among_calls_of_one_tool_ends_with_its_own_call(desk):
    first, second = {"url": "https://a.example"}, {"url": "https://b.example"}
    desk.send(
        tool("PreToolUse", "WebFetch", "first", tool_input=first),
        tool("PreToolUse", "WebFetch", "second", tool_input=second),
        tool("PermissionRequest", "WebFetch", tool_input=first),
        tool("PostToolUse", "WebFetch", "second", tool_input=second),
    )
    assert desk.after(60) is not None

    desk.send(tool("PostToolUse", "WebFetch", "first", tool_input=first))

    assert desk.after(0) is None


def test_a_call_approved_at_once_by_another_hook_is_never_reported(desk):
    desk.send(tool("PreToolUse", "Bash", "call"), tool("PermissionRequest", "Bash"))
    assert desk.after(REPORT_AFTER_SECONDS / 2) is None
    desk.send(tool("PostToolUse", "Bash", "call"))

    assert desk.after(60) is None


def test_a_wait_nobody_ended_is_dropped_after_half_a_day(desk):
    desk.send(tool("PreToolUse", "AskUserQuestion", "question"))

    assert desk.after(GIVE_UP_AFTER_SECONDS - 1) is not None
    assert desk.after(1) is None


def test_a_settled_conversation_is_not_reported(desk):
    desk.send(tool("PreToolUse", "AskUserQuestion", "question"))
    desk.now += 60

    assert desk.waiting.snapshot(listed=set()) == {}


def test_a_dialog_with_several_questions_shows_the_first_and_counts_the_rest(desk):
    questions = [{"question": "Where does\n it run?", "options": [{"label": "Cloud"}, {"label": "Here"}]}, {"question": "When?"}]
    desk.send(tool("PreToolUse", "AskUserQuestion", "q", tool_input={"questions": questions}))

    shown = desk.after(5)

    assert (shown["text"], shown["options"], shown["more"]) == ("Where does it run?", ["Cloud", "Here"], 1)


@pytest.mark.parametrize("tool_input", [None, "text", {}, {"questions": "?"}, {"questions": [None]}, {"questions": [{"options": [7, {}]}]}])
def test_a_question_of_an_unknown_shape_still_shows_that_one_waits(desk, tool_input):
    desk.send(tool("PreToolUse", "AskUserQuestion", "q", tool_input=tool_input))

    shown = desk.after(5)

    assert (shown["kind"], shown["text"], shown["options"]) == ("question", "", [])


def test_long_text_is_cut_before_it_reaches_every_dashboard(desk):
    desk.send(tool("PreToolUse", "ExitPlanMode", "p", tool_input={"plan": "# Plan: " + "word " * 500, "planFilePath": "/Users/dev/plan.md"}))

    shown = desk.after(5)

    assert len(shown["text"]) == 300 and shown["text"].endswith("…") and "/Users" not in json.dumps(shown)


def test_codex_asks_through_its_own_tool():
    desk = Desk(CodexHooks(read_index=lambda: ""))
    question = {"id": "db", "header": "Store", "question": "Which database?", "options": [{"label": "SQLite", "description": ""}]}

    desk.send(tool("PreToolUse", "request_user_input", "call", tool_input={"questions": [question]}))
    assert desk.after(5)["text"] == "Which database?"
    desk.send(tool("PostToolUse", "request_user_input", "call"))

    assert desk.after(0) is None
