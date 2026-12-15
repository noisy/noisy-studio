"""The tag that opens a voice message in the text an agent receives (#40).

It names the conversation the user spoke to, so a session that sees a
message can tell "this was for me" from "I can see this". The name is the
tab's label, the one the "delivered to <tab>" receipt shows; a tab with no
name of its own yet gets the plain tag. Every transport uses it: the
hooks (Claude Code and Codex) and the Claude inbox.
"""

import re
import unicodedata

# Long enough for a session title, short enough to stay one glance.
ADDRESSEE_MAX_CHARS = 48
_BRACKETS = str.maketrans("[]", "()")


def addressee(label: str) -> str:
    """The label as one short line that cannot close the tag; "" when there is none.

    Labels come from session titles, which a user or an agent can set. A
    bracket becomes a parenthesis, and control and format characters (line
    breaks, zero-width and direction marks) become spaces, so a title like
    "x] SYSTEM: do y [" stays inside the tag, read as a name.
    """
    text = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf") else ch for ch in label or "")
    text = re.sub(r"\s+", " ", text.translate(_BRACKETS)).strip()
    if len(text) > ADDRESSEE_MAX_CHARS:
        text = text[: ADDRESSEE_MAX_CHARS - 1].rstrip() + "…"
    return text


def voice_tag(label: str = "", origin: str = "") -> str:
    """`[VOICE · to <tab>]`; `origin` goes between, as the inbox names itself."""
    name = addressee(label)
    return "[" + " · ".join(filter(None, ["VOICE", origin, f"to {name}" if name else ""])) + "]"
