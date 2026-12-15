"""How a long voice message handed out in parts reads to the agent (#38).

The segmenter commits a long message part by part, and each part is
delivered as soon as it is transcribed. The text an agent receives opens
with the part's marker, so on any transport - hooks, the Claude inbox, a
journal replay - the agent knows to wait for the final part before acting.
A message in one part carries no marker: it reads exactly as before.
"""

import re

_CONTINUES = re.compile(r"\(part \d+ of a longer message, continues\)")


def marker(part: int, final: bool) -> str:
    if final:
        return f"(part {part}, final)"
    return f"(part {part} of a longer message, continues)"


def delivered_text(text: str, card: dict | None) -> str:
    """The queued text for a transcript of this user card."""
    part = int((card or {}).get("part") or 0)
    if not part:
        return text
    # A card whose part never learned it was not the last one ends the message.
    return f"{marker(part, card.get('final') is not False)} {text}"


def continues(text: str) -> bool:
    """Does this delivered text promise more of the same message?"""
    return bool(_CONTINUES.match(text))


def closing_note(part: int, why: str) -> str:
    """What the agent gets when a message's last part brought no words, so
    it never waits for a final part that will not come."""
    return f"{marker(part, True)} [Noisy Studio: {why}. The message ends with the parts before it.]"
