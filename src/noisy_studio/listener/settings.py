"""Serialize preference writes without holding the audio lock during disk I/O."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading

from noisy_studio.listener import tuning
from noisy_studio.listener.state import ListenerState

_WRITE_LOCK = threading.Lock()
_LEGACY_KEYS = {"ptt_hold_key": "hold", "ptt_toggle_key": "toggle", "ptt_cancel_key": "scratch"}


def save(state: ListenerState, path: Path) -> None:
    with _WRITE_LOCK:
        _store(path, _snapshot(state))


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

        _store(path, {**_snapshot(state), **patch})
        state.apply_tuning(patch)
        if patch.get("detection_mode") == "auto":
            state.release_ptt()
        if bindings is not None:
            try:
                _rearm(state, stored, bindings)
            except (OSError, ValueError, RuntimeError):
                state.add_event("hotkey_error", "Settings saved, but keyboard shortcuts could not be activated.")
        return result


def _snapshot(state: ListenerState) -> dict:
    return {name: getattr(state, name) for name in (
        *tuning.FIELDS, "mode", "listening_mode", "active_agent", "hotkeys",
    )}


def _store(path: Path, values: dict) -> None:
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
