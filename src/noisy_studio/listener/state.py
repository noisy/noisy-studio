"""Shared, thread-safe state between the audio loop and the HTTP API."""

import threading
import time
import zlib
from collections import deque
from functools import cached_property
from collections.abc import Callable
from dataclasses import asdict, dataclass

from noisy_studio.listener.identity import canonical_identity, fold_by_identity
from noisy_studio.listener.conversations import ConversationRegistry
from noisy_studio.listener.external_speaking import ExternalSpeaking
from noisy_studio.listener.microphone_sample import MicrophoneSample
from noisy_studio.listener.transcript_queue import Transcript, TranscriptQueue
from noisy_studio.listener.history import ConversationHistory
from noisy_studio.harness import message_parts
from noisy_studio.harness.provider import Receipt, Speech
from noisy_studio.listener.character_traits import canonical_character_traits
from noisy_studio.listener.conversation_labels import UNNAMED_CONVERSATION, conversation_label
from noisy_studio.listener import tuning
from noisy_studio.listener.turn_machine import (
    ClipAction, MicState, agent_interrupt, mic_step, turn_state, uses_ptt,
    user_interrupt, user_turn_wait_seconds,
)
from noisy_studio.listener.tuning import (
    MIN_SPEED, MAX_SPEED, REALTIME_DELIVERY_MODES, REALTIME_DELIVERY_OFF,
    REALTIME_DELIVERY_PAUSES as REALTIME_DELIVERY_PAUSES,
)
from noisy_studio.listener.utterance_status import (
    apply_status, in_flight, newest_in_flight, restore_card, set_status, status_code as decode_status,
)
from noisy_studio.listener.vad import DEFAULT_MIC_SENSITIVITY, DEFAULT_MAX_UTTERANCE_MS

EVENT_LOG_SIZE = 300
TAB_SHORTCUT_COUNT = 4  # the tab1..tab4 hotkeys
# Which conversations you hear (the header's AGENTS · OUTPUT group):
# ADHD - every conversation speaks; Focus - only the one the mic is on, the
# others park as unheard until you switch to them.
ADHD, FOCUS = "adhd", "focus"
LISTENING_MODES = (ADHD, FOCUS)
CONVERSATION_MUTED = "conversation muted"
FOCUSED_ELSEWHERE = "focus on another conversation"
# Grok live (the realtime voice front) owns the mic and relays this
# conversation's answers itself, so the daemon neither transcribes nor plays
# them. Not a mute: you still hear the conversation, through Grok.
HANDED_TO_REALTIME = "voice handed to real-time"
# While a real-time session talks through the headset, the other conversations
# wait as unheard (as in Focus) instead of speaking over it.
LIVE_SESSION_ELSEWHERE = "real-time has the speaker"
# The front refreshes its route every few seconds; one silent for this long is
# gone (crashed, killed) and the mic and voice come back to the daemon.
REALTIME_ROUTE_FRESH_SECONDS = 8.0
# Real-time sessions (Settings): how long one nobody talks in stays open - each
# bills while open - and whether the reasoning model hears the live talk.
REALTIME_IDLE_MINUTES_DEFAULT = 10


# On the segmented dials values land on 20-point stops, so the defaults sit
# on a stop too (50 fell between ticks). Sensible starting persona rather than
# everything mid-scale: a little humour, fairly frank, fairly brief, moderately
# talkative — nothing maxed out.
DEFAULT_CHARACTER = {"humor": 20, "honesty": 60, "verbosity": 40, "talkative": 40}
DEFAULT_VOICE = "carina"
# Voice genders (matches the dashboard's voice list): Polish grammar must
# agree with the voice the agent - or a real-time session - speaks with.
FEMALE_VOICES = frozenset({"ara", "aurora", "carina", "celeste", "eve", "iris", "liora", "luna", "ursa"})


def voice_gender(voice: str) -> str:
    return "female" if voice in FEMALE_VOICES else "male"
# Voices handed out exclusively - to agent tabs (#54) and named speakers
# (#22) alike - through the claim ledger. A name's hash only picks the
# starting point; the ledger guarantees no two get the same voice while the
# pool holds out.
VOICE_POOL = (
    "ara", "carina", "eve", "iris", "luna", "celeste", "ursa", "liora", "aurora",
    "altair", "atlas", "kepler", "rex", "cosmo", "helios", "leo", "sirius",
    "castor", "helix", "lumen", "lux", "naksh", "orion", "perseus", "rigel",
    "sal", "zagan", "zenith",
)



def speaker_key(name: str) -> str:
    """Ledger key for a speaker or agent name: case-insensitive, trimmed.

    Viewers speak as their display name ("WootDragon") while the ledger
    once held them lowercased ("wootdragon"); a case-sensitive lookup then
    never found the entry and re-claimed a voice on every reload - the
    second mid-conversation voice change of 2026-09-13. Display casing is
    for reading aloud; identity is case-insensitive.
    """
    return str(name).strip().casefold()


def hash_pick(seed: str, pool: tuple[str, ...]) -> str:
    # crc32, not hash(): stable across daemon restarts (PYTHONHASHSEED).
    return pool[zlib.crc32(seed.encode()) % len(pool)]
# What a new conversation's voice starts at (Settings › Default speed, a
# little faster than the voice's own pace); each conversation keeps its own
# speed in its character afterwards, so changing the default moves no one.
DEFAULT_SPEED = 1.2
DEFAULT_END_SILENCE_MS = 2000
# Real-time sessions have their own, faster rhythm (Krzysztof, 2026-12-10): a
# shorter default, and zero allowed - to be tried out.
DEFAULT_REALTIME_END_SILENCE_MS = 500
# An agent with NO sign of life for this long is shown OFFLINE — never
# deleted (#11). The flip back to online is immediate on the next
# heartbeat, and a brief hiccup must not bounce a tab out of the active
# group (which would scramble its position).
#
# 30s was far too short and produced the "no listener" lie in live use
# (2026-09-05): the two signs of life are the drain heartbeat and the
# activity line, and BOTH go quiet during a single long operation - one
# lengthy tool call, a long think, or an agent speaking a paragraph. A
# 57-second utterance was stamped undelivered while its addressee was
# mid-sentence. With two independent signals a generous window is safe:
# an agent that has neither polled nor reported activity for three
# minutes really is gone.
AGENT_OFFLINE_AFTER_SECONDS = 180.0
DEFAULT_SMART_TURN = 0.0  # 0 = off (pure VAD); 0.5-0.9 = semantic endpointing
# Push-to-talk hold is a LEASE, not a latch: the UI renews it (~2×/s) while
# the button is physically held, so a crashed page or lost connection can
# never leave the daemon stuck recording. Structural safety, not a timer
# guessing at human behavior.
PTT_LEASE_SECONDS = 2.0
# A spoken message no agent picked up within a day is stale: replaying an old
# instruction into a live turn does more harm than leaving it in the history
# as dropped. Without this, undeliverable messages came back on every restart.
PENDING_MAX_AGE_SECONDS = 24 * 3600.0
# A graceful exit waits, at most this long past its time, for speech still
# being recognized: a restart drops it, and the last part of a long message
# (#38) lost that way leaves its agent waiting. Covers a live stream's 10 s
# finish and a queued batch part; a card stuck by a bug cannot hold the exit.
SHUTDOWN_RECOGNITION_GRACE_SECONDS = 30.0
# Talkative-driven silence limits, interpolated between anchors; zero disables nudges.
TALKATIVE_NUDGE_ANCHORS = ((25, 600.0), (50, 300.0), (75, 120.0), (100, 75.0))
# Only nudge agents whose live activity moved recently.
NUDGE_ACTIVITY_FRESH_SECONDS = 30.0


# Statuses of a dictation utterance whose words are not in the app yet.
DICTATION_IN_FLIGHT = ("recording", "transcribing", "dictation — inserting")


# Preparation only detaches a generation. Its returned operation does all I/O.
PrepareStop = Callable[[], Callable[[], None]]


@dataclass(frozen=True)
class InterruptedClip:
    utterance_id: int
    text: str
    resume_agent: str | None


