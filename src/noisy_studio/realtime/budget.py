"""The real-time model's context budget, in one place: the window it has, the
brief size that needs a deliberate "large", and the share of the window past
which any brief does. The daemon enforces these (listener/live_sessions.py),
the brief_realtime tool describes them (server.py), and the dashboard shows
the window the daemon reports - so the numbers never drift apart."""

from noisy_studio.realtime.grok import CAPABILITIES
from noisy_studio.realtime.session import CHARS_PER_TOKEN

# The default provider's window (today Grok's). The daemon reports the open
# session's own provider; this is what the tool can say before one is open.
CONTEXT_LIMIT_TOKENS = CAPABILITIES.context_limit_tokens
# Briefing is a budget decision, not a paste (Krzysztof, 2026-12-10).
LARGE_BRIEF_TOKENS = 20_000
BRIEF_CONFIRM_SHARE = 0.5


def thousands(tokens: float) -> str:
    return f"{round(tokens / 1000)}k"


LARGE_BRIEF_CHARS = int(LARGE_BRIEF_TOKENS * CHARS_PER_TOKEN)
