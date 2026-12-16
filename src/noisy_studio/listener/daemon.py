"""Always-on listener daemon: mic -> VAD -> Grok STT -> localhost queue.

Run with: noisy-studio-listener
The Claude Code hooks poll GET /drain on the HTTP API to pick up transcripts.
"""

import os
import queue
import signal
import sys
import threading
import time
from functools import partial

import httpx
import numpy as np
import sounddevice as sd

from noisy_studio.config_dir import CONFIG_DIR
from noisy_studio.listener import settings, speech, unfinished_parts, warning_log
from noisy_studio.listener.capture import NativeCapture
from noisy_studio.listener.audio_guard import AudioCallGuard, SleepWatch, StampedFrames, stall_retry_seconds
import json

from noisy_studio.listener.http_api import (
    CHARACTER_FILE,
    VOICE_CLAIMS_FILE,
    DEFAULT_PORT,
    PORT_ENV_VAR,
    SETTINGS_FILE,
    start_http_api,
    SPEAKER_COLORS_FILE,
    save_characters,
    save_settings,
    wake_snoozed,
)
from noisy_studio.listener.identity import canonical_identity, is_transcript_path
from noisy_studio.listener.log import log as _log
from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.microphone_history import MicrophoneHistory
from noisy_studio.listener.microphone_input import MicrophoneInput, OpenedInput
from noisy_studio.listener.state_stream import start_state_stream
from noisy_studio.listener.vad import VadConfig
from noisy_studio.version import DAEMON_VERSION

STT_LANGUAGE_ENV_VAR = "NOISY_STUDIO_STT_LANGUAGE"
MODE_ENV_VAR = "NOISY_STUDIO_MODE"
# Source defaults; saved settings (newer intent) override them.
INPUT_DEVICE_ENV_VAR = "NOISY_STUDIO_INPUT_DEVICE"
# Set by the desktop app to its own pid; the engine exits when that process dies.
PARENT_PID_ENV_VAR = "NOISY_STUDIO_PARENT_PID"


def _parent_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True
MANAGEMENT_KEY_ENV_VAR = "NOISY_STUDIO_MANAGEMENT_KEY"
TEAM_ID_ENV_VAR = "NOISY_STUDIO_TEAM_ID"
CREDITS_POLL_SECONDS = 60.0
# A healthy mic feeds the callback ~30 frames/s; a multi-second starvation
# means the machine slept or the device vanished — after either, a
# long-lived PortAudio stream can come back degraded (wrong device /
# resampling), which garbles STT. Reopen instead of trusting it.
AUDIO_GAP_REOPEN_SECONDS = 5.0
# While the user's preferred microphone cannot be opened and we run on the
# fallback, retry the pick this often (#41).
PICK_RETRY_SECONDS = 10.0
# And when the stream dies OUTRIGHT (device disappears mid-utterance),
# frames stop arriving at all — the loop must not block forever waiting
# for one, or `recording` wedges True and the speech gate never releases.
FRAME_WAIT_SECONDS = 2.0
# With no microphone open there is no frame to wait for, only a talk key to
# notice: a tap must not fall between two looks.
NO_INPUT_WAIT_SECONDS = 0.25
# Conversation history persistence: the log used to live only in memory,
# so every daemon restart wiped the conversation from the dashboard.
HISTORY_FILE = CONFIG_DIR / "history.json"
_HISTORY_SAVE_LOCK = threading.Lock()
# Compatibility copy for older daemons. New saves embed pending speech
# in history.json so a restart never combines two different generations.
PENDING_FILE = CONFIG_DIR / "pending.json"
HISTORY_SAVE_SECONDS = 5.0
# How often snoozed conversations are checked: a wake-up lands within this.
SNOOZE_CHECK_SECONDS = 30.0
# Time limits for the exit; the save always runs first. Audio teardown alone
# can take ~6 s (a 1 s speech join plus a 5 s device guard), so the budget
# cuts it. A graceful exit gets 4 s: one claimed as soon as the parent is
# gone ends inside the watchdog's 5 s grace.
EXIT_BUDGET_SECONDS = 4.0
# A forced stop (a quit, the watchdog's hard stop) gets 2 s, about what the
# app already waits on quit for its analytics flush; the app kills a daemon
# still running 3 s after SIGTERM (desktop/daemon-stop.js). The save itself
# takes well under 0.3 s even at 50,000 cards.
QUIT_EXIT_BUDGET_SECONDS = 2.0
_EXIT_LOCK = threading.Lock()
_exit_steps_thread: threading.Thread | None = None


