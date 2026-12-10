"""What a realtime provider reports, normalized: adapters translate their wire
events into these, so a LiveSession never sees a provider's dialect."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SpeechStarted:
    """The provider heard the user start speaking (its own VAD)."""


@dataclass(frozen=True)
class SpeechStopped:
    """The provider heard the user stop."""


@dataclass(frozen=True)
class UserTranscript:
    """The provider's transcript of a user turn - the whole turn so far, not a
    delta. A separate recognizer: close to, not exactly, what the model heard.
    Several may arrive per turn (`item_id`) while the user speaks; `final` once
    the provider has finished the turn."""

    text: str
    item_id: str = ""
    final: bool = True


@dataclass(frozen=True)
class AssistantAudio:
    """A chunk of the real-time model's speech, PCM16 mono at the provider's output rate."""

    pcm: bytes


@dataclass(frozen=True)
class AssistantTranscript:
    """The text of one finished reply of the real-time model."""

    text: str


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict = field(default_factory=dict)


@dataclass(frozen=True)
class ReplyStarted:
    """A reply began. `tag` is ours when we asked for it (respond), else None."""

    tag: str | None = None


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class ReplyDone:
    tag: str | None = None
    usage: Usage | None = None  # None when the provider reports nothing real (Grok)


@dataclass(frozen=True)
class ProviderError:
    message: str


@dataclass(frozen=True)
class Closed:
    """The provider session ended (socket closed, cap reached, error)."""

    reason: str


Event = (
    SpeechStarted | SpeechStopped | UserTranscript | AssistantAudio | AssistantTranscript
    | ToolCall | ReplyStarted | ReplyDone | ProviderError | Closed
)
