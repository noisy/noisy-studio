"""Which conversations are stuck until the user answers, and on what.

The daemon feeds every hook signal here (harness/blocking.py) and /status
reports what is open. Nothing here answers or approves anything.

A wait ends with the end of the very tool call that asked. Other calls end
while the question is still on screen (parallel ones, subagents'), so they
prove nothing. Some answers send no event at all - "Tell Claude what to
change" on a plan, for one - and then the agent's next step ends the wait.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Container
from dataclasses import dataclass

from noisy_studio.harness.blocking import Ask, Signal, ToolCall

# A wait shorter than this is not reported: a hook or a host that approves
# calls by itself would flash and beep on every one.
REPORT_AFTER_SECONDS = 1.0
# Calls the model sent together with the question start within seconds of it.
# One that starts later is a new step, so the question has been answered.
NEXT_STEP_AFTER_SECONDS = 10.0
# The session died without a word (its terminal was closed or killed). Long
# enough that a question asked in the evening is still there in the morning.
GIVE_UP_AFTER_SECONDS = 12 * 3600.0


@dataclass(frozen=True)
class _Wait:
    ask: Ask
    call: ToolCall
    since: float


class _Asker:
    """The main agent or one subagent: each can wait on its own dialog."""

    def __init__(self) -> None:
        self.wait: _Wait | None = None
        self.running: dict[str, ToolCall] = {}  # by tool_use_id

    def call_behind(self, request: ToolCall) -> ToolCall:
        """The started call a permission prompt is about: the same input, or,
        when a hook rewrote it, the last call of the same tool."""
        same_tool = [call for call in self.running.values() if call.tool == request.tool]
        same_input = [call for call in same_tool if call.input_hash == request.input_hash]
        return (same_input or same_tool or [request])[-1]


class WaitingForUser:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()  # hook requests come on their own threads
        self._askers: dict[str, dict[str | None, _Asker]] = {}

    def apply(self, conversation: str, participant: str | None, signal: Signal) -> None:
        with self._lock:
            if signal.phase == "everything_over":
                self._askers.pop(conversation, None)
                return
            askers = self._askers.setdefault(conversation, {})
            if signal.phase == "turn_over":
                askers.pop(participant, None)
                return
            if signal.call is not None:
                self._tool(askers.setdefault(participant, _Asker()), signal.phase, signal.call, signal.ask)

    def _tool(self, asker: _Asker, phase: str, call: ToolCall, ask: Ask | None) -> None:
        now, wait = self._clock(), asker.wait
        if phase == "finished":
            asker.running.pop(call.id, None)
            if wait and (wait.call.id == call.id if wait.call.id and call.id else wait.call.tool == call.tool):
                asker.wait = None
            return
        if phase == "started" and call.id:
            asker.running[call.id] = call
        if ask is not None:
            asker.wait = _Wait(ask, asker.call_behind(call) if phase == "asked" else call, now)
        elif wait and now - wait.since >= NEXT_STEP_AFTER_SECONDS:
            asker.wait = None

    def snapshot(self, listed: Container[str]) -> dict[str, dict]:
        """conversation -> what it waits for, for the conversations on the
        list. The one that has waited longest speaks for a conversation."""
        now = self._clock()
        with self._lock:
            waits = {
                conversation: [asker.wait for asker in askers.values() if asker.wait is not None
                               and REPORT_AFTER_SECONDS <= now - asker.wait.since < GIVE_UP_AFTER_SECONDS]
                for conversation, askers in self._askers.items() if conversation in listed
            }
        return {conversation: _report(min(open_waits, key=lambda wait: wait.since))
                for conversation, open_waits in waits.items() if open_waits}


def _report(wait: _Wait) -> dict:
    ask = wait.ask
    return {"kind": ask.kind, "since": wait.since, "text": ask.text, "options": list(ask.options), "more": ask.more}