def _load_history(state: ListenerState) -> set[int]:
    """Restore the history and the waiting transcripts. Returns the long
    messages the exit cut off mid-part, for _close_cut_off_messages (#38)."""
    items = None
    try:
        items = json.loads(HISTORY_FILE.read_text())
        if isinstance(items, (list, dict)):
            state.load_history(items)
    except (OSError, ValueError):
        pass
    try:
        # Even an empty embedded queue supersedes an older pending.json.
        if isinstance(items, dict) and "pending" in items:
            pending = items["pending"]
        else:
            pending = json.loads(PENDING_FILE.read_text())
        if isinstance(pending, list) and pending:
            restored = state.load_transcripts(pending)
            if restored:
                _log(f"[history] restored {restored} waiting message(s) from the previous run")
    except (OSError, ValueError):
        pass
    try:
        return unfinished_parts.interrupted(items) if isinstance(items, (list, dict)) else set()
    except Exception as error:  # noqa: BLE001 - an odd saved card must not stop the boot
        _log(f"[history] could not read long messages cut off by the restart: {error!r}")
        return set()


def _close_cut_off_messages(state: ListenerState, message_ids: set[int]) -> None:
    """A long message the exit cut off before its final part would leave its
    agent waiting (#38). Run after the providers started: their journals may
    still bring that final part back, and the note goes behind everything
    restored."""
    try:
        closed = unfinished_parts.close_interrupted(state, message_ids)
    except Exception as error:  # noqa: BLE001 - an odd saved card must not stop the boot
        _log(f"[history] could not close long messages cut off by the restart: {error!r}")
        return
    if closed:
        _log(f"[history] {closed} long message(s) lost their last part in the restart; their agents were told")


def _save_history(state: ListenerState, last_saved: str | None = "") -> str | None:
    """Return the exact saved snapshot, or None to retry on the next tick."""
    # A shutdown save and the background saver must take their snapshots
    # in write order. The audio lock is released before encoding to JSON.
    with _HISTORY_SAVE_LOCK:
        snapshot = state.snapshot_for_restart()
        encoded = json.dumps(snapshot)
        if encoded == last_saved:
            return last_saved
        try:
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            temporary = HISTORY_FILE.with_suffix(".json.tmp")
            temporary.write_text(encoded)
            temporary.replace(HISTORY_FILE)
            pending_temporary = PENDING_FILE.with_suffix(".json.tmp")
            pending_temporary.write_text(json.dumps(snapshot["pending"]))
            pending_temporary.replace(PENDING_FILE)
        except OSError:
            state.attention.open("history", "history_unsaved")
            if last_saved is not None:  # one warning per run of consecutive failures
                state.add_event("history_save_error", "Could not save conversation history. Check available storage.")
                _log("[history] could not save conversation history")
            return None
        state.attention.resolve("history")
        return encoded


def _history_saver(state: ListenerState) -> None:
    last_saved = ""
    timer = threading.Event()
    while True:
        timer.wait(HISTORY_SAVE_SECONDS)
        last_saved = _save_history(state, last_saved)
        settings.retry_unsaved(state, SETTINGS_FILE)


def _snooze_waker(state: ListenerState) -> None:
    """Bring snoozed conversations back when their time comes."""
    while True:
        threading.Event().wait(SNOOZE_CHECK_SECONDS)
        try:
            wake_snoozed(state)
        except Exception as error:  # a bad tick must not end the waking
            _log(f"snooze check failed: {error}")


