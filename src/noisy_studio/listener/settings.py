"""Serialize preference writes without holding the audio lock during disk I/O."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading

from noisy_studio.config_dir import CONFIG_DIR_ENV_VAR, belongs_to_installed_app
from noisy_studio.listener import tuning
from noisy_studio.listener.pinned import KEEP_PLACE, set_pinned
from noisy_studio.listener.state import LISTENING_MODES, ListenerState

_WRITE_LOCK = threading.Lock()
_LEGACY_KEYS = {"ptt_hold_key": "hold", "ptt_toggle_key": "toggle", "ptt_cancel_key": "scratch"}
UNREADABLE_SHORTCUT = {
    "kind": "invalid",
    "detail": "The saved shortcut could not be read, so it is off. Pick a key to set it again.",
}


def restore(state: ListenerState, path: Path) -> dict:
    """Load valid preferences independently, preserving defaults for damaged fields."""
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(saved, dict):
        return {}

    patch = {}
    for name in tuning.FIELDS:
        if name in saved:
            try:
                patch.update(tuning.parse_patch({name: saved[name]}))
            except ValueError:
                state.add_event("settings_error", f"Ignored invalid saved preference: {name}")
    state.apply_tuning(patch)
    for name in ("mode", "listening_mode"):
        if name in saved:
            try:
                apply = _mode_setter(state, name, saved[name])
                apply(saved[name])
            except ValueError:
                state.add_event("settings_error", f"Ignored invalid saved preference: {name}")
    if "pinned_agents" in saved:
        try:
            state.pins.replace(saved["pinned_agents"])
        except ValueError:
            state.add_event("settings_error", "Ignored invalid saved preference: pinned_agents")
    bindings, unreadable = _saved_bindings(saved)
    if unreadable:
        plural = "s" if len(unreadable) > 1 else ""
        state.add_event("settings_error", f"Ignored invalid saved shortcut{plural}: {', '.join(unreadable)}")
    # Found on an earlier boot and stored as "" since: still unpicked, so still named.
    earlier = saved.get("unreadable_hotkeys")
    if isinstance(earlier, list):
        unreadable += [a for a in earlier if isinstance(a, str) and bindings.get(a) == "" and a not in unreadable]
    state.set_hotkeys(bindings)
    state.unreadable_hotkeys = dict.fromkeys(unreadable, UNREADABLE_SHORTCUT)
    agent = saved.get("active_agent")
    if isinstance(agent, str) and agent:
        state.restore_active_agent(agent)
    return saved


def _saved_bindings(saved: dict) -> tuple[dict[str, str], list[str]]:
    """The stored shortcuts, and the actions whose stored value cannot be
    read. Those are stored as "" - off, like a key the user cleared, so no
    default refills them and a damaged file cannot arm a microphone key the
    user never picked - and named, unlike a cleared key (#202)."""
    from noisy_studio.listener.hotkey import ACTIONS

    stored = saved.get("hotkeys")
    if isinstance(stored, dict):
        stored = dict(stored)
    else:
        # Pre-#104 settings had three named keys instead of an action map;
        # every later file writes them beside it.
        stored = {action: saved.get(key, "") for key, action in _LEGACY_KEYS.items()}
        if "hotkeys" in saved:
            # The map is damaged: the actions the legacy keys do not mirror are lost.
            stored.update({action: None for action in ACTIONS if action not in stored})
    unreadable = [action for action, value in stored.items() if not isinstance(value, str)]
    return {action: value if isinstance(value, str) else "" for action, value in stored.items()}, unreadable


def status_fields(state: ListenerState) -> dict:
    # detection_mode belongs to the same locked snapshot as the PTT lease.
    return {name: getattr(state, name) for name in tuning.FIELDS if name != "detection_mode"}


def save(state: ListenerState, path: Path) -> None:
    with _WRITE_LOCK:
        _write(state, path, _snapshot(state))


def retry_unsaved(state: ListenerState, path: Path) -> None:
    """While the footer says settings cannot be saved, keep trying: the last
    change reaches the disk and the footer clears without another one."""
    if state.attention.is_open("settings"):
        try:
            save(state, path)
        except OSError:
            pass  # still open; the next tick tries again


def _mode_setter(state: ListenerState, field: str, mode: object):
    if field == "listening_mode":
        if mode not in LISTENING_MODES:
            raise ValueError(f"mode must be one of {', '.join(LISTENING_MODES)}")
        return state.set_listening_mode
    if field != "mode":
        raise ValueError("unknown mode field")
    if mode not in ("batch", "live"):
        raise ValueError("mode must be 'batch' or 'live'")
    return state.set_mode


def update_mode(state: ListenerState, path: Path, field: str, mode: object) -> dict:
    """Focus can cut an audible clip. Only switch after the write succeeds."""
    apply = _mode_setter(state, field, mode)
    with _WRITE_LOCK:
        _write(state, path, {**_snapshot(state), field: mode})
        apply(mode)
    state.add_event(field, mode if field == "listening_mode" else f"transcription mode switched to {mode}")
    return {field: mode}


def update_pinned(state: ListenerState, path: Path, name: str, pinned: bool, before: object = KEEP_PLACE) -> list[str]:
    """Unpinning can cut an audible clip. Only apply after the write succeeds.
    The write lock covers read, save and apply, so concurrent pins neither
    lose one another nor leave the file behind memory."""
    with _WRITE_LOCK:
        _store(path, {**_snapshot(state), "pinned_agents": state.pins.changed(name, pinned, before)})
        return set_pinned(state, name, pinned, before)


def update(state: ListenerState, path: Path, body: dict) -> dict:
    if not isinstance(body, dict):
        raise ValueError("settings must be an object")
    patch = tuning.parse_patch(body)
    bindings = _bindings(body)
    if not patch and bindings is None:
        raise ValueError("no known setting in body")

    with _WRITE_LOCK:
        result = dict(patch)
        if bindings is not None:
            stored, problems = _prepare_hotkeys(state, bindings)
            patch["hotkeys"] = stored
            result.update(hotkeys=stored, hotkey_problems=problems, **_legacy_keys(stored))

        _write(state, path, {**_snapshot(state), **patch})
        state.apply_tuning(patch)
        if patch.get("detection_mode") == "auto":
            state.release_ptt()
        if bindings is not None:
            for action, chord in bindings.items():
                if stored.get(action) == chord:  # the user picked it again
                    state.unreadable_hotkeys.pop(action, None)
            try:
                _rearm(state, stored, bindings)
                state.attention.resolve("shortcuts")
            except (OSError, ValueError, RuntimeError):
                state.attention.open("shortcuts", "shortcuts_off")
                state.add_event("hotkey_error", "Settings saved, but keyboard shortcuts could not be activated.")
        return result


def _snapshot(state: ListenerState) -> dict:
    values = {name: getattr(state, name) for name in (
        *tuning.FIELDS, "mode", "listening_mode", "active_agent", "hotkeys",
    )}
    # An unreadable shortcut is stored as "" like a cleared one; this keeps
    # them apart. Restore drops a name whose action has a key again.
    return {**values, "unreadable_hotkeys": sorted(state.unreadable_hotkeys), "pinned_agents": state.pins.snapshot()}


def _write(state: ListenerState, path: Path, values: dict) -> None:
    try:
        _store(path, values)
    except OSError:
        state.attention.open("settings", "settings_unsaved")
        raise
    state.attention.resolve("settings")


def _store(path: Path, values: dict) -> None:
    if belongs_to_installed_app(path):
        raise PermissionError(f"A checkout may not save over the installed app's settings; set {CONFIG_DIR_ENV_VAR}")
    values.update(_legacy_keys(values["hotkeys"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False, encoding="utf-8", mode="w") as file:
        json.dump(values, file)
        file.close()
        Path(file.name).replace(path)


def _legacy_keys(hotkeys: dict) -> dict:
    return {name: hotkeys.get(action, "") for name, action in _LEGACY_KEYS.items()}


def _bindings(body: dict) -> dict | None:
    if "hotkeys" not in body and not _LEGACY_KEYS.keys() & body.keys():
        return None
    hotkeys = body.get("hotkeys", {})
    if not isinstance(hotkeys, dict):
        raise ValueError("hotkeys must be an object")
    patch = {action: body[key] for key, action in _LEGACY_KEYS.items() if key in body}
    patch.update(hotkeys)
    if not all(isinstance(chord, str) for chord in patch.values()):
        raise ValueError("hotkeys must contain chord strings")
    return patch


def _prepare_hotkeys(state: ListenerState, patch: dict[str, str]) -> tuple[dict, dict]:
    """Merge a hotkey patch (#104). A chord that would collide with another
    action, or cannot be parsed, is NOT stored - the user sees the problem
    next to the field and the previous binding survives. System-shortcut
    warnings are stored and reported."""
    from noisy_studio.listener import hotkey as hotkey_mod
    from noisy_studio.listener import talk_keys
    from noisy_studio.listener.chords import problems

    known = {a: str(t or "") for a, t in patch.items() if a in hotkey_mod.ACTIONS}
    current = state.hotkeys
    proposed = {**current, **known}
    # A chord a conversation owns as its talk key is taken, like any other.
    # Talk keys go first, so the action's report says who already has it.
    found = problems(
        {**talk_keys.taken_by_conversations(state.conversations), **{a: t for a, t in proposed.items() if t}},
        talk_keys.display_names(state.conversations),
    )
    rejected = {}
    for action in known:
        kind = found.get(action, {}).get("kind")
        if kind in ("collision", "invalid"):
            rejected[action] = found[action]
            proposed[action] = current.get(action, "")  # keep what was there
    reported = {**problems({a: t for a, t in proposed.items() if t}), **rejected}
    return proposed, reported


def _rearm(state: ListenerState, stored: dict, patch: dict) -> None:
    listener = getattr(state, "hotkey_listener", None)
    if listener is not None:
        listener.configure_bindings(stored, may_prompt=True)
    controller = getattr(state, "dictation", None)
    if patch.get("dictate") and stored.get("dictate") and controller is not None:
        # Binding the dictate key is the user action that may show the
        # Accessibility prompt, as picking a key does for Input Monitoring.
        controller.request_permission()
