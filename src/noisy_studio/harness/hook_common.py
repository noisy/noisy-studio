"""Pieces shared by hook-based harnesses (Claude Code, Codex).

Both agent systems run the same five lifecycle hooks with the same stdin
shape and the same output contract (JSON on stdout to inject context,
exit 2 with stderr to wake). What differs is identity and capability, and
that lives in each adapter.
"""

from __future__ import annotations

import os
import re

from noisy_studio.harness import message_parts
from noisy_studio.harness.base import Delivery, Moment
from noisy_studio.harness.voice_tag import voice_tag

# Canonical Studio tools, including dev and plugin-namespaced registrations.
IDENTITY_TOOLS = re.compile(
    r"^mcp__[^\s]*noisy[_-]studio[^\s]*__(speak|announce|change_voice|set_speaker_style|acknowledge_delivery|report_task|list_tasks|brief_realtime)$"
)

THINKING = "THINKING…"

WAKE_INSTRUCTION = (
    "Treat this as his next message. Answer it now — aloud via the "
    "noisy-studio speak tool (briefly) and in text."
)
MID_TURN_INSTRUCTION = (
    "If it concerns what you are doing, take it into account; "
    "if it is clearly meant for someone else, say so instead of acting on it."
)
# A long message arrives in parts (#38); until its final part, hold.
PART_WAKE_INSTRUCTION = (
    "This is only part of a longer message the user is still speaking. Do not act "
    "on it or answer it yet: end your turn quietly and wait for the final "
    "part, then answer the whole message."
)
PART_MID_TURN_INSTRUCTION = (
    "This is only part of a longer message the user is still speaking: wait for "
    "the final part before acting on it."
)


def is_identity_tool(tool_name: str) -> bool:
    return bool(IDENTITY_TOOLS.fullmatch(str(tool_name or "")))


def activity_line(payload: dict) -> str:
    """One human line describing a tool call, e.g. 'Edit · App.vue'."""
    tool = str(payload.get("tool_name", "")).strip()
    if not tool:
        return ""
    params = payload.get("tool_input") or {}
    if not isinstance(params, dict):
        params = {}
    if is_identity_tool(tool):
        action = tool.rsplit("__", 1)[-1]
        spoken = str(params.get("text") or "").strip()
        if action in ("speak", "announce") and spoken:
            return f"SPEAKING · „{spoken[:60]}”"
        return action.upper().replace("_", " ")
    path = params.get("file_path") or params.get("path") or params.get("notebook_path")
    if path:
        return f"{tool} · {os.path.basename(str(path))}"
    for key in ("command", "description", "pattern", "query", "prompt"):
        value = str(params.get(key) or "").strip()
        if value:
            return f"{tool} · {value[:70]}"
    return tool


def hook_delivery(messages: list[str], moment: Moment, addressee: str = "") -> Delivery:
    """The hook output contract shared by Claude Code and Codex.

    ``addressee`` is the label of the conversation the user spoke to (#40)."""
    spoken = " ".join(m.strip() for m in messages if m and m.strip())
    system_message = f"🎙️ Voice: „{spoken}”"
    continues = message_parts.awaits_final(messages)
    tag = voice_tag(addressee)
    if moment == "wake":
        instruction = PART_WAKE_INSTRUCTION if continues else WAKE_INSTRUCTION
        return Delivery(
            context=f"{tag} The user said (spoken): {spoken}\n{instruction}",
            system_message=system_message,
            exit_code=2,
        )
    return Delivery(
        context=(
            f"{tag} The user just said (spoken, while you work): {spoken}\n"
            f"{PART_MID_TURN_INSTRUCTION if continues else MID_TURN_INSTRUCTION}"
        ),
        system_message=system_message,
        exit_code=0,
    )