def _poll_credits(state: ListenerState) -> None:
    """Refresh the team's remaining prepaid credits once a minute."""
    management_key = os.environ.get(MANAGEMENT_KEY_ENV_VAR)
    team_id = os.environ.get(TEAM_ID_ENV_VAR)
    url = f"https://management-api.x.ai/v1/billing/teams/{team_id}/prepaid/balance"
    while True:
        try:
            response = httpx.get(
                url, headers={"Authorization": f"Bearer {management_key}"}, timeout=10
            )
            if response.status_code == httpx.codes.OK:
                cents = float(response.json().get("total", {}).get("val", 0))
                state.set_credits_usd(abs(cents) / 100)
        except (httpx.HTTPError, ValueError):
            pass
        threading.Event().wait(CREDITS_POLL_SECONDS)


UTTERANCE_AUDIO_DIR = CONFIG_DIR / "utterance_audio"
UTTERANCE_AUDIO_KEEP = 200


def _archive_utterance_audio(utterance_id: int, wav_bytes: bytes) -> None:
    """Save one utterance's WAV; keep only the newest UTTERANCE_AUDIO_KEEP."""
    try:
        UTTERANCE_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        (UTTERANCE_AUDIO_DIR / f"{stamp}-u{utterance_id}.wav").write_bytes(wav_bytes)
        stale = sorted(UTTERANCE_AUDIO_DIR.glob("*.wav"))[:-UTTERANCE_AUDIO_KEEP]
        for path in stale:
            path.unlink(missing_ok=True)
    except OSError:
        pass  # archiving is best-effort; transcription must not suffer


def _mic_error(state: ListenerState, warning: str, detail: str = "", *, about: str = "microphone") -> None:
    """Warn once per outage. While the Mac sleeps every retry fails, all
    night: the log keeps each attempt, the warnings trail keeps the fact."""
    if state.attention.is_news(about, warning):
        state.add_event("mic_error", detail or warning)


def _open_input_stream(state, config, on_audio, wanted: str) -> OpenedInput:
    """Open the wanted microphone or its stand-in. This runs on a guard's
    worker thread, maybe after the capture loop stopped waiting for it, so it
    does not say which microphone is in use; _use_input does."""
    stream, device = _open_selected_input_stream(state, config, on_audio, wanted=wanted)
    hardware = device or 'system default'
    if stream is not None:
        try:
            hardware = str(sd.query_devices(stream.device, 'input')['name'])
        except (AttributeError, KeyError, TypeError, ValueError, sd.PortAudioError):
            pass  # Keep the known selection if device metadata is unavailable.
    return OpenedInput(stream, device, wanted, hardware)


def _use_input(state: ListenerState, history: MicrophoneHistory, current: OpenedInput | None) -> None:
    """Publish what the capture loop listens to now; None is no microphone."""
    state.set_active_input_device(current.device if current is not None else "")
    if current is not None:
        history.record(current.hardware, current.device, current.wanted)


def _open_selected_input_stream(
    state: ListenerState, config: VadConfig, on_audio, *, wanted: str | None = None
) -> tuple["sd.InputStream | None", str]:
    """Open the wanted microphone, falling back to the system default.

    Returns (stream, opened) where `opened` is the device actually in use:
    the wanted name or "" for the system default. A missing native device
    returns no stream and is retried by the capture loop.

    The user's PICK is never rewritten here (#41): a device that is missing
    right now - unplugged headphones, a dock mid-switch, PortAudio refusing
    to reopen during a hardware change - falls back for the moment, and the
    capture loop keeps retrying the pick until it comes back. Rewriting the
    pick with the fallback is what made the selection lose the user’s intended microphone.
    """
    selected = state.input_device if wanted is None else wanted
    options = {"device": selected} if selected else {}
    input_stream = None
    started = time.monotonic()
    try:
        input_stream = sd.InputStream(
            samplerate=config.sample_rate,
            channels=1,
            dtype="int16",
            blocksize=config.frame_samples,
            callback=on_audio,
            **options,
        )
        input_stream.start()
    except (sd.PortAudioError, ValueError) as error:
        if input_stream is not None:
            input_stream.close()
        seconds = time.monotonic() - started
        if not selected:
            _log(f"[mic] no native microphone available after {seconds:.1f} s ({error}) — will retry")
            state.attention.open("microphone", "no_microphone")
            _mic_error(state, "No native microphone is available. Connect a microphone or check system permissions; Noisy Studio will retry.")
            return None, ""
        _log(f"[mic] cannot open '{selected}' after {seconds:.1f} s: {error} — using system default for now, will retry")
        _mic_error(state, f"cannot open the selected microphone '{selected}' — system default for now, retrying",
                   about="preferred microphone")
        stream, opened = _open_selected_input_stream(state, config, on_audio, wanted="")
        return stream, opened
    _log(f"[mic] listening on {selected or 'system default'} — opened after {time.monotonic() - started:.1f} s")
    return input_stream, selected


