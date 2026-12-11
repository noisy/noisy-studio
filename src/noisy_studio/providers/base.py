"""Provider contracts for speech synthesis (TTS) and transcription (STT).

The daemon speaks through *whatever provider is active* — Grok today,
OpenAI or a fully local model tomorrow — without the speech pipeline
knowing which. Two rules keep that swap safe:

- Voice identity stays in the daemon: providers receive a voice_id and
  never push voice/speed/language decisions back up the stack.
- Capabilities are explicit: a provider that cannot stream says so, and
  the pipeline falls back to its batch path instead of failing.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from noisy_studio.providers.capabilities import AudioCapabilities

__all__ = [
    "SynthesizedAudio",
    "TTSError",
    "STTError",
    "TTSProvider",
    "STTProvider",
    "STTStreamSession",
]


@dataclass(frozen=True)
class SynthesizedAudio:
    audio: bytes
    content_type: str
    duration_seconds: float


class TTSError(RuntimeError):
    """A provider could not synthesize speech."""


class STTError(RuntimeError):
    """A provider could not transcribe audio."""


@runtime_checkable
class STTStreamSession(Protocol):
    """A live transcription of one utterance (PCM in, partials out)."""

    def send(self, pcm_bytes: bytes) -> None: ...

    def finish(self) -> str:
        """Signal end of audio; block briefly and return the final text."""
        ...

    def abort(self) -> None: ...


class TTSProvider(Protocol):
    name: str  # registry key ("grok", "local", ...)
    label: str  # human wording for status cards ("Grok TTS", "local TTS")
    supports_streaming: bool

    @property
    def capabilities(self) -> AudioCapabilities: ...

    async def synthesize(
        self, text: str, voice_id: str, language: str, speed: float
    ) -> SynthesizedAudio: ...

    async def speak_streaming(
        self,
        text: str,
        voice_id: str,
        language: str,
        speed: float,
        on_first_audio: Callable[[float], None] | None = None,
        on_audio_chunk: Callable[[bytes], None] | None = None,
        on_playback_complete: Callable[[], None] | None = None,
    ) -> None:
        """Synthesize and play as audio arrives. Only called when
        supports_streaming is True. on_playback_complete fires only after
        successful player completion, before transport cleanup. It is not
        a generation-complete or last-chunk notification. Audio normalization
        (including optional safe tail trimming) belongs to the provider."""
        ...

    async def list_voices(self) -> list[dict]: ...

    def cost_usd(self, text_chars: int) -> float: ...


class STTProvider(Protocol):
    name: str
    label: str
    supports_streaming: bool

    @property
    def capabilities(self) -> AudioCapabilities: ...

    def transcribe(self, wav_bytes: bytes, language: str = "", keyterms: Sequence[str] = ()) -> str:
        """The utterance's text. keyterms are words the speech is likely to
        contain (Settings › Audio › Key terms); a provider without biasing
        ignores them."""
        ...

    def open_stream(
        self,
        sample_rate: int,
        language: str,
        on_partial: Callable[[str], None],
        smart_turn: float = 0.0,
        on_turn_end: Callable[[], None] | None = None,
        keyterms: Sequence[str] = (),
    ) -> STTStreamSession | None:
        """A live session, or None when this provider cannot stream —
        the daemon then batches the utterance instead."""
        ...

    def cost_usd(self, audio_seconds: float) -> float: ...

    def streaming_cost_usd(self, audio_seconds: float) -> float: ...
