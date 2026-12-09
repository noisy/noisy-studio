"""Proof of concept: talk to a coding conversation through Grok realtime voice.

You speak with Grok (xAI realtime speech-to-speech, ~1 s replies). Grok
knows the conversation's recent history and answers what it can; for
anything that needs the code or the disk it asks the Claude agent with the
`ask_agent` tool. The agent's answers flow back into Grok, which tells you.

While it runs, the daemon hands Grok the mic and the conversation's voice
(POST /realtime/route): it transcribes nothing and settles the
conversation's speech as relayed - nothing is muted, so the dashboard shows
a live session, not a mute. The daemon's own mic mute still silences Grok. The
route is kept alive by the stats heartbeat and handed back on exit; if this
script dies, the daemon takes the mic back within seconds. Use a headset:
there is no echo cancellation.

    uv run python scripts/realtime_poc.py                 # the active conversation
    uv run python scripts/realtime_poc.py --agent mri     # by label or id
    uv run python scripts/realtime_poc.py --brief notes.md --minutes 20

Research behind it: ~/noisy-labs/research/2026-12-09-grok-realtime-coding-agent/.
Cost: server VAD bills the whole open session, $0.08/min ($4.80/h).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import queue
import signal
import sys
import threading
import time
from pathlib import Path

import httpx
import sounddevice as sd
from websockets.sync.client import connect

from noisy_studio import credentials

REALTIME_URL = "wss://api.x.ai/v1/realtime?model=grok-voice-3.0"
DAEMON = f"http://127.0.0.1:{os.environ.get('NOISY_STUDIO_LISTENER_PORT', '7765')}"
MIC_RATE, OUT_RATE = 16_000, 24_000
MIC_BLOCK = MIC_RATE // 10  # 100 ms per append, as the guide suggests
USD_PER_MINUTE = 0.08
FALLBACK_VOICE = "eve"  # xAI's default; used when the conversation has no voice yet
HISTORY_ITEMS = 40
IDLE_CLOSE_SECONDS = 300
AGENT_POLL_SECONDS = 1.0
# The daemon restarting or gone: end the paid session instead of talking into nothing.
DAEMON_GONE_SECONDS = 10.0
# A reply request sent while one is in progress, or right after it ends,
# is dropped silently (measured 2026-12-09) - wait this long after one ends.
REPLY_SETTLE_SECONDS = 0.8
REPLY_START_TIMEOUT_SECONDS = 2.5
ASK_LIMIT_PER_MINUTE = 4
# Overflowing the context (~400k characters measured) loses its start
# silently, so the seed is capped well below that.
SEED_MAX_CHARS = 250_000
# The API reports no context use (usage is always 0, in every turn mode -
# measured), so the front estimates it from the text it knows went in. The
# window is ~128k tokens: recall held at 400k characters and failed at 600k
# (mostly English, ~4 chars/token). Audio may cost more than its transcript,
# so this is a floor, not a reading.
CONTEXT_LIMIT_TOKENS = 128_000
CHARS_PER_TOKEN = 3.0  # Polish costs more tokens per character than English: err high
STATS_REPORT_SECONDS = 3.0

INSTRUCTIONS = """## Rola
Jesteś Grokiem, szybkim głosowym rozmówcą Krzysztofa. Za tobą pracuje agent programistyczny
Claude Code w rozmowie „{label}”: ma dostęp do kodu, dysku i narzędzi. Ty nie masz.

## Jak pracujesz
- Odpowiadasz sam, jeśli odpowiedź wynika z kontekstu rozmowy, który dostałeś.
- Gdy pytanie wymaga sprawdzenia kodu, plików, stanu pracy albo czegoś, czego nie wiesz na pewno,
  powiedz krótko, że pytasz agenta, i wywołaj narzędzie ask_agent. Nie zgaduj.
- Po wyniku ask_agent nie powtarzaj, że pytasz - już to powiedziałeś. Rozmawiaj dalej albo czekaj.
- Polecenia dla agenta („zrób…”, „sprawdź…”, „popraw…”) też przekazujesz przez ask_agent.
- Wiadomość zaczynająca się od [Od agenta Claude] nie pochodzi od Krzysztofa: to odpowiedź agenta.
  Przekaż ją Krzysztofowi własnymi słowami, krótko, i bądź gotów rozmawiać o niej dalej.