def _close_input_stream(stream: "sd.InputStream | None") -> None:
    if stream is not None:
        stream.stop()
        stream.close()


def _reinitialize_portaudio() -> None:
    sd._terminate()
    sd._initialize()


def load_saved_characters(state: ListenerState) -> None:
    """Restore legacy or per-session characters and persist their canonical shape."""
    try:
        saved_chars = json.loads(CHARACTER_FILE.read_text())
        # New format: {agent: character}. Old format: a single character dict.
        if saved_chars and all(isinstance(v, dict) for v in saved_chars.values()):
            # Fold path-keyed buckets onto their session id (#107). A
            # session used to be saved under both spellings, so restoring
            # the file as-is handed the same tab two characters - and the
            # one that won decided which voice you heard after a restart.
            by_identity: dict[str, dict] = {}
            for agent_key, char in saved_chars.items():
                key = canonical_identity(agent_key)
                # The id-keyed bucket is the one the hooks keep writing, so
                # it wins; a path-only bucket is simply renamed.
                if key in by_identity and is_transcript_path(agent_key):
                    continue
                by_identity[key] = char
            if len(by_identity) != len(saved_chars):
                _log(f"[character] folded {len(saved_chars) - len(by_identity)} duplicate identity bucket(s) (#107)")
            for agent_key, char in by_identity.items():
                state.set_character(char, agent_key)
        else:
            state.set_character(saved_chars)
        moved = state.rehome_default_voice_copies()
        if moved:
            _log(f"[character] {len(moved)} tab(s) moved off the shared default voice (#54)")
        if moved or state.all_characters() != saved_chars:
            save_characters(state)
    except (OSError, ValueError, AttributeError):
        pass


def migrate_audio_settings(state: ListenerState, saved: dict) -> None:
    if isinstance(saved, dict) and (saved.get("input_device") == "browser" or "output_device" in saved):
        if saved.get("input_device") == "browser":
            state.set_input_device("")
        save_settings(state)
        state.add_event("settings_migrated", "Audio settings updated to native microphone and system speakers")


def run(config: VadConfig | None = None) -> None:
    state = ListenerState()
    previous_quit_handler = signal.getsignal(signal.SIGTERM)  # _run installs its own
    try:
        state.live_sessions.bind(state)
        _run(state, config or VadConfig())
    finally:
        # None: a handler installed outside Python, which cannot be put back.
        if previous_quit_handler is not None and threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, previous_quit_handler)
        _shutdown_audio(state)


def _shutdown_audio(state: ListenerState) -> None:
    state.shutdown_speech()
    try:
        AudioCallGuard(_log).run("closing real-time sessions", state.live_sessions.shutdown)
    except Exception as error:
        _log(f"[shutdown] failed to close real-time sessions: {error}")


def _exit_daemon(state: ListenerState, reason: str, budget: float) -> None:
    """The one way the daemon ends: save, tear down audio, then os._exit.

    The steps run on their own thread, so a stalled disk or a wedged audio
    device cannot hold the process up, and each step's failure is contained
    so the next one still runs (#217). Saving comes before audio because
    only the save matters after exit. Every caller waits for the steps at
    most its own budget and then exits, so the earliest deadline wins: a
    later caller (a quit during a graceful exit, the watchdog's hard stop)
    neither runs the steps a second time nor waits longer than it may.
    """
    global _exit_steps_thread
    try:
        with _EXIT_LOCK:
            # Finished steps mean their caller is exiting this instant.
            if _exit_steps_thread is None or not _exit_steps_thread.is_alive():
                _exit_steps_thread = threading.Thread(
                    target=_exit_steps, args=(state, reason), name="daemon-exit", daemon=True,
                )
                _exit_steps_thread.start()
            steps = _exit_steps_thread
        steps.join(budget)
    finally:
        os._exit(0)  # bypasses run()'s finally; the steps above replace it


