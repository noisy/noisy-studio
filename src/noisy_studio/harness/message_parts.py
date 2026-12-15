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


def recall_note(parts: list[int]) -> str:
    """The line a part carries for earlier parts the user recalled before
    they reached the agent, or "" when there were none."""
    if not parts:
        return ""
    numbers = [str(part) for part in sorted(parts)]
    named = f"part {numbers[0]}" if len(numbers) == 1 else f"parts {', '.join(numbers[:-1])} and {numbers[-1]}"
    return f"[Noisy Studio: the user recalled {named}.]"


def _opening(part: int, final: bool, recalled: list[int]) -> str:
    # The marker always leads: whether the agent waits is read from it.
    return " ".join(filter(None, [marker(part, final), recall_note(recalled)]))


def delivered_text(text: str, card: dict | None) -> str:
    """The queued text for a transcript of this user card."""
    part = int((card or {}).get("part") or 0)
    if not part:
        return text
    # A card whose part never learned it was not the last one ends the message.
    return f"{_opening(part, card.get('final') is not False, card.get('recalled_before') or [])} {text}"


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


def lost_part_note(part: int, final: bool, why: str, recalled: list[int] = ()) -> str:
    """What the agent gets in place of a part that brought no words: after
    a lost last part it never waits for a final part that will not come,
    and a lost earlier part does not vanish without a word. `recalled`: the
    earlier parts this part was to say the user recalled."""
    if final:
        return f"{_opening(part, True, list(recalled))} [Noisy Studio: {why}. The message ends with the parts before it.]"
    return f"{_opening(part, False, list(recalled))} [Noisy Studio: {why}. The rest of the message follows.]"