class ListenerState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # Conversations as the harness contract sees them (keys, aliases,
        # listener lease, status). The daemon swaps in a persisted one at
        # boot; tests get an in-memory registry.
        self.conversations = ConversationRegistry()
        # Resolves each conversation's project and repositories off the
        # request path (see workspace.py).
        from noisy_studio.listener.workspace import PlaceTracker
        self.places = PlaceTracker()
        from noisy_studio.listener.provider_usage import ProviderUsage
        self.provider_usage = ProviderUsage()
        from noisy_studio.listener.speech_runtime import SpeechRuntime
        self.speech = SpeechRuntime()
        # Signals every change to the recording/paused/muted flags, so
        # waiters (the playback gate) block on a condition instead of polling.
        self._turn_cond = threading.Condition(self._lock)
        self._transcripts = TranscriptQueue()
        # Notes for an agent that ride along at the end of the next message
        # it receives - never a message (or a wake) of their own; keyed, so the
        # one who left a note can take it back. Not on the user's card.
        self._next_message_notes: dict[str, dict[str, str]] = {}
        # Multi-agent: registered agents by name, and which one is active.
        # Transcripts are only delivered to the active agent (see drain).
        self._agents: dict[str, float] = {}  # name -> last-seen time
        self._agent_labels: dict[str, str] = {}  # name -> human label (rename title)
        # name -> when the agent last BECAME online (offline->online edge).
        # Orders the active tab group: new arrivals join on the right.
        self._agent_activated: dict[str, float] = {}
        # name -> user-pinned position (drag & drop). Within each tab group,
        # pinned agents come first in pinned order; unpinned follow in the
        # group's natural order.
        self._agent_manual_pos: dict[str, int] = {}
        # Narration nudges (#16): when the agent last spoke (speak/announce
        # SUBMITTED — intent counts, playback may lag) and when we last
        # nudged it, so one silence stretch gets exactly one nudge.
        self._agent_last_spoke: dict[str, float] = {}
        self._agent_last_nudge: dict[str, float] = {}
        # When we last LOGGED an idle-skip for a stretch, so the /logs view
        # gets one "waiting on user" line per stretch — NOT the nudge budget,
        # so an agent that resumes work mid-stretch still earns its nudge.
        self._agent_last_idle_log: dict[str, float] = {}
        self._active_agent: str | None = None
        self._paused = False  # transient echo-mute while Claude speaks
        self.microphone_sample = MicrophoneSample()
        self._active_input_device = ""  # what is actually open right now (#41)
        self._user_muted = False  # explicit mute from the dashboard
        self._voice_muted = False  # speaker-side mute: Claude's speech parks as UNHEARD
        # Per-conversation mute: these agents' speech parks as UNHEARD
        # while everyone else keeps talking (#per-tab-mute).
        self._muted_agents: set[str] = set()
        # The conversation Grok live fronts, refreshed by its heartbeat.
        self._realtime_route = ""
        self._realtime_route_at = 0.0
        # Every conversation with a real-time session, the mic's and parked ones:
        # their speech goes to their session, never to the speakers.
        self._live_agents: frozenset[str] = frozenset()
        self._realtime_idle_minutes = REALTIME_IDLE_MINUTES_DEFAULT
        self._realtime_delivery = REALTIME_DELIVERY_OFF
        self._listening_mode = ADHD
        # Cuts the clip on the speakers. The daemon wires in the player;
        # until then (tests, boot) there is nothing to stop.
        self.stop_playback: Callable[[], None] = lambda: None
        # Hands a conversation's speech to its real-time session (agent, text,
        # utterance id) -> taken. The daemon wires in its real-time sessions; until
        # then nothing is.
        self.relay_to_live_session: Callable[[str, str, int], bool] = lambda _agent, _text, _ref: False
        # /speaking is independent of the native player, and it lapses (#214).
        self._external = ExternalSpeaking()
        # Legacy speaking flags span the echo tail. Track which native claim
        # actually started so a cut or a successor claim ends its public turn.
        self._speaking_clip_id: int | None = None
        self._native_agent: str | None = None
        self._playback_paused = False
        self._recording = False
        self._mic_level = 0.0  # live mic RMS 0..1, for the dashboard oscilloscope
        self._activity: dict[str, dict] = {}  # agent -> current tool one-liner
        self._playing_utterance_id = 0  # which card is on the speakers right now
        # id -> reason for clips cut short by the user; the playback thread
        # consumes it when it finishes bookkeeping, so a cut clip can never
        # be relabelled "played" by the code that did not know it was cut.
        self._interrupted: dict[int, str] = {}
        self._latency_ms: dict = {"stt": None, "tts": None}  # last measured
        self._last_recording_end = float("-inf")  # monotonic time of last utterance end
        self._last_transcript_at = 0.0
        self._events: deque[dict] = deque(maxlen=EVENT_LOG_SIZE)
        self._event_seq = 0
        self._utterances = ConversationHistory()
        self._utterance_seq = 0
        self._session_cost_usd = {"user": 0.0, "claude": 0.0}
        # Volume behind the costs: audio seconds transcribed, chars spoken.
        self._usage = {"stt_seconds": 0.0, "tts_chars": 0}
        self._credits_usd: float | None = None
        self._mode = "live"
        self._tts_mode = "live"
        self._end_silence_ms = DEFAULT_END_SILENCE_MS
        self._realtime_end_silence_ms = DEFAULT_REALTIME_END_SILENCE_MS
        self._default_speed = DEFAULT_SPEED
        self._keyterms: list[str] = []
        self._max_utterance_ms = DEFAULT_MAX_UTTERANCE_MS
        self._mic_sensitivity = DEFAULT_MIC_SENSITIVITY
        self._diagnostic_checks: dict | None = None  # live xAI check results
        self._smart_turn = DEFAULT_SMART_TURN
        self._smart_turn_mode = "soft"
        # Global PTT hotkeys (#25): key NAMES from hotkey.KEYCODES, "" = off.
        # Global hotkeys (#104): {action: chord text}. The legacy ptt_*_key
        # views below read hold / toggle / scratch out of this map.
        self._hotkeys: dict[str, str] = {}
        # Actions whose saved shortcut could not be read at boot (#202): off,
        # and shown beside their field until the user picks a key again.
        self.unreadable_hotkeys: dict[str, dict[str, str]] = {}
        # Scratch-my-words (#30 follow-up): set by the cancel hotkey or the
        # /abort-recording endpoint, consumed by the audio loop. It holds
        # who asked, for the log; "" = no request (#208).
        self._recording_abort_reason = ""
        # Graceful shutdown (#35): epoch when the daemon may exit; 0 = no
        # shutdown scheduled. The countdown lives here so /status can render
        # the dashboard banner.
        self._shutdown_at = 0.0
        self._detection_mode = "auto"  # auto (VAD) | ptt (push-to-talk)
        # Dictate anywhere: the running dictation session's number (0 = off).
        # The audio loop stamps utterances it opens meanwhile with it, and
        # their transcripts go to `dictation` (the controller the daemon
        # attaches) instead of to any conversation.
        self._dictation_session = 0
        self.dictation = None
        self._ptt_last_hold = float("-inf")  # monotonic time of last lease renewal
        self._last_ptt_end = float("-inf")
        self._language = ""  # "" = auto-detect
        self._input_device = ""  # "" = system default microphone
        # Character is now PER AGENT: {agent_name: character_dict}. The special
        # key "" holds the character used in single-agent mode (no agents
        # registered) and as the template for a newly seen agent.
        self._characters: dict[str, dict] = {"": self._default_character()}
        # Voice CLAIMS for named speakers: {speaker_name: voice}. A claim is
        # exclusive - two speakers sharing one voice are indistinguishable by
        # ear, which is the whole point of handing them different ones.
        self._voice_claims: dict[str, str] = {}
        self._voice_claims_dirty = False
        # Bubble color per named speaker: chat platforms get their brand
        # color (twitch=purple, youtube=red), everything else the default
        # guest green. A fixed palette, not free RGB - four states the UI
        # styles deliberately beat a color picker nobody calibrates.
        self._speaker_colors: dict[str, str] = {}
        self._speaker_labels: dict[str, str] = {}

    @staticmethod
    def _default_character() -> dict:
        return dict(DEFAULT_CHARACTER) | {"voice": DEFAULT_VOICE, "speed": DEFAULT_SPEED}

    def _character_bucket(self, agent: str | None) -> str:
        # No agent given → use the active agent's bucket, else the shared one.
        key = agent if agent is not None else (self._active_agent or "")
        if key not in self._characters:
            # Seed a new agent from the shared/default character - but NOT
            # its voice: a straight copy gave every new conversation the same
            # voice and face (#54). The voice comes from the same exclusive
            # ledger named speakers use, so tabs are told apart by ear.
            seeded = dict(self._characters[""])
            if key:
                seeded["voice"] = self._claim_voice_locked(key, VOICE_POOL, hash_pick)
                # The speed the default is set to right now - not whatever
                # the shared bucket happened to keep.
                seeded["speed"] = self._default_speed
            self._characters[key] = seeded
        return key

    def character(self, agent: str | None = None) -> dict:
        with self._lock:
            return dict(self._characters[self._character_bucket(agent)])

    def set_character(self, values: dict, agent: str | None = None) -> dict:
        values = canonical_character_traits(values)
        with self._lock:
            key = self._character_bucket(agent)
            char = self._characters[key]
            for trait in DEFAULT_CHARACTER:
                if trait in values:
                    char[trait] = max(0, min(100, int(values[trait])))
            voice = values.get("voice")
            if isinstance(voice, str) and voice.isalpha():
                char["voice"] = voice.lower()
                if key:
                    # The ledger is the record of who sounds like what; a
                    # chosen voice must be claimed there too, or the voice
                    # claimed at seeding stays marked taken while the tab
                    # actually uses another (#54).
                    if self._voice_claims.get(speaker_key(key)) != char["voice"]:
                        self._voice_claims[speaker_key(key)] = char["voice"]
                        self._voice_claims_dirty = True
            if "speed" in values:
                try:
                    char["speed"] = max(MIN_SPEED, min(MAX_SPEED, float(values["speed"])))
                except (TypeError, ValueError):
                    pass
            return dict(char)

    def rehome_default_voice_copies(self, pool: tuple[str, ...] = VOICE_POOL) -> list[str]:
        """Move agent tabs that merely COPIED the shared default voice onto
        exclusive voices (#54 for tabs created before the fix). The shared
        bucket keeps the default. Returns the agents that were moved. Runs
        once at boot after characters are loaded; idempotent afterwards."""
        moved = []
        with self._lock:
            default_voice = self._characters.get("", {}).get("voice", DEFAULT_VOICE)
            present = set(self.conversations.visible_keys()) | set(self._agents)
            seen: set[str] = set()
            for key, char in self._characters.items():
                if not key:
                    continue
                voice = char.get("voice", "")
                # Two reasons to move: a plain copy of the shared default, or
                # a duplicate among the tabs that are actually on the strip.
                duplicate = key in present and voice in seen
                if voice != default_voice and not duplicate:
                    if key in present:
                        seen.add(voice)
                    continue
                self._voice_claims.pop(speaker_key(key), None)  # re-claim from the free set
                free = tuple(v for v in pool if v != default_voice and v not in seen)
                new_voice = self._claim_voice_locked(key, free or pool, hash_pick)
                if new_voice != voice:
                    char["voice"] = new_voice
                    moved.append(key)
                if key in present:
                    seen.add(new_voice)
        return moved

    def all_characters(self) -> dict:
        with self._lock:
            return {k: dict(v) for k, v in self._characters.items()}

    # --- speaker bubble style (color + free title) -------------------------
    #
    # Color stays a FIXED palette - four looks the UI styles deliberately:
    #   normal  the main agent's violet bubble (e.g. the chat moderator)
    #   green   the guest default (plain subagent personas)
    #   purple  Twitch chat viewers
    #   red     YouTube chat viewers
    # "default" is the CLEAR operation, not a fifth look: it drops the entry
    # and the speaker falls back to guest green.
    #
    # The TITLE is free text ("YouTube · someRandomGuy", "Luna - chat agent");
    # an empty label clears it and the UI falls back to "<SPEAKER> · CLAUDE".

    SPEAKER_PALETTE = ("default", "normal", "green", "purple", "red")

    def speaker_colors(self) -> dict[str, str]:
        with self._lock:
            return dict(self._speaker_colors)

    def speaker_labels(self) -> dict[str, str]:
        with self._lock:
            return dict(self._speaker_labels)

    def set_speaker_style(
        self, speaker: str, color: str | None = None, label: str | None = None
    ) -> bool:
        """Set a named speaker's bubble color (palette) and/or free title."""
        speaker = (speaker or "").strip()
        if not speaker:
            return False
        if color is not None and color not in self.SPEAKER_PALETTE:
            return False
        with self._lock:
            if color == "default":
                self._speaker_colors.pop(speaker, None)
            elif color is not None:
                self._speaker_colors[speaker] = color
            if label is not None:
                label = label.strip()[:80]
                if label:
                    self._speaker_labels[speaker] = label
                else:
                    self._speaker_labels.pop(speaker, None)
        return True

    def set_speaker_color(self, speaker: str, color: str) -> bool:
        return self.set_speaker_style(speaker, color=color)

    def load_speaker_styles(self, data: dict) -> None:
        # Two formats on disk: the original flat {speaker: color} and the
        # current {"colors": {...}, "labels": {...}}.
        colors = data.get("colors", data) if isinstance(data, dict) else {}
        labels = data.get("labels", {}) if isinstance(data, dict) else {}
        with self._lock:
            self._speaker_colors = {
                str(k): str(v) for k, v in colors.items()
                if str(v) in self.SPEAKER_PALETTE
            }
            self._speaker_labels = {
                str(k): str(v)[:80] for k, v in labels.items() if str(v).strip()
            }

    # Back-compat alias (older callers/tests).
    def load_speaker_colors(self, colors: dict) -> None:
        self.load_speaker_styles(colors)

    # --- voice claims ----------------------------------------------------
    #
    # A named speaker (subagent persona, chat viewer) must keep ONE voice for
    # its whole life, and no two speakers may share one. Hashing the name
    # alone gives the first property but not the second: over a pool of N
    # voices, two of ~sqrt(N) speakers collide about half the time. So the
    # hash only picks a STARTING POINT and the claim ledger decides.

    def _taken_voices(self) -> set[str]:
        """Voices that are spoken for - claimed, or in use by a LIVE agent.

        Liveness matters: character buckets outlive the sessions that made
        them, and a session that ended months ago must not go on denying its
        voice to someone here now. Only claims are permanent; an agent holds
        a voice for exactly as long as it is around to speak with it. The
        shared "" bucket always counts - that is the voice in use right now.
        """
        now = time.time()
        live = {""} | {
            name
            for name, seen in self._agents.items()
            if now - seen <= AGENT_OFFLINE_AFTER_SECONDS
        }
        # Named speakers (viewers, subagent personas) hold their claim for
        # good - they come back after weeks and must sound the same. An
        # AGENT TAB's claim counts only while the tab is live: a dormant or
        # closed session must not squat on a voice (#54 made tab voices
        # ledger claims too).
        # A tab that is on the strip (visible in the registry) holds its
        # voice even between heartbeats - at boot nobody has polled yet, and
        # two restored tabs must not be handed the same voice. Only a tab the
        # user closed, or a session long gone from the registry, lets go.
        present = live | set(self.conversations.visible_keys())
        agents = {speaker_key(k) for k in self._characters} | {speaker_key(k) for k in self._agents}
        present_keys = {speaker_key(k) for k in present}
        taken = {
            voice for name, voice in self._voice_claims.items()
            if name not in agents or name in present_keys
        }
        taken.update(
            char.get("voice", "")
            for name, char in self._characters.items()
            if name in live
        )
        return taken

    def take_voice_claims_dirty(self) -> bool:
        """True once after the ledger changes - lets the caller persist it."""
        with self._lock:
            dirty, self._voice_claims_dirty = self._voice_claims_dirty, False
            return dirty

    def voice_claims(self) -> dict[str, str]:
        with self._lock:
            return dict(self._voice_claims)

    def load_voice_claims(self, claims: dict, pool: tuple[str, ...] = VOICE_POOL) -> None:
        """Restore claims from disk, keeping the ledger self-consistent.

        A name whose voice duplicates an earlier entry used to be DROPPED,
        so it re-claimed from scratch at its next speak and drew whatever was
        free - a regular's voice changed mid-stream (2026-09-13). Duplicates
        are now RE-HOMED onto a free pool voice, deterministically, so the
        entry survives the reload; only once the pool is exhausted does a
        duplicate keep its (shared) voice. The check is case-insensitive.
        """
        with self._lock:
            # Fold first (#107): a session that appears under both its id
            # and its transcript path is ONE speaker, and leaving the twin
            # in place is what made a duplicate - and therefore a re-home -
            # inevitable on every single load.
            claims, collapsed = fold_by_identity(
                {k: v for k, v in claims.items() if isinstance(v, str)}
            )
            if collapsed:
                self._voice_claims_dirty = True
            seen: set[str] = set()
            for raw_name, voice in claims.items():
                if not (isinstance(voice, str) and voice.isalpha()):
                    continue
                name = speaker_key(canonical_identity(raw_name))
                if name in self._voice_claims:
                    continue  # a case variant of a name already restored: first one wins
                voice = voice.lower()
                if voice in seen:
                    free = tuple(v for v in pool if v not in seen)
                    if free:
                        voice = hash_pick(str(name), free)
                        self._voice_claims_dirty = True
                self._voice_claims[name] = voice
                seen.add(voice)

    def claim_voice(self, name: str, pool: tuple[str, ...], hash_pick) -> str:
        """The voice for `name`, claiming a free one on first sight.

        Stable: a name already in the ledger always gets the same answer.
        Exclusive while the pool holds out; once every voice is claimed the
        ledger stops being able to help and we fall back to the plain hash,
        because a duplicate voice still beats no voice at all.
        """
        with self._lock:
            return self._claim_voice_locked(name, pool, hash_pick)

    def _claim_voice_locked(self, name: str, pool: tuple[str, ...], hash_pick) -> str:
        key = speaker_key(name)
        claimed = self._voice_claims.get(key)
        if claimed:
            return claimed
        free = [v for v in pool if v not in self._taken_voices()]
        voice = hash_pick(key, tuple(free)) if free else hash_pick(key, pool)
        self._voice_claims[key] = voice
        self._voice_claims_dirty = True
        return voice

    def set_voice_claim(self, name: str, voice: str, pool: tuple[str, ...]) -> str:
        """Move `name` onto `voice` by request. Returns the outcome.

        "ok" | "unknown" (not a voice we can hand out) | "taken" (someone
        else holds it - first come, first served, no stealing).
        """
        voice = str(voice).strip().lower()
        name = speaker_key(name)
        with self._lock:
            if voice not in pool:
                return "unknown"
            if self._voice_claims.get(name) == voice:
                return "ok"
            if voice in self._taken_voices():
                return "taken"
            self._voice_claims[name] = voice
            self._voice_claims_dirty = True
            return "ok"

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    def set_mode(self, mode: str) -> None:
        with self._lock:
            self._mode = mode

    @property
    def tts_mode(self) -> str:
        with self._lock:
            return self._tts_mode

    def set_tts_mode(self, mode: str) -> None:
        with self._lock:
            self._tts_mode = mode

    def apply_tuning(self, patch: dict) -> None:
        """Publish the validated, persisted fields together under the audio lock."""
        with self._lock:
            for field in tuning.FIELDS:
                if field in patch:
                    setattr(self, "_" + field, patch[field])
            if "hotkeys" in patch:
                self._hotkeys = dict(patch["hotkeys"])

    @property
    def max_utterance_ms(self) -> int:
        with self._lock:
            return self._max_utterance_ms

    def set_max_utterance_ms(self, value: int) -> int:
        with self._lock:
            self._max_utterance_ms = tuning.max_utterance_ms(value)
            return self._max_utterance_ms

    @property
    def end_silence_ms(self) -> int:
        with self._lock:
            return self._end_silence_ms

    def set_end_silence_ms(self, value: int) -> int:
        with self._lock:
            self._end_silence_ms = tuning.end_silence_ms(value)
            return self._end_silence_ms

    @property
    def realtime_end_silence_ms(self) -> int:
        """The pause that ends your turn in a real-time session (Auto has its own)."""
        with self._lock:
            return self._realtime_end_silence_ms

    def set_realtime_end_silence_ms(self, value: int) -> int:
        with self._lock:
            self._realtime_end_silence_ms = tuning.realtime_end_silence_ms(value)
            return self._realtime_end_silence_ms

    @property
    def keyterms(self) -> list[str]:
        """Words recognition should expect, for every conversation."""
        with self._lock:
            return list(self._keyterms)

    def set_keyterms(self, values: object) -> list[str]:
        with self._lock:
            self._keyterms = tuning.keyterms(values)
            return list(self._keyterms)

    @property
    def default_speed(self) -> float:
        """The speed a new conversation starts at; each keeps its own after."""
        with self._lock:
            return self._default_speed

    def set_default_speed(self, value: float) -> float:
        with self._lock:
            self._default_speed = tuning.default_speed(value)
            return self._default_speed

    def set_diagnostic_checks(self, checks: dict | None) -> None:
        """Live per-endpoint xAI check results (partial while running) —
        the dashboard polls these to show verdicts landing one by one."""
        with self._lock:
            self._diagnostic_checks = (
                {name: dict(result) for name, result in checks.items()}
                if checks is not None
                else None
            )

    @property
    def diagnostic_checks(self) -> dict | None:
        with self._lock:
            if self._diagnostic_checks is None:
                return None
            return {name: dict(r) for name, r in self._diagnostic_checks.items()}

    @property
    def mic_sensitivity(self) -> int:
        with self._lock:
            return self._mic_sensitivity

    def set_mic_sensitivity(self, value: int) -> int:
        with self._lock:
            self._mic_sensitivity = tuning.mic_sensitivity(value)
            return self._mic_sensitivity

    @property
    def smart_turn(self) -> float:
        with self._lock:
            return self._smart_turn

    def set_smart_turn(self, value: float) -> float:
        with self._lock:
            self._smart_turn = tuning.smart_turn(value)
            return self._smart_turn

    @property
    def language(self) -> str:
        with self._lock:
            return self._language

    def set_language(self, language: str) -> str:
        with self._lock:
            self._language = language
            return self._language

    @property
    def input_device(self) -> str:
        with self._lock:
            return self._input_device

    def set_input_device(self, name: str) -> str:
        with self._lock:
            self._input_device = tuning.input_device(name)
            return self._input_device

    @property
    def active_input_device(self) -> str:
        with self._lock:
            return self._active_input_device

    def set_active_input_device(self, name: str) -> None:
        with self._lock:
            self._active_input_device = str(name)

    @property
    def detection_mode(self) -> str:
        with self._lock:
            return self._detection_mode

    def set_detection_mode(self, mode: str) -> str:
        with self._lock:
            if mode in ("auto", "ptt"):
                self._detection_mode = mode
            return self._detection_mode

    @property
    def dictation_session(self) -> int:
        with self._lock:
            return self._dictation_session

    def set_dictation_session(self, session: int) -> None:
        with self._lock:
            self._dictation_session = session

    def refresh_ptt_hold(self) -> bool:
        with self._lock:
            now = time.monotonic()
            newly_held = now - self._ptt_last_hold >= PTT_LEASE_SECONDS
            self._ptt_last_hold = now
            self._turn_cond.notify_all()
            return newly_held

    def release_ptt(self) -> None:
        with self._lock:
            self._last_ptt_end = max(
                self._last_ptt_end,
                min(time.monotonic(), self._ptt_last_hold + PTT_LEASE_SECONDS),
            )
            self._ptt_last_hold = float("-inf")
            self._turn_cond.notify_all()

    @property
    def ptt_held(self) -> bool:
        with self._lock:
            return self._ptt_held_locked()

    def _ptt_held_locked(self) -> bool:
        return time.monotonic() - self._ptt_last_hold < PTT_LEASE_SECONDS

    @property
    def smart_turn_mode(self) -> str:
        with self._lock:
            return self._smart_turn_mode

    @property
    def shutdown_at(self) -> float:
        with self._lock:
            return self._shutdown_at

    def schedule_shutdown(self, delay_seconds: float) -> float:
        with self._lock:
            self._shutdown_at = time.time() + max(0.0, delay_seconds)
            return self._shutdown_at

    def claim_scheduled_shutdown(self) -> bool:
        """Serialize the last idle check with submit and the speaker handoff.

        A paused clip does not hold the exit (#214): it makes no sound and
        may never be resumed. It parks as unheard, to replay after the restart.
        """
        with self.speech.admission, self._lock:
            if not self._shutdown_at or time.time() < self._shutdown_at:
                return False
            playing = self._speaking_clip_id is not None and not self._playback_paused
            if self._recording or playing or self._external.live(time.monotonic()):
                return False
            if time.time() < self._shutdown_at + SHUTDOWN_RECOGNITION_GRACE_SECONDS and any(
                u.get("role") == "user" and u.get("status_code") in ("recording", "transcribing")
                for u in self._utterances
            ):
                return False
            if self._speaking_clip_id is not None and self._speaking_clip_id == self._playing_utterance_id:
                self._interrupt_playing_locked("daemon restarted", None, "unheard", self._active_agent)
            self.speech.close_admission()
            return True

    def postpone_shutdown(self, seconds: float) -> float:
        """Push a scheduled shutdown further out; no-op when none is set."""
        with self._lock:
            if self._shutdown_at:
                self._shutdown_at += max(0.0, seconds)
            return self._shutdown_at

    def cancel_shutdown(self) -> None:
        with self._lock:
            self._shutdown_at = 0.0

    @property
    def hotkeys(self) -> dict[str, str]:
        with self._lock:
            return dict(self._hotkeys)

    def set_hotkeys(self, patch: dict[str, str]) -> dict[str, str]:
        """Merge {action: chord text}. "" is kept as an explicit OFF: the user
        cleared it on purpose, so a default must not refill it at boot."""
        with self._lock:
            for action, text in patch.items():
                self._hotkeys[action] = str(text or "")
            return dict(self._hotkeys)

    def fill_default_hotkeys(self, defaults: dict[str, str]) -> None:
        """Actions the user never touched get the default (boot only)."""
        with self._lock:
            for action, chord in defaults.items():
                self._hotkeys.setdefault(action, chord)

    @property
    def ptt_hold_key(self) -> str:
        with self._lock:
            return self._hotkeys.get("hold", "")

    @property
    def ptt_toggle_key(self) -> str:
        with self._lock:
            return self._hotkeys.get("toggle", "")

    @property
    def ptt_cancel_key(self) -> str:
        with self._lock:
            return self._hotkeys.get("scratch", "")

    def set_ptt_keys(
        self, hold: str | None, toggle: str | None, cancel: str | None = None
    ) -> tuple[str, str, str]:
        patch = {}
        if hold is not None:
            patch["hold"] = hold
        if toggle is not None:
            patch["toggle"] = toggle
        if cancel is not None:
            patch["scratch"] = cancel
        self.set_hotkeys(patch)
        return self.ptt_hold_key, self.ptt_toggle_key, self.ptt_cancel_key

    def tab_shortcuts(self) -> dict[str, int]:
        """Which conversation each tabN hotkey reaches: the visible ones in
        their stable registry order, numbered from 1. The dashboard shows
        these numbers, so the list's sections never change what a key does.

        A conversation with its own talk key is skipped (talk_keys.py): its
        own key wins, and the positional keys go to those without one."""
        registry = getattr(self, "conversations", None)
        keys = (
            [k for k in registry.visible_keys() if not registry.talk_key(k)]
            if registry is not None
            else []
        )
        return {key: number for number, key in enumerate(keys[:TAB_SHORTCUT_COUNT], start=1)}

    def talk_to_conversation(self, presented: str) -> bool:
        """A conversation's own talk key: hand it the mic wherever it sits.
        A closed (hidden) conversation comes back as itself - the user
        reached for it on purpose. False when the registry does not know it."""
        registry = self.conversations
        key = registry.resolve(presented)
        conversation = registry.get(key) if key else None
        if conversation is None:
            return False
        if conversation.hidden or key not in self.agents:
            registry.unhide(key)
            self.register_agent(key, conversation.label())
        return self.set_active_agent(key) == key

    def talk_to_tab(self, index: int) -> bool:
        """The tabN hotkey: hand the mic to the conversation numbered index.
        False when there is no such conversation."""
        key = next((k for k, n in self.tab_shortcuts().items() if n == index), None)
        if key is None:
            return False
        return self.set_active_agent(key) == key

    def request_recording_abort(self, reason: str = "cancel request") -> int:
        """Scratch the turn in progress; ``reason`` names who asked, for the log.

        The capture scratches a turn it is still recording. Once recording
        ended, the words may still be in recognition: that card is cancelled
        here and now, so its words never reach the agent (#27). Returns the
        id of a card cancelled here, or 0 when the capture will do it."""
        reason = reason or "cancel request"
        with self._lock:
            card = None if self._recording else newest_in_flight(self._utterances)
            if card is None:
                self._recording_abort_reason = reason
                return 0
            self._add_event_locked("cancelled", f"utterance {card['id']} scratched — {reason}")
            self._update_utterance_locked(card["id"], status="cancelled by you", status_code="cancelled")
            return card["id"]

    @property
    def recording_abort_pending(self) -> bool:
        with self._lock:
            return bool(self._recording_abort_reason)

    def consume_recording_abort(self) -> str:
        """The pending request's reason, once; "" when there is none."""
        with self._lock:
            reason, self._recording_abort_reason = self._recording_abort_reason, ""
            return reason

    def set_smart_turn_mode(self, mode: str) -> str:
        with self._lock:
            if mode in ("soft", "hard"):
                self._smart_turn_mode = mode
            return self._smart_turn_mode

    def add_cost(self, role: str, usd: float) -> None:
        with self._lock:
            self._session_cost_usd[role] = self._session_cost_usd.get(role, 0.0) + usd

    @property
    def session_cost_usd(self) -> dict:
        with self._lock:
            return dict(self._session_cost_usd)

    def add_usage(self, kind: str, amount: float) -> None:
        with self._lock:
            self._usage[kind] = self._usage.get(kind, 0) + amount

    @property
    def usage(self) -> dict:
        with self._lock:
            return dict(self._usage)

    @property
    def credits_usd(self) -> float | None:
        with self._lock:
            return self._credits_usd

    def set_credits_usd(self, credits: float | None) -> None:
        with self._lock:
            self._credits_usd = credits

    def add_event(self, kind: str, detail: str = "") -> None:
        with self._lock:
            self._add_event_locked(kind, detail)

    def _add_event_locked(self, kind: str, detail: str) -> None:
        self._event_seq += 1
        self._events.append(
            {"seq": self._event_seq, "ts": time.time(), "kind": kind, "detail": detail}
        )

    def events_since(self, since_seq: int) -> list[dict]:
        with self._lock:
            return [e for e in self._events if e["seq"] > since_seq]

    def create_utterance(
        self,
        role: str,
        status: str,
        text: str = "",
        agent: str | None = None,
        speaker: str | None = None,
        voice: str | None = None,
        dictation: int = 0,
        live: bool = False,
        status_code: str | None = None,
        message_id: int = 0,
        part: int = 0,
    ) -> int:
        """`dictation`: the session number of a dictate-anywhere utterance.
        It belongs to no conversation and its transcript is never queued.
        `live`: said in a real-time session - the user to the real-time model, or
        its reply. A record only: complete on arrival, never delivered.
        `part`: a later part of a long message (#38); `message_id` is its
        first part's card. The card says whether it was the last part
        (`final`) when that part ends."""
        if dictation:
            agent = ""
        with self._lock:
            self._utterance_seq += 1
            row = {
                "id": self._utterance_seq,
                "role": role,
                "status": status,
                "text": text,
                "detail": "",
                "cost_usd": 0.0,
                # Which agent this utterance belongs to. Claude's speech
                # passes its own agent explicitly (it may no longer be the
                # active one by the time it speaks); user speech defaults
                # to the active agent it was delivered to.
                "agent": agent if agent is not None else self._active_agent,
                # #22: a subagent's speech stays in the parent conversation
                # but carries its own persona (name shown in the header +
                # the voice whose portrait the bubble renders).
                "speaker": speaker or "",
                "voice": voice or "",
                "started_at": time.time(),
                "updated_at": time.time(),
                # When the message ENTERED the conversation, iMessage
                # style: Claude's (and system rows') counts on arrival;
                # the user's counts when their utterance is finished
                # (0 until then — still in the composer).
                "committed_at": 0.0 if role == "user" else time.time(),
            }
            if dictation:
                row["dictation"] = dictation
            if part:
                row.update(message_id=message_id, part=part)
            if live:
                row["live"] = True
                row["committed_at"] = row["started_at"]
            set_status(row, status, decode_status(role, status, status_code))
            self._utterances.append(row)
            return self._utterance_seq

    def update_transcription_partial(self, utterance_id: int, text: str) -> None:
        """A late provider callback must not reopen a completed or cancelled turn."""
        with self._lock:
            for utterance in self._utterances:
                if utterance["id"] == utterance_id:
                    if utterance.get("status_code") in ("recording", "transcribing"):
                        self._update_utterance_locked(utterance_id, text=text, status="transcribing (live)…", status_code="transcribing")
                    return

    def update_utterance(self, utterance_id: int, **fields: str) -> None:
        with self._lock:
            self._update_utterance_locked(utterance_id, **fields)

    def _update_utterance_locked(self, utterance_id: int, **fields: str) -> None:
        utterance = self._utterances.edit(utterance_id)
        if utterance is not None:
            apply_status(utterance, fields)
            utterance["updated_at"] = time.time()

    def begin_replay(self, utterance_id: int) -> None:
        with self._lock:
            utterance = self._utterances.edit(utterance_id)
            if utterance is None:
                return
            if utterance.get("status_code") in ("skipped", "played"):
                utterance["replay_settled_status"] = utterance["status"]
                utterance["replay_settled_code"] = utterance["status_code"]
                utterance["replay_coded_text"] = utterance["status"]
            set_status(utterance, "queued — replay requested", "queued")
            utterance["updated_at"] = time.time()
            self._interrupted.pop(utterance_id, None)

    def begin_automatic_resume(self, utterance_id: int) -> bool:
        """Resume only an interrupted card; user dismissal always wins."""
        with self._lock:
            for utterance in self._utterances:
                if utterance["id"] == utterance_id:
                    if utterance.get("status_code") != "unheard":
                        return False
                    self._update_utterance_locked(utterance_id, status="queued — resuming after your turn", status_code="queued")
                    self._interrupted.pop(utterance_id, None)
                    return True
            return False

    def utterance_is_settled(self, utterance_id: int) -> bool:
        with self._lock:
            return any(u["id"] == utterance_id and u.get("status_code") in ("skipped", "played")
                       for u in self._utterances)

    def latest_utterance_id(self, role: str, agent: str | None = None) -> int:
        with self._lock:
            for utterance in reversed(self._utterances):
                if utterance["role"] == role and (
                    agent is None or utterance.get("agent") == agent
                ):
                    return utterance["id"]
            return 0

    def snapshot_utterances(self) -> list[dict]:
        with self._lock:
            return [dict(u) for u in self._utterances]

    def snapshot_history(self) -> dict:
        with self._lock:
            return self._utterances.snapshot(self._utterance_seq)

    def snapshot_for_restart(self) -> dict:
        """Capture cards and the queue at one point, before serialization or I/O."""
        with self._lock:
            saved = self._utterances.snapshot(self._utterance_seq)
            pending = self._transcripts.snapshot()
        saved["pending"] = [asdict(t) for t in pending]
        return saved

    def history_trimmed(self) -> dict[str, int]:
        with self._lock:
            return dict(self._utterances.trimmed)

    def load_history(self, saved: list | dict) -> None:
        if isinstance(saved, list):
            self.load_utterances(saved)
            return
        if not isinstance(saved, dict) or saved.get("version") != 2:
            return
        rows = list(saved.get("system", []))
        for cards in saved.get("conversations", {}).values():
            rows.extend(cards)
        self.load_utterances(sorted(rows, key=lambda row: row.get("id", 0)))
        with self._lock:
            self._utterance_seq = max(self._utterance_seq, int(saved.get("sequence", 0)))
            for agent, count in saved.get("trimmed", {}).items():
                self._utterances.trimmed[agent] = self._utterances.trimmed.get(agent, 0) + int(count)

    def snapshot_transcripts(self) -> list[dict]:
        """The transcripts still waiting for an agent, for persistence (#76)."""
        with self._lock:
            pending = self._transcripts.snapshot()
        return [asdict(t) for t in pending]

    def load_transcripts(self, items: list[dict], now: float | None = None) -> int:
        """Restore transcripts a previous daemon run had not delivered yet.

        Call AFTER load_utterances: the cards these belong to were coerced to
        'dropped — daemon restart' there, and here they go back to awaiting
        pickup, because the new process CAN deliver them. Messages older than
        PENDING_MAX_AGE_SECONDS stay dropped. Returns how many were restored.
        """
        now = time.time() if now is None else now
        restored = stale = 0
        with self._lock:
            for item in items:
                try:
                    transcript = Transcript(
                        text=str(item["text"]),
                        timestamp=float(item.get("timestamp", 0.0)),
                        utterance_id=int(item.get("utterance_id", 0)),
                        addressee=str(item.get("addressee", "") or ""),
                        delivery_state=str(item.get("delivery_state", "queued")),
                    )
                except (KeyError, TypeError, ValueError):
                    continue
                if now - transcript.timestamp > PENDING_MAX_AGE_SECONDS:
                    stale += 1
                    continue
                self._transcripts.append(transcript)
                restored += 1
                utterance = self._utterances.edit(transcript.utterance_id)
                if utterance is not None and utterance.get("role") == "user":
                    if transcript.delivery_state == "unknown":
                        set_status(utterance, "delivery unknown", "unknown")
                    elif transcript.delivery_state in ("sent", "accepted", "uncertain"):
                        set_status(utterance, "delivery uncertain — not retried", "uncertain")
                    else:
                        set_status(utterance, "ready — awaiting pickup", "ready")
            if restored:
                self._add_event_locked("restored", f"{restored} waiting message(s) survived the restart")
            if stale:
                self._add_event_locked("restored", f"{stale} waiting message(s) older than a day were dropped")
        return restored

    def load_utterances(self, items: list[dict]) -> None:
        """Restore history saved by a previous daemon run.

        In-flight statuses are coerced to terminal ones — their work died
        with the old process: a half-recorded user utterance is dropped
        (hidden as noise), Claude speech that never played becomes UNHEARD
        (still replayable via catch-up).
        """
        with self._lock:
            for item in items:
                utterance = restore_card(item)
                self._utterances.append(utterance)
                self._utterance_seq = max(self._utterance_seq, int(utterance.get("id", 0)))

    def utterances(self, agent: str | None = None) -> list[dict]:
        with self._lock:
            return self._utterances.display_rows(self._agent_labels, agent)

    def stream_utterances(self) -> list[dict]:
        """Shared read-only history for the stream. HTTP callers use utterances()."""
        with self._lock:
            return self._utterances.stream_rows(self._agent_labels)

    def add_transcript(self, text: str, utterance_id: int = 0, addressee: str = "") -> bool:
        """Queue the words of a card for its agent. False when the user
        cancelled the card while it was recognized: the words go nowhere (#27)."""
        session = self._dictation_of(utterance_id)
        if session:
            return self._deliver_dictation(text, utterance_id, session)
        with self._lock:
            now = time.time()
            # Address the transcript to the agent stamped on its utterance
            # card — that card was created at RECORDING START, so this is
            # "who the user started talking to" (#17), not whoever's tab is
            # active by the time transcription finishes. A daemon note has
            # no card; its caller names the conversation instead.
            card = next((u for u in self._utterances if u["id"] == utterance_id), None) if utterance_id else None
            if card is not None and card.get("status_code") == "cancelled":
                return False
            if not addressee and card is not None:
                addressee = str(card.get("agent") or "")
            if not addressee:
                addressee = self._active_agent or ""
            # A part of a long message says which part it is (#38); the card keeps the words alone.
            delivered = message_parts.delivered_text(text, card)
            if addressee and not text.startswith("[REAL-TIME"):
                notes = self._next_message_notes.pop(addressee, {})
                delivered = "\n\n".join([delivered, *notes.values()])
            self._transcripts.append(
                Transcript(
                    text=delivered,
                    timestamp=now,
                    utterance_id=utterance_id,
                    addressee=addressee,
                )
            )
            self._last_transcript_at = now
            self._add_event_locked("transcript", text)
            # Speaking into a dead tab must be LOUD, not a silent queue: if
            # the addressee's session has stopped draining (offline), say so
            # on the card. The transcript itself stays queued — a session
            # that reconnects still receives it and the card flips to
            # delivered (the invariant: the reply appears where the question
            # was asked, or the user is told immediately that it cannot).
            addressee_online = True
            if addressee:
                addressee_online = self._agent_alive_locked(addressee, now)
            status = (
                "ready — awaiting pickup"
                if addressee_online
                else "undelivered — no listener on this tab (session offline)"
            )
            if not addressee_online:
                self._add_event_locked(
                    "no_listener",
                    f"utterance {utterance_id} addressed to an offline session",
                )
            self._update_utterance_locked(
                utterance_id,
                status=status, status_code="ready" if addressee_online else "undelivered",
                text=text,
                committed_at=now,
            )

        # Provider calls may perform I/O. Never hold the audio/state lock across them.
        self.submit_speech(Speech(utterance_id, addressee, delivered, now))
        return True

    def note_for_next_message(self, agent: str, key: str, note: str) -> None:
        """Append `note` to the next message `agent` receives (not shown on the
        user's card, never sent on its own)."""
        with self._lock:
            self._next_message_notes.setdefault(agent, {})[key] = note

    def take_back_note(self, agent: str, key: str) -> None:
        with self._lock:
            self._next_message_notes.get(agent, {}).pop(key, None)

    def dictation_pending(self, session: int) -> bool:
        """Words of this dictation session not yet in the app: still being
        recorded, transcribed or pasted."""
        with self._lock:
            return any(
                u.get("dictation") == session
                and str(u.get("status", "")).startswith(DICTATION_IN_FLIGHT)
                for u in self._utterances
            )

    def _dictation_of(self, utterance_id: int) -> int:
        if not utterance_id:
            return 0
        with self._lock:
            for utterance in reversed(self._utterances):
                if utterance["id"] == utterance_id:
                    return int(utterance.get("dictation") or 0)
        return 0

    def _deliver_dictation(self, text: str, utterance_id: int, session: int) -> bool:
        """Dictate anywhere: the text goes into the focused app, never to an
        agent's queue - not even when the controller is missing. Nothing is
        typed for a card the user cancelled while it was recognized (#27)."""
        with self._lock:
            card = next((u for u in self._utterances if u["id"] == utterance_id), None)
            if card is not None and card.get("status_code") == "cancelled":
                return False
            self._last_transcript_at = time.time()
            self._add_event_locked("dictation_transcript", text)
            self._update_utterance_locked(
                utterance_id, status="dictation — inserting…", text=text, committed_at=time.time()
            )
        if self.dictation is None:
            self.update_utterance(utterance_id, status="dictation — not inserted: dictation is off")
            return True
        self.dictation.deliver(text, utterance_id, session)
        return True

    def submit_speech(self, speech: Speech) -> Receipt:
        receipt = self.conversations.providers.submit(speech)
        self.record_delivery(speech, receipt)
        return receipt

    def record_delivery(self, speech: Speech, receipt: Receipt) -> None:
        if receipt.conversation != speech.conversation or receipt.utterance_id != speech.utterance_id:
            raise ValueError("provider receipt does not match the submitted utterance")
        from noisy_studio.harness import delivery_log
        delivery_log.record("provider_receipt", conversation=delivery_log.short(speech.conversation),
                            utterance=speech.utterance_id, state=receipt.state, detail=str(receipt.detail or "")[:120])
        if not self.conversations.providers.for_conversation(speech.conversation):
            return
        with self._lock:
            if receipt.state != "confirmed" and any(
                u.get("id") == speech.utterance_id and u.get("delivery_state") == "confirmed"
                for u in self._utterances
            ):
                return  # An acknowledgement can beat completion of the socket write.
            self._transcripts.record(speech, receipt.state)
            if receipt.state == "queued":
                return
            self._update_utterance_locked(
                speech.utterance_id, delivery_state=receipt.state,
                delivery_detail=receipt.detail, status_code=receipt.state,
                status={"unknown": "delivery unknown", "sent": "sent — unconfirmed", "uncertain": "delivery uncertain — not retried",
                        "unavailable": "unavailable — action needed", "rejected": "delivery rejected",
                        "accepted": "accepted — awaiting confirmation", "confirmed": "delivery confirmed", "cancelled": "cancelled by you"}[receipt.state],
            )

    def restore_delivery(self, speech: Speech, receipt: Receipt) -> None:
        """Recover journaled speech even when the periodic history save lagged.

        Speech older than PENDING_MAX_AGE_SECONDS stays out, as in
        load_transcripts: the journal keeps unfinished entries forever, and
        without this they came back as waiting messages on every restart."""
        if time.time() - speech.created_at > PENDING_MAX_AGE_SECONDS:
            return
        with self._lock:
            self._transcripts.restore(speech, receipt.state)
            if speech.utterance_id and not any(u['id'] == speech.utterance_id for u in self._utterances):
                self._utterances.append({
                    'id': speech.utterance_id, 'role': 'user', 'status': 'ready — awaiting pickup',
                    'status_code': 'ready', 'status_coded_text': 'ready — awaiting pickup',
                    'text': speech.text, 'detail': '', 'cost_usd': 0.0, 'agent': speech.conversation,
                    'speaker': '', 'voice': '', 'started_at': speech.created_at,
                    'updated_at': time.time(), 'committed_at': speech.created_at,
                })
                self._utterance_seq = max(self._utterance_seq, speech.utterance_id)
        self.record_delivery(speech, receipt)

    def pending_send(self, agent: str) -> list[Speech]:
        with self._lock:
            return self._transcripts.pending_send(agent)

    def reserve_speech(self, speeches: list[Speech]) -> list[Speech]:
        """Atomically protect pending speech from cancellation once a send starts."""
        reserved = []
        with self._lock:
            for speech in speeches:
                conversation = self.conversations.get(speech.conversation)
                if conversation and (conversation.hidden or conversation.ended):
                    continue
                if self._transcripts.reserve(speech):
                    reserved.append(speech)
        return reserved

    def cancel_transcript(self, utterance_id: int) -> bool:
        """Drop a queued transcript before it reaches Claude.

        Only possible while it still sits in the queue — once drained it's
        Claude's; we return False and the card keeps its delivered status.
        Words still recorded or recognized can be cancelled too (#27): the
        capture scratches the turn it is recording, and recognition that
        ends after the cancel delivers nothing.
        """
        with self._lock:
            card = next((u for u in self._utterances if u["id"] == utterance_id), None)
            if card is not None and in_flight(card):
                if self._recording and newest_in_flight(self._utterances)["id"] == utterance_id:
                    self._recording_abort_reason = "cancel button"
                else:
                    self._add_event_locked("cancelled", f"utterance {utterance_id} scratched — cancel button")
                    self._update_utterance_locked(utterance_id, status="cancelled by you", status_code="cancelled")
                return True
            candidates = self._transcripts.cancellable(utterance_id)
        cancelled_items = []
        for transcript in candidates:
            provider = self.conversations.providers.for_conversation(transcript.addressee)
            speech = transcript.speech()
            try:
                if provider is None or provider.cancel(speech):
                    cancelled_items.append(transcript)
            except Exception:
                self.update_utterance(utterance_id, delivery_detail="Cancellation could not be saved; speech remains pending")
                return False  # A cancellation that could not be persisted must not claim success.
        with self._lock:
            cancelled = self._transcripts.finish_cancel(cancelled_items)
            if cancelled:
                self._add_event_locked("cancelled", f"utterance {utterance_id} recalled")
                self._update_utterance_locked(utterance_id, status="cancelled by you", status_code="cancelled")
        return cancelled

    def pending_pickup(self, agent: str | None, touch: bool) -> list[Speech]:
        with self._lock:
            active = agent if self._active_agent is None and touch else self._active_agent
            return [t.speech() for t in self._transcripts.pickup(agent, active)]

    def drain(self, agent: str | None = None, touch: bool = True, *,
              claimed: set[Speech] | None = None) -> list[Transcript]:
        with self._lock:
            if agent is not None and touch:
                # A closed tab's listener can drain without reopening the tab.
                self._touch_agent_locked(agent)
                if self._active_agent is None:
                    self._active_agent = agent
            transcripts = self._transcripts.drain(agent, self._active_agent, claimed)
            if not transcripts:
                return []
            self._add_event_locked(
                "delivered", " ".join(t.text for t in transcripts)
            )
            recipient = self._agent_labels.get(agent or "", "") or "Claude"
            for transcript in transcripts:
                self._update_utterance_locked(
                    transcript.utterance_id, status=f"delivered to {recipient}", status_code="delivered"
                )
            return transcripts

    def _touch_agent_locked(self, name: str) -> None:
        # Heartbeat. An offline->online edge re-stamps activated_at, which
        # places the tab at the right end of the active group (#11).
        now = time.time()
        seen = self._agents.get(name)
        if seen is None or now - seen > AGENT_OFFLINE_AFTER_SECONDS:
            self._agent_activated[name] = now
        self._agents[name] = now

    @property
    def agents(self) -> dict:
        # Known agents are never pruned (#11): a silent agent is shown
        # offline by the dashboard, deleted only by an explicit dismiss.
        with self._lock:
            return dict(self._agents)

    @property
    def agent_labels(self) -> dict:
        # Legacy names can be paths, even without a transcript suffix.
        with self._lock:
            return {n: conversation_label(self._agent_labels.get(n, ""), n) for n in self._agents}

    @property
    def agents_meta(self) -> dict:
        """Tab data for the dashboard: online state and group ordering keys.

        online: heartbeat within AGENT_OFFLINE_AFTER_SECONDS (hysteresis: the
        threshold is generous, the return is instant on the next heartbeat).
        activated_at orders the active group (arrival order); offline_since
        orders the offline group (most recently ended first).
        """
        now = time.time()
        with self._lock:
            meta = {}
            for name, seen in self._agents.items():
                # Same two-signal rule as the delivery check: a session busy
                # thinking stops polling, and greying out its tab mid-turn is
                # the same lie as stamping its messages 'no listener'.
                online = self._agent_alive_locked(name, now)
                meta[name] = {
                    "label": conversation_label(self._agent_labels.get(name, ""), name),
                    "online": online,
                    "activated_at": self._agent_activated.get(name, seen),
                    "offline_since": None if online else seen + AGENT_OFFLINE_AFTER_SECONDS,
                    "manual_pos": self._agent_manual_pos.get(name),
                }
            return meta

    @property
    def queued_by_agent(self) -> dict:
        """Utterances WAITING TO BE HEARD per agent — the tab WAIT counter.

        Counts the agent→user direction (speech queued, synthesizing or
        parked unheard — everything except the clip playing right now),
        which is what "messages are waiting" means to the user watching
        the dashboard. The user→agent transcript queue is a different
        thing and deliberately not mixed in.
        """
        with self._lock:
            return self._utterances.queued_by_agent(self._playing_utterance_id)

    @property
    def latest_version(self) -> str | None:
        """Newest published release, refreshed by the background check."""
        with self._lock:
            return getattr(self, "_latest_version", None)

    def set_latest_version(self, version: str) -> None:
        with self._lock:
            self._latest_version = version

    @property
    def muted_agents(self) -> list:
        with self._lock:
            return sorted(self._muted_agents)

    def set_agent_muted(self, agent: str, muted: bool) -> list:
        with self._lock:
            if muted:
                self._muted_agents.add(agent)
            else:
                self._muted_agents.discard(agent)
            return sorted(self._muted_agents)

    @property
    def realtime_agent(self) -> str:
        """The conversation Grok live fronts now: the mic goes to Grok and the
        conversation's answers are spoken through it. "" when none."""
        with self._lock:
            return self._realtime_agent_locked()

    def _realtime_agent_locked(self) -> str:
        fresh = time.monotonic() - self._realtime_route_at < REALTIME_ROUTE_FRESH_SECONDS
        return self._realtime_route if fresh else ""

    def route_to_realtime(self, agent: str) -> None:
        """Grok live takes the mic and this conversation's voice. A clip of
        that conversation playing right now is cut and parks as unheard."""
        with self._lock:
            owner = self._playing_owner_locked()
            self._realtime_route, self._realtime_route_at = agent, time.monotonic()
            cut = self._cut_silenced_clip_locked(owner, self._active_agent)
        if cut:
            self.stop_playback()

    def refresh_realtime_route(self, agent: str) -> None:
        """The front's heartbeat. Only keeps an existing route alive: a report
        racing the end of a session must not claim the mic back."""
        with self._lock:
            if agent and agent == self._realtime_route:
                self._realtime_route_at = time.monotonic()

    def end_realtime_route(self, agent: str | None = None) -> None:
        """Hand the mic and voice back. With `agent`, only that session's route
        ends, so a front stopping late cannot end the next one's."""
        with self._lock:
            if agent is None or agent == self._realtime_route:
                self._realtime_route, self._realtime_route_at = "", 0.0

    def set_live_agents(self, agents: frozenset[str]) -> None:
        with self._lock:
            self._live_agents = frozenset(agents)

    @property
    def realtime_idle_minutes(self) -> int:
        with self._lock:
            return self._realtime_idle_minutes

    def set_realtime_idle_minutes(self, minutes: int) -> int:
        with self._lock:
            self._realtime_idle_minutes = tuning.realtime_idle_minutes(minutes)
            return self._realtime_idle_minutes

    @property
    def realtime_delivery(self) -> str:
        with self._lock:
            return self._realtime_delivery

    def set_realtime_delivery(self, mode: str) -> str:
        with self._lock:
            if mode in REALTIME_DELIVERY_MODES:
                self._realtime_delivery = mode
            return self._realtime_delivery

    def agent_muted(self, agent: str | None) -> bool:
        """Whether this agent's speech should park. Utterances without an
        agent belong to the active conversation — judge them by it."""
        return self.agent_mute_reason(agent) is not None

    def agent_mute_reason(self, agent: str | None) -> str | None:
        """Why this agent's speech parks now, or None while it may play."""
        with self._lock:
            return self._mute_reason_locked(agent or self._active_agent)

    def _mute_reason_locked(self, key: str | None) -> str | None:
        if not key:
            return None
        if key in self._muted_agents:
            return CONVERSATION_MUTED
        live = self._realtime_agent_locked()
        if key == live or key in self._live_agents:
            return HANDED_TO_REALTIME
        if live:
            return LIVE_SESSION_ELSEWHERE
        if self._listening_mode == FOCUS and key != self._active_agent:
            return FOCUSED_ELSEWHERE
        return None

    @property
    def silenced_agents(self) -> list:
        """Every conversation you do not hear now: muted by hand, or outside
        the focus. `muted_agents` stays the hand-set list. Not silenced: one
        fronted by a real-time session (heard through it), and the others while a
        real-time session talks - nobody muted them, their speech only waits, and
        the dashboard shows that as messages waiting, not as a red mute."""
        not_muted = (None, HANDED_TO_REALTIME, LIVE_SESSION_ELSEWHERE)
        with self._lock:
            known = set(self._agents) | self._muted_agents
            return sorted(key for key in known if self._mute_reason_locked(key) not in not_muted)

    @property
    def listening_mode(self) -> str:
        with self._lock:
            return self._listening_mode

    def set_listening_mode(self, mode: str) -> None:
        """Focus silences every conversation but the mic's at once, as Mute
        all agents does: a clip already playing from another one is cut and
        parks as unheard."""
        if mode not in LISTENING_MODES:
            raise ValueError(f"unknown listening mode: {mode}")
        with self._lock:
            owner = self._playing_owner_locked()
            self._listening_mode = mode
            cut = self._cut_silenced_clip_locked(owner, self._active_agent)
        if cut:
            self.stop_playback()

    def note_agent_spoke(self, agent: str | None) -> None:
        """A speak/announce arrived — reset this agent's silence clock."""
        with self._lock:
            key = agent or self._active_agent
            if key:
                self._agent_last_spoke[key] = time.time()
                self._add_event_locked("nudge", f"clock reset — '{key}' spoke")

    @staticmethod
    def _nudge_threshold_seconds(talkative: int) -> float | None:
        """Silence budget for a talkative level; None = never nudge."""
        if talkative <= 0:
            return None
        anchors = TALKATIVE_NUDGE_ANCHORS
        if talkative <= anchors[0][0]:
            return anchors[0][1]
        for (lo_c, lo_s), (hi_c, hi_s) in zip(anchors, anchors[1:]):
            if talkative <= hi_c:
                fraction = (talkative - lo_c) / (hi_c - lo_c)
                return lo_s + (hi_s - lo_s) * fraction
        return anchors[-1][1]

    def nudge_clocks(self) -> dict[str, dict]:
        """Read-only snapshot of every known agent's silence clock, for the
        dashboard's live counter (#16). Pure: mutates nothing, so it is safe
        to call on every /status poll. Per agent: how long it's been silent,
        its talkative budget (None = nudging off), and whether its activity line
        is fresh enough to be nudge-eligible right now."""
        now = time.time()
        with self._lock:
            clocks: dict[str, dict] = {}
            for agent in self._agent_activated:
                character = self._characters.get(agent, self._characters[""])
                talkative = int(character.get("talkative", 50))
                started = self._agent_last_spoke.get(
                    agent, self._agent_activated.get(agent, now)
                )
                activity = self._activity.get(agent)
                fresh = bool(activity) and now - activity.get("at", 0) <= NUDGE_ACTIVITY_FRESH_SECONDS
                clocks[agent] = {
                    "silence": round(now - started, 1),
                    "threshold": self._nudge_threshold_seconds(talkative),
                    "fresh": fresh,
                }
            return clocks

    def pop_due_nudge(self, agent: str) -> str | None:
        """A [SYSTEM] narration reminder, when this agent has earned one.

        Fires only while the agent is ACTIVELY working (fresh activity
        line), after a silence longer than its talkative budget, and at most
        once per silence stretch. The model has no sense of elapsed time —
        this is the daemon lending it a clock (#16).
        """
        now = time.time()
        with self._lock:
            character = self._characters.get(agent, self._characters[""])
            talkative = int(character.get("talkative", 50))
            verbosity = int(character.get("verbosity", 50))
            threshold = self._nudge_threshold_seconds(talkative)
            if threshold is None:
                return None
            silence_started = self._agent_last_spoke.get(
                agent, self._agent_activated.get(agent, now)
            )
            silence = now - silence_started
            # Below budget: the common every-poll case. Stay silent in the
            # event log — only decisions AT/PAST the budget are worth logging.
            if silence < threshold:
                return None
            # A conversation you are not hearing (muted, or Focus is on
            # another one) is not told to narrate: its words would only
            # park. The budget stays unspent for when you switch to it.
            if self._mute_reason_locked(agent):
                return None
            # Past budget from here: log the outcome exactly once per silence
            # stretch (dedup on the same guard the nudge itself uses), so the
            # /logs view shows WHY a due nudge did or didn't fire without the
            # 0.5s stop-hook poll flooding it.
            already_nudged = self._agent_last_nudge.get(agent, 0) > silence_started
            activity = self._activity.get(agent)
            is_fresh = bool(activity) and now - activity.get("at", 0) <= NUDGE_ACTIVITY_FRESH_SECONDS
            if not is_fresh:
                # Log the idle-skip once per stretch, but do NOT spend the
                # nudge budget — resuming work later in this stretch must
                # still fire a real nudge.
                if self._agent_last_idle_log.get(agent, 0) <= silence_started:
                    self._agent_last_idle_log[agent] = now
                    self._add_event_locked(
                        "nudge",
                        f"skipped — idle {round(silence)}s (activity stale/absent), "
                        f"waiting on user",
                    )
                return None  # idle or between turns — never nag a waiting agent
            if already_nudged:
                return None  # this stretch was already nudged once
            self._agent_last_nudge[agent] = now
            minutes = max(1, round(silence / 60))
            self._add_event_locked(
                "nudge",
                f"SENT — silent {round(silence)}s ≥ {round(threshold)}s "
                f"budget (talkative {talkative})",
            )
            # talkative decides WHEN to speak up; verbosity decides HOW LONG the
            # update gets to be — a 10-minute stretch may deserve more than
            # one line when the user runs high verbosity.
            return (
                f"[SYSTEM] You have been working silently for ~{minutes} min and the "
                f"user's talkative setting is {talkative}/100 — give a spoken progress "
                f"update (announce), sized to the user's verbosity setting "
                f"({verbosity}/100), then continue working."
            )

    def reorder_agents(self, order: list[str]) -> None:
        """Pin a user-chosen tab order (drag & drop). The dashboard sends the
        full resulting order of ONE group; unknown names are ignored."""
        with self._lock:
            for position, name in enumerate(order):
                if name in self._agents:
                    self._agent_manual_pos[name] = position

    def dismiss_agent(self, name: str, force: bool = False) -> bool:
        """Drop an agent's tab. Never the active one (that would silently
        reroute the user's speech). Without `force`, the legacy heartbeat
        guard applies; the registry-aware /dismiss-agent passes force=True
        because liveness is the registry's call, not a heartbeat's."""
        with self._lock:
            seen = self._agents.get(name)
            if seen is None:
                return False
            if name == self._active_agent:
                if not force:
                    return False
                self._active_agent = None  # caller has already handed the mic on
            if not force and time.time() - seen <= AGENT_OFFLINE_AFTER_SECONDS:
                return False
            del self._agents[name]
            self._agent_labels.pop(name, None)
            self._agent_activated.pop(name, None)
            self._agent_manual_pos.pop(name, None)
            self._muted_agents.discard(name)
            self._agent_last_spoke.pop(name, None)
            self._agent_last_nudge.pop(name, None)
            self._agent_last_idle_log.pop(name, None)
            self._activity.pop(name, None)
            return True

    @property
    def active_agent(self) -> str | None:
        with self._lock:
            return self._active_agent

    def register_agent(self, name: str, label: str = "") -> None:
        # THE LAST LINE OF DEFENCE (#107). Whatever a producer sends, a tab
        # is never keyed by a transcript path: the path is not identity, it
        # renders as the tab's label when there is no title, and it puts an
        # absolute filesystem path on screen. Fixing the adapter stopped the
        # main producer; canonicalising here stops every other one, present
        # or future, without having to find them first.
        name = canonical_identity(name)
        with self._lock:
            self._touch_agent_locked(name)
            if label:
                label = conversation_label(label, name)
                # A fallback label (the shortened agent id) must not evict a
                # real title: hooks re-register on every call, and the ones
                # that cannot read the transcript would otherwise keep
                # reverting the tab to the bare hash.
                is_fallback = label in (name, name[:8], UNNAMED_CONVERSATION)
                if not (is_fallback and self._agent_labels.get(name)):
                    self._agent_labels[name] = label
            if self._active_agent is None:
                self._active_agent = name

    def set_active_agent(self, name: str) -> str | None:
        """Hand the mic to `name`. Returns who actually holds it.

        A tab the user can SEE must be selectable. Requiring membership in
        `_agents` silently dropped the request for an agent that had a tab
        but no live heartbeat, so the click did nothing while the dashboard
        happily showed it as selected - and the mic kept feeding whoever was
        active before. Any agent we still know a tab for is fair game.
        """
        with self._lock:
            # Before the switch: an agent-less clip belongs to the
            # conversation the mic is leaving.
            left, owner = self._active_agent, self._playing_owner_locked()
            if name in self._agents:
                self._active_agent = name
            elif name in self._agent_labels:
                self._agents.setdefault(name, time.time())
                self._active_agent = name
            active = self._active_agent
            # In Focus the conversation you leave goes quiet mid-sentence.
            cut = self._cut_silenced_clip_locked(owner, left) if active != left else 0
        if cut:
            self.stop_playback()
        return active

    def clear_active_agent(self) -> None:
        """No conversation receives the mic (the last tab was closed)."""
        with self._lock:
            self._active_agent = None

    def restore_active_agent(self, name: str) -> None:
        """Carry the user's chosen agent across a daemon restart.

        Registered as a (possibly not-yet-returned) agent so its tab stays
        visible and later registrations can't win the empty-slate race that
        used to hand the mic to whichever agent polled first after boot.
        """
        with self._lock:
            self._agents.setdefault(name, time.time())
            self._active_agent = name

    @property
    def queued_count(self) -> int:
        with self._lock:
            return self._transcripts.sendable_count()

    @property
    def last_transcript_at(self) -> float:
        with self._lock:
            return self._last_transcript_at

    def set_latency(self, kind: str, milliseconds: float) -> None:
        with self._lock:
            self._latency_ms[kind] = int(milliseconds)

    @property
    def latency_ms(self) -> dict:
        with self._lock:
            return dict(self._latency_ms)

    def agent_alive(self, agent: str) -> bool:
        with self._lock:
            return self._agent_alive_locked(agent, time.time())

    def _agent_alive_locked(self, agent: str, now: float) -> bool:
        """Is anyone home on this tab? Call with the lock held.

        Two independent signs of life, because the obvious one lies. The
        drain heartbeat only ticks when the session POLLS, and a session
        that is thinking or running a long tool does not poll - so a busy
        agent looked dead after 30s and the user's message was stamped
        'no listener' while the agent was very much alive and picked it up
        moments later. Live activity (the tool/thinking one-liner the hooks
        push) proves the process is running even while it is not polling.
        """
        if self.conversations.providers.for_conversation(agent) is not None:
            return self.conversations.status(agent) in ("live", "idle")
        seen = self._agents.get(agent)
        if seen is not None and now - seen <= AGENT_OFFLINE_AFTER_SECONDS:
            return True
        activity = self._activity.get(agent)
        return bool(
            activity
            and activity.get("text")
            and now - activity.get("at", 0.0) <= AGENT_OFFLINE_AFTER_SECONDS
        )

    def set_activity(self, agent: str, text: str) -> None:
        """What an agent is doing right now (one line from the hooks)."""
        with self._lock:
            if text:
                self._activity[agent] = {"text": text, "at": time.time()}
            else:
                self._activity.pop(agent, None)  # turn ended — idle

    @property
    def activity(self) -> dict:
        with self._lock:
            return {agent: dict(entry) for agent, entry in self._activity.items()}

    @property
    def playing_utterance_id(self) -> int:
        with self._lock:
            return self._playing_utterance_id

    def interrupt_for_user(self, *, dictating: bool, prepare_stop: PrepareStop) -> InterruptedClip:
        """Bind the resume payload and the cancelled players to one turn."""
        with self._lock:
            clip = self._playing_clip_locked() or {}
            owner = clip.get("agent")
            addressee = None if dictating else self._active_agent
            resume = user_interrupt(owner=owner, addressee=addressee) is ClipAction.REQUEUE
            reason = "waiting — you were speaking" if resume else "interrupted by push-to-talk"
            cut = self._interrupt_playing_locked(reason, None, "unheard", self._active_agent)
            result = InterruptedClip(cut, str(clip.get("text") or ""), owner if resume else None)
            # Same lock order as the playback handoff. Even without a card,
            # cancel a connecting player and lift the remaining echo guard.
            stop = prepare_stop()
            self._paused = False
            self._turn_cond.notify_all()
        stop()
        return result

    def interrupt_for_agent(self, requester: str | None, *, prepare_stop: PrepareStop) -> bool:
        """Check ownership and detach the old generation before a successor can claim it."""
        with self._lock:
            owner = (self._playing_clip_locked() or {}).get("agent")
            if agent_interrupt(owner=owner, requester=requester) is ClipAction.WAIT:
                return False
            self._interrupt_playing_locked("replaced by a newer message", None, "unheard", self._active_agent)
            stop = prepare_stop()
        stop()
        return True

    def interrupt_playing_as_unheard(
        self, reason: str, agent: str | None = None, label: str = "unheard", *, expected_id: int | None = None,
    ) -> int:
        """Mute pressed mid-clip: park the playing utterance as UNHEARD.

        The clip was cut short, so it must not read "played" — catch-up
        should replay it in full. With `agent` given, only fires when the
        playing clip belongs to that conversation (agent-less clips count
        as the active one). Returns the interrupted id, 0 if none.
        """
        with self._lock:
            if expected_id is not None and self._playing_utterance_id != expected_id:
                return 0
            return self._interrupt_playing_locked(reason, agent, label, self._active_agent)

    def _playing_owner_locked(self) -> str | None:
        """Whose clip is on the speakers (agent-less clips: the active one)."""
        playing = self._playing_clip_locked()
        return (playing.get("agent") or self._active_agent) if playing else None

    def _cut_silenced_clip_locked(self, owner: str | None, active_then: str | None) -> int:
        """Park the playing clip as unheard when its conversation may no
        longer speak. Returns its id; the caller stops the player after
        releasing the lock."""
        reason = self._mute_reason_locked(owner)
        return self._interrupt_playing_locked(reason, owner, "unheard", active_then) if reason else 0

    def _interrupt_playing_locked(
        self, reason: str, agent: str | None, label: str, active: str | None
    ) -> int:
        utterance_id = self._playing_utterance_id
        if utterance_id:
            final_status = f"{label} — {reason}"
            for utterance in self._utterances:
                if utterance["id"] != utterance_id:
                    continue
                owner = utterance.get("agent") or active
                if agent is not None and owner != agent:
                    return 0
                # label: "unheard" = may still be worth hearing (counts for
                # catch-up); "skipped" = the user dismissed it deliberately
                # (the stop button) - final, never counted again.
                self._update_utterance_locked(utterance_id, status=final_status, status_code=label)
                final_status = utterance["status"]
                break
            self._interrupted[utterance_id] = final_status
            self._playing_utterance_id = 0
        return utterance_id

    def complete_playback(self, utterance_id: int, duration_s: float) -> bool:
        """Settle only the still-owned playback; an earlier interruption wins."""
        with self._lock:
            if not utterance_id or self._playing_utterance_id != utterance_id:
                return False
            self._playing_utterance_id = 0
            for utterance in self._utterances:
                if utterance["id"] == utterance_id:
                    self._update_utterance_locked(utterance_id, status="played", status_code="played", duration_s=duration_s)
                    break
            return True

    def playing_clip(self) -> dict | None:
        """A copy of the card on the speakers right now, or None."""
        with self._lock:
            clip = self._playing_clip_locked()
            return dict(clip) if clip else None

    def _playing_clip_locked(self) -> dict | None:
        if not self._playing_utterance_id:
            return None
        return next((u for u in self._utterances if u["id"] == self._playing_utterance_id), None)

    def consume_interrupted(self, utterance_id: int) -> str | None:
        """Was this clip cut short by the user? Returns its final status once."""
        with self._lock:
            return self._interrupted.pop(utterance_id, None)

    def skip_unheard(self, agent: str | None = None) -> int:
        """Skip-all: settle parked and pending speech without playing it.

        The user's explicit "I don't want to hear these" - the words stay
        readable in the log, but the catch-up counter empties. Only the
        given conversation (default: the active one) is touched. Returns
        how many cards were settled.
        """
        with self._lock:
            return len(self._settle_pending_speech_locked(agent, "skipped — dismissed by you"))

    def summarize_unheard(self, agent: str | None = None) -> list[str]:
        """Summarize: settle the backlog like skip-all and hand back its words.

        The agent retells them as one squashed message, so the cards
        themselves never play - they settle under the "skipped" prefix,
        final and never counted for catch-up again. Oldest first.
        """
        with self._lock:
            settled = self._settle_pending_speech_locked(agent, "skipped — summarized for you")
        return [text for card in settled if (text := str(card.get("text") or "").strip())]

    def _settle_pending_speech_locked(self, agent: str | None, status: str) -> list[dict]:
        """Settle one conversation's unheard and still-pending speech.

        Pending cards (queued, synthesizing, ready) go too: left behind, they
        would park as unheard moments later and reopen the backlog the user
        just closed. History persistence is the daemon's periodic save - the
        status flip is picked up on its next tick.
        """
        target = agent or self._active_agent
        settled = []
        for utterance in self._utterances:  # arrival order
            if utterance.get("role") not in ("claude", "daemon"):
                continue
            owner = utterance.get("agent") or self._active_agent
            if owner != target:
                continue
            if utterance.get("status_code") in ("unheard", "queued", "holding", "synthesizing", "ready"):
                self._update_utterance_locked(utterance["id"], status=status, status_code="skipped")
                settled.append(dict(utterance))
        return settled

    def utterance_is_unheard(self, utterance_id: int) -> bool:
        with self._lock:
            for utterance in self._utterances:
                if utterance["id"] == utterance_id:
                    return utterance.get("status_code") == "unheard"
            return False

    def begin_playback(self, utterance_id: int, agent: str | None) -> bool:
        """Start only if this turn still owns the handoff and was not dismissed."""
        with self._lock:
            if self.speech.closed or self._playing_utterance_id != utterance_id:
                return False
            clip = self._playing_clip_locked()
            if clip and clip.get("status_code") in ("skipped", "played"):
                return False
            self._update_utterance_locked(utterance_id, status="playing through speakers…", status_code="playing")
            self._paused = True
            self._speaking_clip_id = utterance_id
            self._native_agent = agent
            self._playback_paused = False
            return True

    def release_playback(self, utterance_id: int, agent: str | None) -> None:
        """Release the echo guard without clearing a successor's claim."""
        with self._lock:
            if self._playing_utterance_id not in (0, utterance_id):
                if self._speaking_clip_id == utterance_id:
                    self._speaking_clip_id = None
                    self._native_agent = None
                return
            self._playing_utterance_id = 0
            self._speaking_clip_id = None
            self._native_agent = None
            self._playback_paused = False
            self._paused = False
            self._turn_cond.notify_all()

    def set_playing_utterance_id(self, utterance_id: int) -> None:
        with self._lock:
            self._playing_utterance_id = utterance_id

    @property
    def mic_level(self) -> float:
        with self._lock:
            return self._mic_level

    def set_mic_level(self, level: float) -> None:
        with self._lock:
            self._mic_level = max(0.0, min(1.0, float(level)))

    @property
    def recording(self) -> bool:
        with self._lock:
            return self._recording

    def set_recording(self, recording: bool) -> None:
        with self._lock:
            self._set_recording_locked(recording)

    def _set_recording_locked(self, recording: bool) -> None:
        if self._recording and not recording:
            self._last_recording_end = time.monotonic()
        self._recording = recording
        self._turn_cond.notify_all()

    def close_recording(self, utterance_id: int, *, cancelled: str = "") -> str:
        """End the turn; return why it was cancelled before this handoff, or "".

        The frame may already have consumed an abort (its reason comes in as
        ``cancelled``), or one may have arrived since then. Settle the card
        before waking playback in either case.
        """
        with self._lock:
            reason = cancelled or self._recording_abort_reason
            self._recording_abort_reason = ""
            if reason and utterance_id:
                self._add_event_locked("cancelled", f"utterance {utterance_id} scratched — {reason}")
                self._update_utterance_locked(utterance_id, status="cancelled by you", status_code="cancelled")
            self._set_recording_locked(False)
            return reason

    def user_turn_status(self, grace_s: float = 0.0) -> dict:
        """One locked snapshot for playback arbitration and its diagnostics."""
        with self._lock:
            return self._user_turn_status_locked(grace_s)

    def _user_turn_status_locked(self, grace_s: float) -> dict:
        now = time.monotonic()
        lease_end = self._ptt_last_hold + PTT_LEASE_SECONDS
        lease_remaining = lease_end - now if self._detection_mode == "ptt" else 0.0
        turn_end = self._last_recording_end
        if self._detection_mode == "ptt":
            turn_end = max(turn_end, self._last_ptt_end, lease_end)
        wait_s = user_turn_wait_seconds(
            self._recording, lease_remaining, now - turn_end, grace_s,
        )
        return {
            "decision": "play" if wait_s == 0 else "hold",
            "recording": self._recording,
            "paused": self._paused,
            "user_muted": self._user_muted,
            "ptt_held": lease_remaining > 0,
            "ms_since_recording_end": (
                round((now - self._last_recording_end) * 1000)
                if self._last_recording_end != float("-inf") else None
            ),
            "wait_s": wait_s,
        }

    @cached_property
    def live_sessions(self):
        # The daemon resolves this once before accepting commands. Constructing
        # a plain state for history/queue logic need not import PortAudio.
        from noisy_studio.listener.live_sessions import LiveSessions
        return LiveSessions()

    def shutdown_speech(self) -> None:
        self.speech.close()
        with self._turn_cond:
            self._turn_cond.notify_all()
        self.speech.join()

    def wait_for_user_silence(
        self, grace_s: float = 0.0, *, on_ready: Callable[[], int] | None = None,
        playback_id: int | None = None,
    ) -> int | None:
        """Wait for capture completion AND PTT release, then conversational grace.

        Echo pause is not an end-of-turn signal. The capture loop owns the
        recording flag, including finalization after an explicit mic mute.
        Lease expiry uses a timed wake so a disconnected PTT client cannot
        block the speaker forever; renewals and release notify immediately.
        """
        with self._turn_cond:
            while True:
                if playback_id is not None and self.speech.closed:
                    return None
                wait_s = self._user_turn_status_locked(grace_s)["wait_s"]
                if wait_s == 0:
                    # Capture the playback cancellation token before a new
                    # PTT lease can slip between the decision and handoff.
                    generation = on_ready() if on_ready is not None else None
                    if playback_id is not None:
                        # Publish the owner with the generation. An interrupt
                        # during logging must already know whose clip this is.
                        self._playing_utterance_id = playback_id
                        self._paused = True
                    return generation
                self._turn_cond.wait(timeout=wait_s)

    def turn_snapshot(self) -> dict:
        """Sample the public turn and its legacy fields together for HTTP and WebSocket."""
        with self._lock:
            held = self._ptt_held_locked()
            external = self._external.live(time.monotonic())
            native = self._speaking_clip_id == self._playing_utterance_id and not self._playback_paused
            speaking = native or external
            turn = turn_state(
                echo_paused=self._paused, user_muted=self._user_muted,
                ptt=uses_ptt(self._detection_mode, self._dictation_session), held=held,
                recording=self._recording, agent_speaking=speaking,
            )
            owner = None
            if native:
                owner = self._playing_owner_locked() or self._native_agent
            elif external and len(self._external.agents) == 1:
                owner = next(iter(self._external.agents))
            return {
                "turn": {"state": turn.value, "playback_active": speaking, "owner": owner},
                "listening": not (self._paused or self._user_muted),
                "muted": self._user_muted,
                "recording": self._recording,
                "recording_abort_pending": bool(self._recording_abort_reason),
                "claude_speaking": self._speaking_clip_id is not None or external,
                "playing_utterance_id": self._playing_utterance_id,
                "playback_paused": self._playback_paused,
                "speaking_agents": self._speaking_agents_locked(),
                "detection_mode": self._detection_mode,
                "ptt_held": held,
                "active_agent": self._active_agent,
            }

    def mic_state(self, *, ptt: bool = False) -> MicState:
        """Sample the echo guard, explicit mute and key lease under the same lock."""
        with self._lock:
            return mic_step(
                echo_paused=self._paused,
                user_muted=self._user_muted,
                ptt=ptt,
                held=self._ptt_held_locked(),
            )

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused or self._user_muted

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            self._paused = paused
            self._turn_cond.notify_all()

    def set_playback_paused(self, toggle: Callable[[], bool]) -> bool:
        """Freeze or unfreeze the player and record the result in one step.

        A frozen player keeps the card, but stops claiming the microphone.
        The toggle runs under the state lock, in an interrupt's lock order
        (state, then player), and only sends a signal, which never blocks.
        Run apart, a second click or a cut and the next clip's start could
        land between the player's change and this record: a playing clip
        marked paused, the mic open to the speakers and a restart free to
        cut it (#214).
        """
        with self._lock:
            paused = toggle()
            self._playback_paused = paused
            if paused or self._speaking_clip_id is not None or self._external.live(time.monotonic()):
                self._paused = not paused
            return paused

    @property
    def claude_speaking(self) -> bool:
        with self._lock:
            return self._speaking_clip_id is not None or self._external.live(time.monotonic())

    def _speaking_agents_locked(self) -> list[str]:
        external = self._external.speakers(time.monotonic())
        return sorted(external | ({self._native_agent} if self._native_agent else set()))

    @property
    def speaking_agents(self) -> list:
        with self._lock:
            return self._speaking_agents_locked()

    def set_claude_speaking(self, speaking: bool, agent: str | None = None) -> None:
        with self._lock:
            self._external.report(speaking, agent, time.monotonic())

    @property
    def voice_muted(self) -> bool:
        with self._lock:
            return self._voice_muted

    def set_voice_muted(self, muted: bool) -> None:
        with self._lock:
            self._voice_muted = muted

    @property
    def user_muted(self) -> bool:
        with self._lock:
            return self._user_muted

    def set_user_muted(self, muted: bool) -> None:
        with self._lock:
            self._user_muted = muted
            self._turn_cond.notify_all()
