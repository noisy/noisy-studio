"""The adapter contract. A provider connects a session; the session takes our
commands and reports normalized events through the callback it was given.

Commands state intent; each adapter maps them onto its own quirks (Grok
drops a reply request made while one runs, OpenAI errors instead; neither
replies by itself after a tool result - probed for Grok; Gemini reconnects
every ~10 minutes). Nothing here may block the caller on the network:
`send_audio` in particular is called from the daemon's capture loop.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from noisy_studio.realtime.events import Event


@dataclass(frozen=True)
class Capabilities:
    input_rate: int  # PCM16 mono the session accepts; the daemon resamples to it
    output_rate: int  # PCM16 mono it speaks
    context_limit_tokens: int
    reports_usage: bool  # real token counts on ReplyDone; else the meter estimates
    bills_open_minutes: bool  # listening (server VAD) is billed per open minute
    usd_per_open_minute: float = 0.0  # list price, for the cost estimate; 0 when billed per token


@dataclass(frozen=True)
class ToolSpec:
    """A function the real-time model may call; parameters are a JSON schema."""

    name: str
    description: str
    parameters: dict


@dataclass(frozen=True)
class SessionConfig:
    instructions: str
    voice: str
    speed: float = 1.0
    seed: str = ""  # what the model should know at the start; never answered
    language: str = ""  # the user's language for transcription ("" = let the provider detect)
    end_silence_ms: int | None = None  # silence that ends the user's turn (None = the provider's default; 0 is zero)
    tools: tuple[ToolSpec, ...] = field(default_factory=tuple)


class ProviderSession(Protocol):
    def send_audio(self, pcm: bytes) -> None:
        """Microphone audio at `Capabilities.input_rate`. Queues; never blocks."""

    def add_context(self, text: str, item_id: str | None = None) -> None:
        """Make text known to the model without asking for a reply. With an
        `item_id`, it can be taken back later (remove_context)."""

    def remove_context(self, item_id: str) -> None:
        """Take back context added with this id: the model no longer has it."""

    def respond(self, tag: str) -> None:
        """Ask for a reply now; ReplyStarted(tag) reports that it began.
        Only called while no reply runs. An adapter whose provider may drop
        the request retries it; LiveSession stops waiting after a while."""

    def tool_result(self, call_id: str, output: str) -> None:
        """Answer a ToolCall. No reply follows by itself: ask with `respond` if one is needed."""

    def cancel(self) -> None:
        """Stop the reply being generated (the user left, or cut in)."""

    def set_listening(self, on: bool) -> None:
        """Server-side speech detection on (owns the mic) or off (parked)."""

    def update(self, *, voice: str | None = None, speed: float | None = None,
               language: str | None = None, instructions: str | None = None,
               end_silence_ms: int | None = None) -> None:
        """Change how it speaks from the next reply on, how it transcribes the
        user (language; "" clears the hint), its instructions, or how long a
        silence ends the user's turn."""

    def close(self) -> None: ...


class RealtimeProvider(Protocol):
    name: str
    capabilities: Capabilities

    def connect(self, config: SessionConfig, on_event: Callable[[Event], None]) -> ProviderSession:
        """Open a session. `on_event` is called from the adapter's own thread."""
