"""Role-specific card lifecycle codes. Text prefixes are for uncoded cards only.

A provider receipt can advance a card to a same-named state. Only delivery_state
is a transport receipt: the card can change again independently (e.g. recovery).
Live cards use the same display lifecycle but have live=True and never enter
the delivery queue. Their final text must not trigger a delivery cue.
"""

_USER = {
    "recording": "recording", "transcribing": "transcribing", "ready": "ready",
    "delivered": "delivered", "empty": "empty", "dropped": "dropped",
    "undelivered": "undelivered", "transcription error": "error", "cancelled": "cancelled",
    "delivery unknown": "unknown", "sent": "sent", "delivery uncertain": "uncertain",
    "unavailable": "unavailable", "delivery rejected": "rejected",
    "accepted": "accepted", "delivery confirmed": "confirmed",
}
_AGENT = {
    "queued — waiting": "holding", "queued": "queued", "waiting": "holding",
    "synthesizing": "synthesizing", "ready": "ready", "playing": "playing",
    "played": "played", "unheard": "unheard", "skipped": "skipped", "error": "error",
}
_PREFIXES = {"user": _USER, "claude": _AGENT, "daemon": _AGENT}


def status_code(role: str, text: str, code: str | None = None) -> str | None:
    prefixes = _PREFIXES.get(role, {})
    if code in prefixes.values():
        return code
    legacy = str(text).lower()
    return next((value for prefix, value in prefixes.items() if legacy.startswith(prefix)), None)


def apply_status(card: dict, fields: dict) -> None:
    """Commit wording and code together, including late updates to settled replays."""
    if "status" not in fields:
        card.update(fields)
        return
    role = card["role"]
    code = status_code(role, fields["status"], fields.get("status_code"))
    if role in ("claude", "daemon"):
        if card.get("status_code") in ("skipped", "played"):
            fields["status"], code = card["status"], card["status_code"]
        elif code in ("unheard", "error") and card.get("replay_settled_status"):
            fields["status"] = card["replay_settled_status"]
            code = status_code(role, fields["status"], card.get("replay_settled_code"))
    card.update(fields)
    if code:
        card["status_code"] = code
    else:
        card.pop("status_code", None)


def restore_card(item: dict) -> dict:
    """Old snapshots only saved the display text. A saved queue may revive a dropped card."""
    card = dict(item)
    role = card.get("role")
    code = status_code(role, card.get("status", ""), card.get("status_code"))
    if code:
        card["status_code"] = code
    if role == "user" and code in ("recording", "transcribing", "ready"):
        card.update(status="dropped — daemon restart", status_code="dropped")
    if role in ("claude", "daemon") and code in ("queued", "holding", "synthesizing", "ready", "playing"):
        apply_status(card, {"status": "unheard — daemon restarted", "status_code": "unheard"})
    return card
