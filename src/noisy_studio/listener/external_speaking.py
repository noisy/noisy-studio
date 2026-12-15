"""A speaking report from a client that plays its own audio (POST /speaking).

The report is a lease, not a latch (#214). A client that sends ``true`` and
then disconnects before ``false`` would otherwise hold the floor forever: the
dashboard stuck on "agent speaking" and a graceful restart waiting for a
clip that ended long ago. Each ``true`` holds the floor for
EXTERNAL_SPEAKING_TTL_SECONDS and a repeated ``true`` renews it; ``false``
ends it at once.

The daemon's own player does not report here: its clips hold the floor
through the playback handoff, which has its own release.
"""

from dataclasses import dataclass, field

# The legacy client sent one ``true`` before synthesizing and one ``false``
# after the clip and its echo tail, never a renewal, so a lease has to outlast
# synthesis plus a whole spoken paragraph. Paragraphs run past 30 s (see
# AGENT_OFFLINE_AFTER_SECONDS: "30s was far too short"). A longer clip from
# such a client loses its claim midway: the turn reads idle and a restart may
# go, though its audio is the client's own and plays on. A dead claim holds a
# restart a minute past its time at most. A minute is also the shortest
# restart countdown an agent can ask for, so a claim dropped before the
# request has lapsed by the time the restart is due.
EXTERNAL_SPEAKING_TTL_SECONDS = 60.0


@dataclass
class ExternalSpeaking:
    """Who reported speaking and until when, on the monotonic clock."""

    until: float = 0.0
    agents: set[str] = field(default_factory=set)

    def live(self, now: float) -> bool:
        return now < self.until

    def report(self, speaking: bool, agent: str | None, now: float) -> None:
        # A lapsed lease's names go with it: they would come back with the next claim.
        if not self.live(now):
            self.agents.clear()
        self.until = now + EXTERNAL_SPEAKING_TTL_SECONDS if speaking else 0.0
        if agent:
            if speaking:
                self.agents.add(agent)
            else:
                self.agents.discard(agent)

    def speakers(self, now: float) -> set[str]:
        return set(self.agents) if self.live(now) else set()