## Styl
Po polsku, naturalnie, krótko: jedno do trzech zdań, chyba że Krzysztof prosi o więcej.
Nie czytaj ścieżek plików ani kodu znak po znaku.
"""

ASK_AGENT_TOOL = {
    "type": "function",
    "name": "ask_agent",
    "description": "Przekaż pytanie albo polecenie agentowi Claude, który ma dostęp do kodu i dysku. "
                   "Odpowiedź przyjdzie później jako wiadomość [Od agenta Claude].",
    "parameters": {"type": "object", "properties": {
        "question": {"type": "string", "description": "Pełne, samodzielne pytanie lub polecenie po polsku."}},
        "required": ["question"]},
}

RELAY = ("[GROK REALTIME] Krzysztof rozmawia teraz głosowo z asystentem Grok (realtime), który zna tę "
         "rozmowę. Grok przekazuje w jego imieniu: «{question}». Sprawdź w kodzie lub na dysku, jeśli "
         "trzeba, i odpowiedz przez speak: konkretnie, z faktami, do około sześciu zdań. Grok przekaże "
         "to Krzysztofowi i będzie z nim o tym dalej rozmawiał.")


def log(who: str, text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {who:>6} │ {text}", flush=True)


# ------------------------------------------------------------------ daemon
class Daemon:
    def __init__(self) -> None:
        self.http = httpx.Client(base_url=DAEMON, timeout=5)

    def status(self) -> dict:
        return self.http.get("/status").raise_for_status().json()

    def post(self, path: str, body: dict) -> httpx.Response:
        return self.http.post(path, json=body)

    def utterances(self, agent: str) -> list[dict]:
        return self.http.get("/utterances", params={"agent": agent}).raise_for_status().json()["utterances"]


def pick_conversation(status: dict, wanted: str) -> tuple[str, str]:
    labels = status.get("agent_labels") or {}
    if not wanted:
        agent = status.get("active_agent") or ""
        return agent, labels.get(agent, agent)
    for agent in status.get("agents") or {}:
        label = labels.get(agent, "")
        if wanted in (agent, label) or wanted.lower() in label.lower():
            return agent, label or agent
    sys.exit(f"No conversation matches {wanted!r}. Known: {sorted(labels.values())}")


def history_text(utterances: list[dict]) -> str:
    lines = []
    for u in utterances[-HISTORY_ITEMS:]:
        text = (u.get("text") or "").strip()
        if not text or u.get("role") not in ("user", "claude"):
            continue
        lines.append(f"{'Krzysztof' if u['role'] == 'user' else 'Agent Claude'}: {text}")
    return "\n".join(lines)


# ------------------------------------------------------------------ audio
class Speaker:
    """Plays Grok's PCM; flush() stops it at once (barge-in)."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._lock = threading.Lock()
        self._stream = sd.RawOutputStream(samplerate=OUT_RATE, channels=1, dtype="int16", callback=self._fill)
        self._stream.start()

    def _fill(self, outdata, frames, _time, _status) -> None:
        need = frames * 2
        with self._lock:
            chunk = bytes(self._buffer[:need])
            del self._buffer[:need]
        outdata[:len(chunk)] = chunk
        outdata[len(chunk):] = b"\x00" * (need - len(chunk))

    def play(self, pcm: bytes) -> None:
        with self._lock:
            self._buffer.extend(pcm)

    def flush(self) -> None:
        with self._lock:
            self._buffer.clear()

    @property
    def busy(self) -> bool:
        with self._lock:
            return bool(self._buffer)

    def close(self) -> None:
        self._stream.stop()
        self._stream.close()


