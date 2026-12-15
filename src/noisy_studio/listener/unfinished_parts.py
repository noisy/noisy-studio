"""Long messages left without their final part (#38).

A message handed out in parts tells its agent "continues" until the final
part arrives, and the agent waits for it. Capture closes the message when
its last part brings no words (scratched, empty, failed). Two ways remain
for the final part never to come, and both end here with the same closing
note: the daemon stopped while a part was still in flight, or the user
recalled the final part from the queue after earlier parts went out.
"""

import time

from noisy_studio.harness import message_parts
from noisy_studio.listener.state import PENDING_MAX_AGE_SECONDS, ListenerState
from noisy_studio.listener.utterance_status import stored_code

# A part in these states at exit was lost with the process. A queued one
# ("ready") is not: it comes back with the waiting transcripts.
_IN_FLIGHT = ("recording", "transcribing")
LOST_IN_RESTART = "this part was lost in a restart"
RECALLED = "the user recalled this part"


def interrupted(saved: list | dict) -> set[int]:
    """The long messages that still had a part in flight when a saved
    history was written. Read before loading it: loading coerces those
    parts to dropped, like the ones settled by an earlier restart."""
    rows = saved if isinstance(saved, list) else [
        row for cards in (saved.get("conversations") or {}).values() for row in cards
    ] if isinstance(saved, dict) else []
    return {
        row["message_id"] for row in rows
        if isinstance(row, dict) and row.get("role") == "user" and isinstance(row.get("part"), int)
        and isinstance(row.get("message_id"), int) and not row.get("dictation") and stored_code(row) in _IN_FLIGHT
    }


def close_interrupted(state: ListenerState, message_ids: set[int], now: float | None = None) -> int:
    """Once the history, the waiting transcripts and the providers' journals
    are restored: end every message in `message_ids` whose final part is not
    on its way to the agent. Its last card is marked final, so the dashboard
    stops showing "continues…". The note goes only where an earlier part
    reached the agent, and not for a message older than any waiting
    transcript survives a restart (a day): replayed into a live turn, an old
    message does more harm than good. Returns how many notes were sent."""
    now = time.time() if now is None else now
    waiting = {item["utterance_id"] for item in state.snapshot_transcripts()}
    messages: dict[int, list[dict]] = {}
    for card in state.utterances():
        if card.get("role") == "user" and card.get("message_id") in message_ids and card.get("part"):
            messages.setdefault(card["message_id"], []).append(card)
    closed = 0
    for cards in messages.values():
        # A final part that came back - restored, delivered, or in a journal -
        # still reaches its agent; a journal's restore leaves its card dropped.
        if any(card.get("final") is True and (card.get("status_code") != "dropped" or card["id"] in waiting)
               for card in cards):
            continue
        last = max(cards, key=lambda card: card["part"])
        state.update_utterance(last["id"], final=True)
        # The lost part's number; one past the last part if that one did arrive.
        lost = last["part"] if last.get("status_code") == "dropped" else last["part"] + 1
        told = any(card["part"] < lost and card.get("status_code") not in ("dropped", "cancelled") for card in cards)
        if not told or now - float(last.get("started_at") or 0) > PENDING_MAX_AGE_SECONDS:
            continue
        recalled = (last.get("recalled_before") or []) if lost == last["part"] else []
        state.add_transcript(message_parts.lost_part_note(lost, True, LOST_IN_RESTART, recalled),
                             addressee=str(last.get("agent") or ""))
        closed += 1
    return closed


def after_recall(state: ListenerState, utterance_id: int) -> bool:
    """The user recalled this card's transcript before its agent read it.
    For a long message's part, the agent still learns what it must:

    - the final part, after an earlier part went out (or still waits) with
      "continues": the closing note, or the agent waits forever. Recalling
      a whole stack part by part, first to last, sends nothing: no part of
      it is left to tell.
    - an earlier part, while a later one is still recorded or transcribed:
      that later part says so when it goes out, in place of the recalled
      one. A later part already queued cannot carry it any more.

    Returns whether the agent will hear of the recall."""
    cards = state.utterances()
    card = next((c for c in cards if c["id"] == utterance_id), None)
    if card is None or card.get("dictation") or not card.get("part"):
        return False
    same = [c for c in cards if c.get("message_id") == card.get("message_id") and c.get("part")]
    if card.get("final") is False:
        later = [c for c in same if c["part"] > card["part"] and c.get("status_code") in ("recording", "transcribing")]
        if not later:
            return False
        carrier = min(later, key=lambda c: c["part"])
        recalled = sorted({*(carrier.get("recalled_before") or []), *(card.get("recalled_before") or []), card["part"]})
        state.update_utterance(carrier["id"], recalled_before=recalled)
        return True
    if card.get("final") is not True or card["part"] < 2:
        return False
    told = any(c["part"] < card["part"] and c.get("status_code") != "cancelled" for c in same)
    if told:
        state.add_transcript(message_parts.lost_part_note(card["part"], True, RECALLED, card.get("recalled_before") or []),
                             addressee=str(card.get("agent") or ""))
    return told