def _exit_steps(state: ListenerState, reason: str) -> None:
    # Nothing accepted after the final snapshot may be lost silently. And no
    # log line before the save: a blocked stdout (a paused terminal, a FIFO
    # into tee) must not use up the budget the save needs.
    problems = [
        _attempt("closing speech admission", state.speech.close_admission),
        _attempt("saving history", lambda: _save_history(state)),
    ]
    for line in (reason, *filter(None, problems)):
        _log_quietly(f"[shutdown] {line}")
    audio_problem = _attempt("closing audio", lambda: _shutdown_audio(state))
    if audio_problem:
        _log_quietly(f"[shutdown] {audio_problem}")


def _attempt(label: str, step) -> str | None:
    """Run one exit step; a failure is described, never raised."""
    try:
        step()
    except Exception as error:  # noqa: BLE001 - the next exit step must still run
        return f"{label} failed: {error!r}"
    return None


def _log_quietly(message: str) -> None:
    try:
        _log(message)
    except Exception:  # noqa: BLE001 - the log may be what is failing
        pass


def _parent_watchdog(state: ListenerState, parent: int) -> None:
    # The app that spawned us may die without SIGTERM (crash, force
    # quit). "Not detached" does not protect against that: the engine
    # would live on as an orphan holding the microphone. Exit when the
    # parent named in the environment is gone.
    while _parent_alive(parent):
        time.sleep(2)
    state.schedule_shutdown(0)
    # Logged off this thread: a stdout that blocks must not hold up the hard stop.
    threading.Thread(
        target=_log_quietly, args=("[daemon] parent process gone - shutting down",), daemon=True,
    ).start()
    # The shutdown watcher lets a recording finish. Then a hard stop at most
    # QUIT_EXIT_BUDGET_SECONDS later, 7 s in all, even with an exit under way.
    time.sleep(5)
    _exit_daemon(state, "hard stop: the parent is gone and the listener is still busy", QUIT_EXIT_BUDGET_SECONDS)


def _install_quit_handler(state: ListenerState) -> None:
    """Exit through _exit_daemon on SIGTERM, which the desktop app sends on quit.

    Python runs the handler on the main thread between bytecodes, possibly
    while that thread holds the state or history lock, so the handler only
    starts the exit on a thread of its own (#218).
    """
    def on_quit(_signum, _frame) -> None:
        threading.Thread(
            target=_exit_daemon, args=(state, "quit requested (SIGTERM)", QUIT_EXIT_BUDGET_SECONDS),
            name="quit", daemon=True,
        ).start()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, on_quit)


def _shutdown_watcher(state: ListenerState) -> None:
    while not state.claim_scheduled_shutdown():
        time.sleep(0.5)
    # Only a paused player can be left once the claim is made (#214). It is
    # frozen, so it would outlive the daemon as a stopped process; its card
    # is already parked as unheard, so cutting it loses nothing. No log line
    # here: a blocked stdout must not hold up the save.
    problem = _attempt("cutting a paused clip", state.stop_playback)
    reason = "graceful exit (requested via /shutdown)"
    _exit_daemon(state, f"{reason}; {problem}" if problem else reason, EXIT_BUDGET_SECONDS)


