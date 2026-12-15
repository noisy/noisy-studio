"""How a long voice message handed out in parts reads to the agent (#38).

The segmenter commits a long message part by part, and each part is
delivered as soon as it is transcribed. The text an agent receives opens
with the part's marker, so on any transport - hooks, the Claude inbox, a
journal replay - the agent knows to wait for the final part before acting.
A message in one part carries no marker: it reads exactly as before.
"""

import re

# For a transport that renders its own wording (the Claude inbox); the hooks
# phrase it per moment in hook_common.
HOLD_INSTRUCTION = (
    "This is only part of a longer message the user is still speaking: do not "
    "act on it or answer it yet. Wait for the final part, then answer the whole message."
)

_CONTINUES = re.compile(r"\(part \d+ of a longer message, continues\)")
_MARKED = re.compile(r"\(part \d+(?: of a longer message, continues|, final)\)")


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


def awaits_final(texts: list[str]) -> bool:
    """Does this batch leave a long message unfinished? The last text that
    is a part decides: a daemon note queued between two parts ([PERSONA],
    a summary request) carries no marker and changes nothing."""
    for text in reversed(texts):
        if _MARKED.match(text.strip()):
            return continues(text.strip())
    return False


def lost_part_note(part: int, final: bool, why: str) -> str:
    """What the agent gets in place of a part that brought no words: after
    a lost last part it never waits for a final part that will not come,
    and a lost earlier part does not vanish without a word."""
    if final:
        return f"{marker(part, True)} [Noisy Studio: {why}. The message ends with the parts before it.]"
    return f"{marker(part, False)} [Noisy Studio: {why}. The rest of the message follows.]"