# ------------------------------------------------------------------ session
class RealtimeFront:
    def __init__(self, daemon: Daemon, agent: str, label: str, seed: str, effort: str,
                 voice: str, half_duplex: bool) -> None:
        self.daemon, self.agent, self.label = daemon, agent, label
        self.half_duplex = half_duplex
        self.mic_muted = False  # the daemon's mute button: Grok hears silence
        self.voice = voice
        self.ws = connect(REALTIME_URL, additional_headers={"Authorization": f"Bearer {credentials.api_key()}"},
                          open_timeout=10, max_size=None)
        self.speaker = Speaker()
        self.started = time.monotonic()
        self.last_speech = time.monotonic()
        self.reply_active = False
        self.reply_ended_at = 0.0
        self.user_speaking = False
        self.updates: queue.Queue[str] = queue.Queue()
        self.asks: list[float] = []
        self.relay_seq = 0
        self.context_chars = 0
        self.relays_started: set[str] = set()
        self.closed = threading.Event()
        self._mic: queue.Queue[bytes] = queue.Queue()
        self._send({"type": "session.update", "session": {
            "instructions": INSTRUCTIONS.format(label=label),
            "voice": voice,
            "turn_detection": {"type": "server_vad"},
            "reasoning": {"effort": effort},
            "tools": [ASK_AGENT_TOOL],
            "audio": {"input": {"format": {"type": "audio/pcm", "rate": MIC_RATE}},
                      "output": {"format": {"type": "audio/pcm", "rate": OUT_RATE}}},
        }})
        self.count(INSTRUCTIONS.format(label=label) + json.dumps(ASK_AGENT_TOOL, ensure_ascii=False))
        if seed:
            self._item("system", "Kontekst rozmowy, którą znasz (nie odpowiadaj na to, po prostu pamiętaj):\n\n" + seed)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._pump_mic, daemon=True).start()

    # -- wire
    def _send(self, event: dict) -> None:
        self.ws.send(json.dumps(event))

    def count(self, text: str) -> None:
        self.context_chars += len(text)

    @property
    def context_tokens(self) -> int:
        return round(self.context_chars / CHARS_PER_TOKEN)

    def _item(self, role: str, text: str) -> None:
        self.count(text)
        self._send({"type": "conversation.item.create", "item": {
            "type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}})

    def send_mic(self, pcm: bytes) -> None:
        """Called from the audio callback: never block it on the network."""
        if self.mic_muted or (self.half_duplex and self.speaker.busy):
            # Muted on the dashboard, or speakers instead of a headset (Grok
            # must not hear itself): send silence, keep the stream going.
            pcm = b"\x00" * len(pcm)
        self._mic.put(pcm)

    def _pump_mic(self) -> None:
        while not self.closed.is_set():
            try:
                pcm = self._mic.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._send({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm).decode()})
            except Exception:  # noqa: BLE001 - the reader reports the closed connection
                return

    def _read(self) -> None:
        try:
            for message in self.ws:
                if isinstance(message, bytes):
                    continue
                self._on(json.loads(message))
        except Exception as error:  # noqa: BLE001 - report and end the run
            log("error", f"realtime connection ended: {error}")
        self.closed.set()

    def _on(self, ev: dict) -> None:
        kind = ev.get("type", "")
        if kind == "input_audio_buffer.speech_started":
            self.user_speaking = True
            self.last_speech = time.monotonic()
            self.speaker.flush()  # barge-in: stop Grok at once
        elif kind == "session.updated":
            granted = (ev.get("session") or {}).get("voice")
            if granted and granted.lower() != self.voice.lower():
                # An unknown voice id is not an error: xAI silently swaps in another voice.
                log("note", f"voice {self.voice} unavailable in realtime - Grok speaks as {granted}")
        elif kind == "input_audio_buffer.speech_stopped":
            self.user_speaking = False
        elif kind == "conversation.item.input_audio_transcription.completed":
            self.count(ev.get("transcript", ""))
            log("Ty", ev.get("transcript", ""))
        elif kind == "response.created":
            self.reply_active = True
            tag = ((ev.get("response") or {}).get("metadata") or {}).get("relay")
            if tag:
                self.relays_started.add(tag)
        elif kind == "response.done":
            self.reply_active = False
            self.reply_ended_at = time.monotonic()
        elif kind in ("response.output_audio.delta", "response.audio.delta"):
            self.speaker.play(base64.b64decode(ev.get("delta", "")))
        elif kind == "response.output_audio_transcript.done":
            self.count(ev.get("transcript", ""))
            log("Grok", ev.get("transcript", ""))
        elif kind == "response.function_call_arguments.done":
            self._on_tool(ev)
        elif kind == "error":
            log("error", json.dumps(ev.get("error"), ensure_ascii=False)[:300])

    def _on_tool(self, ev: dict) -> None:
        now = time.monotonic()
        self.asks = [t for t in self.asks if now - t < 60]
        try:
            question = json.loads(ev.get("arguments") or "{}").get("question", "").strip()
        except ValueError:
            question = ""
        if ev.get("name") != "ask_agent" or not question:
            result = {"status": "error", "reason": "unknown tool or empty question"}
        elif len(self.asks) >= ASK_LIMIT_PER_MINUTE:
            result = {"status": "refused", "reason": "too many questions this minute - answer from context"}
        else:
            self.asks.append(now)
            log("→Claude", question)
            sent = self.daemon.post("/conversation-message", {"agent": self.agent, "text": RELAY.format(question=question)})
            result = {"status": "sent" if sent.status_code == 200 else "failed",
                      "note": "Agent pracuje; odpowiedź przyjdzie jako wiadomość [Od agenta Claude]."}
        output = json.dumps(result, ensure_ascii=False)
        self.count((ev.get("arguments") or "") + output)
        # A tool result starts Grok's next reply by itself (measured).
        self._send({"type": "conversation.item.create", "item": {
            "type": "function_call_output", "call_id": ev.get("call_id"), "output": output}})

    # -- agent answers flow in
    def deliver_updates(self) -> None:
        """Inject one waiting agent message when Grok is quiet, and ask for a reply."""
        if self.updates.empty() or self.reply_active or self.user_speaking or self.speaker.busy:
            return
        if time.monotonic() - self.reply_ended_at < REPLY_SETTLE_SECONDS:
            return
        text = self.updates.get()
        # As a labelled USER message: a system item is taken as background
        # and Grok answers "still waiting" instead of relaying it (measured).
        self._item("user", f"[Od agenta Claude] {text}")
        self.relay_seq += 1
        tag = str(self.relay_seq)
        for _attempt in range(2):
            asked = time.monotonic()
            # Tagged, so a reply started by something else cannot count as this one.
            self._send({"type": "response.create", "response": {"metadata": {"relay": tag}}})
            while time.monotonic() - asked < REPLY_START_TIMEOUT_SECONDS:
                if tag in self.relays_started:
                    return
                time.sleep(0.05)
        log("note", "Grok did not voice the agent's message; it stays in its context")

    def minutes(self) -> float:
        return (time.monotonic() - self.started) / 60

    def cost(self) -> str:
        return (f"{self.minutes():.1f} min ≈ ${self.minutes() * USD_PER_MINUTE:.2f}, "
                f"context ≈ {self.context_tokens / 1000:.0f}k of {CONTEXT_LIMIT_TOKENS // 1000}k tokens (estimate)")

    def stats(self) -> dict:
        return {"agent": self.agent, "context_tokens": self.context_tokens,
                "context_limit_tokens": CONTEXT_LIMIT_TOKENS, "minutes": round(self.minutes(), 2),
                "cost_usd": round(self.minutes() * USD_PER_MINUTE, 3)}

    def close(self) -> None:
        self.closed.set()
        try:
            self.ws.close()
        except Exception:  # noqa: BLE001
            pass
        self.speaker.close()


def watch_agent(front: RealtimeFront, daemon: Daemon, known: set[int]) -> None:
    """Every second: the daemon's mute, the agent's new answers, and the report
    that doubles as the route's heartbeat. Its own thread, so relaying an
    answer (up to ~5 s of waiting for Grok) can never let the route expire."""
    reachable_at = time.monotonic()
    last_report = 0.0  # report at once
    while not front.closed.is_set():
        try:
            if time.monotonic() - last_report > STATS_REPORT_SECONDS:
                daemon.post("/realtime/stats", front.stats())
                last_report = time.monotonic()
            front.mic_muted = bool(daemon.status().get("muted"))
            utterances = daemon.utterances(front.agent)
            reachable_at = time.monotonic()
            for u in utterances:
                if u["id"] in known or u.get("role") != "claude":
                    continue
                known.add(u["id"])
                text = (u.get("text") or "").strip()
                if text:
                    log("Claude", text)
                    front.updates.put(text)
        except httpx.HTTPError as error:
            log("note", f"daemon unreachable: {error}")
            if time.monotonic() - reachable_at > DAEMON_GONE_SECONDS:
                log("note", "daemon gone - ending the session")
                front.closed.set()
        time.sleep(AGENT_POLL_SECONDS)


# ------------------------------------------------------------------ main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agent", default="", help="conversation label or id (default: the active one)")
    parser.add_argument("--brief", type=Path, help="a written brief from the agent to seed Grok with")
    parser.add_argument("--minutes", type=float, default=30, help="hard cap on the session")
    parser.add_argument("--effort", choices=("none", "high"), default="none")
    parser.add_argument("--voice", default="", help="a realtime voice id (default: the conversation's own voice)")
    parser.add_argument("--half-duplex", action="store_true", help="speakers, not a headset: mute the mic while Grok talks")
    args = parser.parse_args()

    if not credentials.api_key():
        sys.exit("No xAI API key in this config folder (set NOISY_STUDIO_CONFIG_DIR to the dev one).")
    daemon = Daemon()
    status = daemon.status()
    if daemon.post("/conversation-message", {}).status_code == 404:
        sys.exit("The running daemon has no /conversation-message endpoint - restart it from this checkout.")
    agent, label = pick_conversation(status, args.agent)
    voice = args.voice or (status.get("agent_voices") or {}).get(agent) or FALLBACK_VOICE
    if not agent:
        sys.exit("No active conversation - pass --agent.")
    utterances = daemon.utterances(agent)
    seed = history_text(utterances)
    if args.brief:
        seed = args.brief.read_text() + "\n\n## Ostatnia rozmowa\n" + seed
    if len(seed) > SEED_MAX_CHARS:
        sys.exit(f"Context is {len(seed):,} characters; Grok silently loses the start above ~400k. "
                 f"Shorten the brief to under {SEED_MAX_CHARS:,}.")

    def hand_back() -> None:
        try:
            daemon.post("/realtime/route", {"agent": agent, "on": False})
            print("Mic and conversation voice handed back to the daemon.")
        except httpx.HTTPError:
            print("Daemon unreachable - it takes the mic back on its own.")

    print(f"Grok realtime ↔ „{label}”  ({len(seed):,} chars of context, effort {args.effort}, voice {voice}, cap {args.minutes:g} min)")
    print("Use a headset. Ctrl+C ends the session.\n")

    def stop_on_sigterm(*_args) -> None:
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop_on_sigterm)
    signal.signal(signal.SIGHUP, stop_on_sigterm)  # the Terminal window closed
    front = None
    mic = None
    try:
        if daemon.post("/realtime/route", {"agent": agent, "on": True}).status_code == 404:
            sys.exit("The running daemon cannot hand the mic to Grok live (no /realtime/route) - "
                     "restart it from this checkout.")
        front = RealtimeFront(daemon, agent, label, seed, args.effort, voice, args.half_duplex)
        threading.Thread(target=watch_agent, args=(front, daemon, {u["id"] for u in utterances}), daemon=True).start()
        device = status.get("active_input_device") or None
        mic = sd.RawInputStream(samplerate=MIC_RATE, channels=1, dtype="int16", blocksize=MIC_BLOCK, device=device,
                                callback=lambda data, *_: front.send_mic(bytes(data)) if not front.closed.is_set() else None)
        mic.start()
        log("note", f"listening on {device or 'system default'} - talk to Grok")
        last_cost = time.monotonic()
        while not front.closed.is_set():
            front.deliver_updates()
            now = time.monotonic()
            if now - front.started > args.minutes * 60:
                log("note", "session cap reached")
                break
            if now - front.last_speech > IDLE_CLOSE_SECONDS and not front.reply_active:
                log("note", f"no speech for {IDLE_CLOSE_SECONDS // 60} min - closing")
                break
            if now - last_cost > 60:
                log("cost", front.cost())
                last_cost = now
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        if mic is not None:
            mic.stop()
            mic.close()
        if front is not None:
            log("cost", f"session {front.cost()}")
            front.close()
        hand_back()


if __name__ == "__main__":
    main()