def _run(state: ListenerState, config: VadConfig) -> None:
    port = int(os.environ.get(PORT_ENV_VAR, str(DEFAULT_PORT)))
    from noisy_studio import playback
    state.stop_playback = playback.stop_all_players  # Focus cuts the conversation you leave
    from noisy_studio.listener.task_progress import TaskProgressStore
    state.task_progress = TaskProgressStore(CONFIG_DIR / "task-progress.json")
    state.microphone_sample.sample_rate = config.sample_rate
    state.set_mode(os.environ.get(MODE_ENV_VAR, "live"))
    state.set_language(os.environ.get(STT_LANGUAGE_ENV_VAR, ""))
    state.set_input_device(os.environ.get(INPUT_DEVICE_ENV_VAR, ""))
    load_saved_characters(state)
    # A voice a speaker earned is theirs across restarts too - the ledger is
    # only meaningful if it outlives the process that wrote it.
    try:
        state.load_voice_claims(json.loads(VOICE_CLAIMS_FILE.read_text()))
    except (OSError, ValueError, AttributeError):
        pass
    # Chat-platform bubble colors follow the same rule.
    try:
        state.load_speaker_colors(json.loads(SPEAKER_COLORS_FILE.read_text()))
    except (OSError, ValueError, AttributeError):
        pass
    saved = settings.restore(state, SETTINGS_FILE)
    migrate_audio_settings(state, saved)
    cut_off = _load_history(state)
    threading.Thread(target=_history_saver, args=(state,), daemon=True).start()
    # Conversations (the harness-contract view of the tabs) persist across
    # restarts: keys, aliases, titles and order come back; every tab starts
    # deaf until its session's next hook proves someone is listening.
    from noisy_studio.listener.conversations import ConversationRegistry

    state.conversations = ConversationRegistry(path=CONFIG_DIR / "conversations.json")
    for key in state.conversations.visible_keys():
        conversation = state.conversations.get(key)
        if conversation is not None:
            state.register_agent(key, conversation.label())
    # Snoozes persist; one that fell due while the daemon was down wakes on
    # the first check.
    threading.Thread(target=_snooze_waker, args=(state,), daemon=True, name="snooze-waker").start()
    # Providers own integration I/O; the core supplies queue ownership and receipts.
    from noisy_studio.harness.provider import Speech
    for item in state.snapshot_transcripts():
        state.submit_speech(Speech(item["utterance_id"], item["addressee"], item["text"], item["timestamp"]))
    state.conversations.providers.start(state.record_delivery, state.reserve_speech, lambda: state.recording, state.restore_delivery)
    _close_cut_off_messages(state, cut_off)
    # Global PTT hotkeys (#25): armed only when a key is configured. The
    # listener hangs off the state so the /settings endpoint can rearm it.
    from noisy_studio.listener import hotkey as hotkey_mod
    from noisy_studio.listener.dictation import Dictation
    from noisy_studio.listener.hotkey import HotkeyListener

    # Dictate anywhere: transcripts of dictation utterances are pasted into
    # the focused app; the dictate hotkey starts and stops a session.
    state.dictation = Dictation(state, _log)
    hotkeys = HotkeyListener(state, _log, state.dictation)
    state.hotkey_listener = hotkeys
    state.fill_default_hotkeys(hotkey_mod.DEFAULT_HOTKEYS)  # never overrides a stored value
    # Boot never prompts (#97); conversations' own talk keys arm with the rest.
    hotkeys.configure_bindings(state.hotkeys, talk_keys=state.conversations.talk_keys())

    parent = os.environ.get(PARENT_PID_ENV_VAR, "")
    if parent.isdigit():
        threading.Thread(target=_parent_watchdog, args=(state, int(parent)), daemon=True, name="parent-watchdog").start()

    threading.Thread(target=_shutdown_watcher, args=(state,), daemon=True).start()
    _install_quit_handler(state)  # only now: an exit before _load_history would save an empty history
    server = start_http_api(state, port)
    state.conversations.providers.start_waking(state.record_delivery, lambda: state.recording, state.pending_send)
    if os.environ.get(MANAGEMENT_KEY_ENV_VAR) and os.environ.get(TEAM_ID_ENV_VAR):
        threading.Thread(target=_poll_credits, args=(state,), daemon=True).start()
    frames: StampedFrames[np.ndarray] = StampedFrames()
    stt_executor = warning_log.WatchedExecutor(max_workers=1)
    capture = NativeCapture(
        state, config, stt_executor,
        # Capture is muted while the agent speaks, so the microphone does
        # not hear the speakers; a held key must still be heard (#61, #64).
        barge_in=lambda dictating: speech.ptt_barge_in(state, dictating=dictating),
        archive=_archive_utterance_audio,
    )
    # Push dashboard snapshots independently of native audio capture.
    from noisy_studio.listener.http_api import state_snapshot

    server.state_stream = start_state_stream(
        port, snapshot=lambda: state_snapshot(state), events_since=state.events_since,
    )

    def on_audio(indata: np.ndarray, *_args: object) -> None:
        if state.user_muted:
            state.microphone_sample.feed(indata[:, 0].tobytes())
        frames.put(indata[:, 0].copy())

    _log(f"noisy-studio-listener: mic on, API at http://127.0.0.1:{port}")
    _log("Endpoints: GET /drain /status, POST /speak /pause /resume. Ctrl+C to stop.")

    microphone_history = MicrophoneHistory(state, CONFIG_DIR / "microphone-state.json")
    audio_calls = AudioCallGuard(_log)
    mic = MicrophoneInput(
        audio_calls, _log,
        open_input=lambda wanted: _open_input_stream(state, config, on_audio, wanted),
        close_stream=_close_input_stream,
    )
    wanted_device = state.input_device  # the pick we last acted on
    last_pick_retry = time.monotonic()
    stall_streak = 0  # consecutive reopens that never produced a frame
    sleep_watch = SleepWatch(time.time, time.monotonic)
    talk_key_held = False
    retry_now = False  # the wait before the next reopen no longer makes sense

    def input_changed() -> None:
        nonlocal last_pick_retry
        _use_input(state, microphone_history, mic.current)
        last_pick_retry = time.monotonic()
        frames.restart()

    def audio_system_not_responding() -> None:
        state.attention.open("microphone", "microphone_stuck")
        _mic_error(
            state,
            "The audio system is not responding; Noisy Studio keeps retrying. "
            "Restart the app if the microphone does not come back.",
        )

    def open_input() -> None:
        nonlocal wanted_device
        wanted_device = state.input_device
        answered = mic.open(wanted_device)
        input_changed()
        if not answered:
            audio_system_not_responding()

    def adopt_late_input() -> bool:
        nonlocal wanted_device
        if not mic.adopt_late(state.input_device):
            return False
        wanted_device = mic.current.wanted
        input_changed()
        state.add_event("mic", "input opened late")
        return True

    try:
        open_input()
        try:
            def reopen_input(reason: str, kind: str = "mic") -> None:
                nonlocal last_pick_retry
                if audio_calls.wedged:
                    # Never touch PortAudio under a call still stuck in it.
                    _log(f"[mic] {reason} — still waiting for the audio system")
                    audio_system_not_responding()
                    last_pick_retry = time.monotonic()
                    return
                if adopt_late_input():
                    return  # it came back since the loop last looked
                _log(f"[mic] {reason} — reopening input stream")
                if kind == "mic_error":
                    _mic_error(state, reason.split(",")[0], f"input reopened: {reason}")  # without ", attempt 3"
                else:
                    state.add_event(kind, f"input reopened: {reason}")
                capture.reset_input()
                released = mic.close()
                # PortAudio enumerates devices ONCE per initialization, so a
                # microphone plugged in after daemon start is invisible to
                # this process even though /devices (a fresh subprocess)
                # lists it - the root of issue #41. With our only input
                # stream now closed, re-initializing PortAudio is safe and
                # refreshes the device table, so the reopen below can find
                # the newcomer. A concurrent TTS playback stream would make
                # the reinit throw - then we keep the old instance and log.
                # Never terminate PortAudio under a call still stuck in it.
                if released and state.live_sessions.agents:
                    # Reinitializing PortAudio under a real-time session's open
                    # output stream kills it (or hangs): a session would stay
                    # billed with no sound. End them first; their unvoiced
                    # answers go back to catch-up.
                    released, _ = audio_calls.run(
                        "ending real-time sessions",
                        lambda: state.live_sessions.stop(reason="ended: the microphone was reopened"),
                    )
                if released:
                    try:
                        if audio_calls.run("PortAudio reinit", _reinitialize_portaudio)[0]:
                            _log("[mic] PortAudio reinitialized - device table refreshed")
                    except Exception as error:  # noqa: BLE001 - keep the old instance
                        _log(f"[mic] PortAudio reinit skipped: {error}")
                open_input()

            while True:
                frame, frame_gap = None, 0.0
                try:
                    frame, frame_gap = frames.get(
                        timeout=FRAME_WAIT_SECONDS if mic.current is not None else NO_INPUT_WAIT_SECONDS)
                except queue.Empty:
                    pass
                if adopt_late_input():
                    continue  # this frame's gap spans the whole wait for the stream
                # The Mac is awake again, or the user wants to talk right now:
                # the failures so far say nothing about the next attempt.
                was_held, talk_key_held = talk_key_held, state.ptt_held
                if sleep_watch.woke() or (talk_key_held and not was_held):
                    retry_now = True
                if frame is None or mic.current is None:
                    # Nothing to listen to; a frame can still come from a
                    # stream that is opening late or being closed.
                    if state.input_device != wanted_device and not audio_calls.wedged:
                        stall_streak = 0
                        reopen_input("input device switched")
                    elif (retry_now and not audio_calls.wedged) or time.monotonic() - last_pick_retry >= stall_retry_seconds(
                        stall_streak, FRAME_WAIT_SECONDS if mic.current is not None else PICK_RETRY_SECONDS
                    ):
                        # No frames at all - the fallback is as dead as the
                        # pick. Every reopen also retries the pick, so one
                        # branch covers both, backing off while nothing works.
                        stall_streak = 1 if retry_now else stall_streak + 1
                        retry_now = retry_now and audio_calls.wedged  # still owed while an open hangs
                        if mic.current is not None and stall_streak > 1:  # one reopen often cures it
                            state.attention.open("microphone", "microphone_stuck")
                        reason = "no audio frames (stream stalled)" if mic.current is not None else "no input stream"
                        suffix = f", attempt {stall_streak}" if stall_streak > 1 else ""
                        reopen_input(f"{reason}{suffix}", kind="mic_error")
                    continue
                stall_streak = 0
                retry_now = False
                state.attention.resolve("microphone")  # it delivers sound
                if mic.device == state.input_device:
                    state.attention.resolve("preferred microphone")
                now = time.monotonic()
                if state.input_device != wanted_device:
                    reopen_input("microphone switched")
                    continue  # this frame may still be the old stream's
                if (
                    mic.device != state.input_device
                    and now - last_pick_retry >= PICK_RETRY_SECONDS
                    and not capture.is_recording
                ):
                    # Running on the fallback while the user's pick is
                    # missing: try the pick again - it comes back by itself
                    # when the headset or dock reappears (#41). Never in the
                    # middle of a sentence: the retry waits for it to end.
                    reopen_input("retrying the preferred microphone")
                    continue
                # The microphone delivered nothing for a while (measured at
                # capture, so a slow loop does not count): stale PortAudio
                # buffers after sleep/wake.
                if frame_gap > AUDIO_GAP_REOPEN_SECONDS:
                    reopen_input(f"{frame_gap:.0f}s audio gap (sleep/device change?)")
                    continue
                capture.feed(frame, now)
        except KeyboardInterrupt:
            _log("noisy-studio-listener: stopping")
        finally:
            state.speech.close_admission()
            _save_history(state)
            server.shutdown()
            stt_executor.shutdown(wait=False)
    finally:
        for stream in mic.retire():
            AudioCallGuard(_log).run("closing the input stream", partial(_close_input_stream, stream))


def main() -> None:
    if "--version" in sys.argv[1:]:
        # Lets a build assert what it froze (#100) without opening audio.
        print(DAEMON_VERSION)
        return
    if "--list-devices" in sys.argv[1:]:
        # The frozen daemon's device probe (see http_api._device_probe_command):
        # a fresh PortAudio instance, JSON on stdout, no server, no mic.
        import json as _json

        devices = sd.query_devices()
        default_in = sd.default.device[0]
        print(_json.dumps([
            {"name": d["name"], "default": i == default_in}
            for i, d in enumerate(devices) if d["max_input_channels"] > 0
        ]))
        return
    warning_log.watch_unhandled_exceptions()
    try:
        run()
    except sd.PortAudioError as error:
        print(f"Cannot open microphone: {error}", file=sys.stderr)
        print(
            "Hint: check microphone permission in System Settings, reconnect your "
            "microphone, and select an available input device in Noisy Studio.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
