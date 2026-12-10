"""What brief_realtime tells the reasoning model: what happened, and what the
real-time window holds, so it can plan the next brief."""

import pytest

from noisy_studio.server import _brief_answer


@pytest.mark.parametrize(("data", "answer"), [
    pytest.param(
        {"delivered": True, "refused": False, "tokens": 1_000, "context_tokens": 5_200, "limit_tokens": 128_000,
         "title": "Right panel"},
        "Briefed «Right panel» into the open real-time session: ~1.0k tokens; it now holds ~5.2k of a ~128k-token"
        " window (4% full).",
        id="delivered"),
    pytest.param(
        {"delivered": False, "refused": False, "tokens": 2_000, "context_tokens": 2_000, "limit_tokens": None,
         "title": "Right panel"},
        "No real-time session is open; kept «Right panel» (~2.0k tokens) for the next one (it will start with ~2.0k"
        " of briefs).",
        id="kept, window not known yet"),
    pytest.param(
        {"delivered": False, "refused": True, "tokens": 40_000, "context_tokens": 5_000, "limit_tokens": 128_000},
        "Not briefed: this is ~40k tokens, about 31% of the window; the window holds ~5.0k of a ~128k-token window"
        " (4% full). Keep only what the talk needs (the relevant part, a summary with paths), or send it again with"
        " large=True if all of it is really needed.",
        id="refused"),
])
def test_the_answer_says_what_happened_and_how_full_the_window_is(data, answer):
    assert _brief_answer(data) == answer


def test_the_tool_states_the_budget_the_daemon_enforces():
    import asyncio

    from noisy_studio import server
    from noisy_studio.realtime import budget

    tools = asyncio.run(server.mcp.list_tools())
    description = next(tool for tool in tools if tool.name == "brief_realtime").description

    assert [f"~{budget.thousands(budget.CONTEXT_LIMIT_TOKENS)} tokens" in description,
            f"~{budget.thousands(budget.LARGE_BRIEF_TOKENS)} tokens" in description,
            f"past {round(budget.BRIEF_CONFIRM_SHARE * 100)}%" in description] == [True, True, True]
