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
    "accepted": "accepted", "delivery confirmed": "confirmed", "not delivered": "expired",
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


def stored_code(card: dict) -> str | None:
    """An older daemon can change status while carrying unknown fields forward."""
    text = card.get("status", "")
    code = card.get("status_code") if card.get("status_coded_text") == text else None
    return status_code(card.get("role"), text, code)


# The user's words are still being recorded or recognized: a cancel can reach them (#27).
IN_FLIGHT = ("recording", "transcribing")


def in_flight(card: dict) -> bool:
    # A real-time session's transcript (live) already went to its model: nothing to cancel.
    return card.get("role") == "user" and not card.get("live") and stored_code(card) in IN_FLIGHT


def newest_in_flight(cards) -> dict | None:
    """The user's latest words still in flight: the ones a cancel means."""
    return next((card for card in reversed(cards) if in_flight(card)), None)


def set_status(card: dict, text: str, code: str | None) -> None:
    card["status"] = text
    if code:
        card.update(status_code=code, status_coded_text=text)
    else:
        card.pop("status_code", None)
        card.pop("status_coded_text", None)


def expire(card: dict | None) -> None:
    """Close a message that waited too long for its agent. It stays in view,
    unlike a dropped card: these are the user's words, and nobody got them."""
    if card is None or stored_code(card) not in ("ready", "dropped", "undelivered", "unavailable", "rejected"):
        return
    set_status(card, "not delivered — waited over a day", "expired")
    card.pop("delivery_state", None)
    card["delivery_detail"] = "It waited over a day, so it was not sent. Say it again if you still need it."


def apply_status(card: dict, fields: dict) -> None:
    """Commit wording and code together, including late updates to settled replays."""
    if "status" not in fields:
        card.update(fields)
        return
    role = card.get("role")
    text = fields["status"]
    code = status_code(role, text, fields.get("status_code"))
    if role == "user" and card.get("status_code") == "cancelled":
        # Final: recognition that finishes after a cancel cannot reopen the card (#27).
        text, code = card["status"], "cancelled"
    if role in ("claude", "daemon"):
        if card.get("status_code") in ("skipped", "played"):
            text, code = card["status"], card["status_code"]
        elif code in ("unheard", "error") and card.get("replay_settled_status"):
            text = card["replay_settled_status"]
            replay_code = card.get("replay_settled_code") if card.get("replay_coded_text") == text else None
            code = status_code(role, text, replay_code)
    card.update(fields)
    set_status(card, text, code)


def restore_card(item: dict) -> dict:
    """A saved queue may revive a dropped card."""
    card = dict(item)
    role = card.get("role")
    code = stored_code(card)
    if "status" in card:
        set_status(card, card["status"], code)
    if role == "user" and code in ("recording", "transcribing", "ready"):
        set_status(card, "dropped — daemon restart", "dropped")
    if role in ("claude", "daemon") and code in ("queued", "holding", "synthesizing", "ready", "playing"):
        apply_status(card, {"status": "unheard — daemon restarted", "status_code": "unheard"})
    return card
