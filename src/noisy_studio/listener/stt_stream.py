"""Per-utterance streaming transcription over the Grok STT websocket.

One session per utterance: opened when VAD detects speech, fed raw PCM
frames while the user talks, closed with audio.done when VAD closes.
Partial transcripts arrive during speech via the on_partial callback.
"""

import json
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import quote_plus

from websockets.sync.client import connect

from noisy_studio import tts
from noisy_studio.providers.base import STTError

STREAM_URL_BASE = "wss://api.x.ai/v1/stt"
CONNECT_TIMEOUT_SECONDS = 5.0
FINISH_TIMEOUT_SECONDS = 10.0
EMPTY_FINISH_TIMEOUT_SECONDS = 1.5
# A chunk ends exactly where the next begins (16.55 + 2.224 = 18.774); the
# slack keeps float error from letting neighbours swallow each other.
BOUNDARY_SLACK_SECONDS = 0.05


class GrokStreamError(STTError):
    """Raised when the streaming STT session cannot be established."""


def _extract_text(payload: dict) -> str:
    for key in ("text", "transcript"):
        if isinstance(payload.get(key), str):
            return payload[key]
    return ""


@dataclass(frozen=True)
class _Segment:
    text: str
    final: bool


class Transcript:
    """One utterance's text, assembled from the server's revisable segments.

    The server sends three tiers, each with a start time: interim guesses
    for the chunk being spoken, a final for each chunk, and a final for the
    whole turn that spans its chunks. A final can move the start its
    interim was guessed at (36.29 -> 36.19), so a final replaces what its
    time span covers - matching by start or by text left the stale guess
    behind and the words came out twice.
    """

    def __init__(self) -> None:
        self._segments: dict[float, _Segment] = {}

    def text(self) -> str:
        return " ".join(self._segments[start].text for start in sorted(self._segments))

    def apply(self, start: float, duration: float, text: str, final: bool) -> None:
        if final:
            self._drop_covered(start, start + duration)
        elif start in self._segments and self._segments[start].final:
            return  # a guess never overwrites a settled chunk
        if text:
            self._segments[start] = _Segment(text, final)

    def replace_all(self, text: str) -> None:
        self._segments = {0.0: _Segment(text, True)}

    def _drop_covered(self, start: float, end: float) -> None:
        for other_start, other in list(self._segments.items()):
            # Every guess made before this final's end is superseded by it;
            # an earlier final goes only when it starts inside this span (a
            # turn final over its chunks), so an empty final never erases one.
            if other.final:
                covered = start - BOUNDARY_SLACK_SECONDS <= other_start < end - BOUNDARY_SLACK_SECONDS
            else:
                covered = other_start < end - BOUNDARY_SLACK_SECONDS
            if covered:
                del self._segments[other_start]


class StreamingSession:
    """A live websocket transcription of a single utterance."""

    def __init__(
        self,
        sample_rate: int,
        language: str,
        on_partial: Callable[[str], None],
        smart_turn: float = 0.0,
        on_turn_end: Callable[[], None] | None = None,
        keyterms: Sequence[str] = (),
    ) -> None:
        query = f"sample_rate={sample_rate}&encoding=pcm&interim_results=true"
        if language:
            query += f"&language={language}"
        # Words the speech is likely to hold: one repeated parameter each.
        query += "".join(f"&keyterm={quote_plus(term)}" for term in keyterms)
        if os.environ.get("NOISY_STUDIO_STT_DEBUG"):
            print(f"[stt-debug] connecting lang={language!r} query={query}", flush=True)
        # smart_turn > 0 asks the server for prosody/semantics-aware end-of-turn
        # detection; it flags speech_final when it judges the thought complete.
        if smart_turn > 0:
            query += f"&smart_turn={smart_turn}"
        try:
            self._ws = connect(
                f"{STREAM_URL_BASE}?{query}",
                additional_headers={"Authorization": f"Bearer {tts._api_key()}"},
                open_timeout=CONNECT_TIMEOUT_SECONDS,
            )
        except Exception as error:
            # The handshake rejection's HTTP body names the actual reason
            # ("Incorrect API key", quota, …) — surface it like batch STT
            # does, or live-mode failures stay undiagnosable one-liners.
            body = getattr(getattr(error, "response", None), "body", b"")
            detail = str(error)
            if body:
                detail += f" — {body[:500].decode(errors='replace')}"
            raise GrokStreamError(
                f"Cannot open streaming STT session: {detail}"
            ) from error

        self._on_partial = on_partial
        self._on_turn_end = on_turn_end
        self._transcript = Transcript()
        self._done = threading.Event()
        threading.Thread(target=self._read_loop, daemon=True).start()

    def send(self, pcm_bytes: bytes) -> None:
        try:
            self._ws.send(pcm_bytes)
        except Exception:
            self._done.set()

    def _read_loop(self) -> None:
        try:
            for message in self._ws:
                if isinstance(message, bytes):
                    continue
                payload = json.loads(message)
                kind = payload.get("type", "")
                if os.environ.get("NOISY_STUDIO_STT_DEBUG"):
                    print(f"[stt-debug] {message}", flush=True)
                if kind == "transcript.partial":
                    text = _extract_text(payload)
                    self._transcript.apply(
                        float(payload.get("start", 0.0)),
                        float(payload.get("duration", 0.0)),
                        text,
                        bool(payload.get("is_final")),
                    )
                    if text:
                        self._on_partial(self._transcript.text())
                    # smart_turn verdict: the model judged the thought complete.
                    if payload.get("speech_final") and self._on_turn_end:
                        self._on_turn_end()
                elif kind == "transcript.done":
                    # done carries no text; the stored segments are the answer.
                    done_text = _extract_text(payload)
                    if done_text and len(done_text) > len(self._transcript.text()):
                        self._transcript.replace_all(done_text)
                    self._done.set()
                    return
                elif kind == "error":
                    self._done.set()
                    return
        except Exception:
            pass
        self._done.set()

    def finish(self) -> str:
        """Signal end of audio and wait for the final transcript.

        If nothing was transcribed yet, don't block the full timeout — an
        empty utterance (noise/silence) may never get a clean final, and the
        card would hang in a live status until then.
        """
        try:
            self._ws.send(json.dumps({"type": "audio.done"}))
        except Exception:
            pass
        timeout = FINISH_TIMEOUT_SECONDS if self._transcript.text() else EMPTY_FINISH_TIMEOUT_SECONDS
        self._done.wait(timeout)
        try:
            self._ws.close()
        except Exception:
            pass
        return self._transcript.text().strip()

    def abort(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass
