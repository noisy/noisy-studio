"""Conversation-local retention; callers hold ListenerState's lock."""

from collections import deque

CONVERSATION_HISTORY_SIZE = 200
SYSTEM_HISTORY_SIZE = 100


class ConversationHistory:
    def __init__(self) -> None:
        self._rows: dict[int, dict] = {}
        self._conversations: dict[str, deque[int]] = {}
        self._system: deque[int] = deque()
        self.trimmed: dict[str, int] = {}
        self._stream_rows: list[dict] | None = None
        self._stream_labels: dict[str, str] = {}
        self._waiting: dict[str, int] | None = None
        self._playing_id = 0

    def _invalidate(self) -> None:
        self._stream_rows = None
        self._waiting = None

    def __iter__(self):
        return iter(self._rows.values())

    def __reversed__(self):
        return reversed(self._rows.values())

    def append(self, row: dict) -> None:
        if row['id'] in self._rows:
            return
        self._invalidate()
        system = row.get('role') == 'system'
        agent = str(row.get('agent') or '')
        bucket = self._system if system else self._conversations.setdefault(agent, deque())
        limit = SYSTEM_HISTORY_SIZE if system else CONVERSATION_HISTORY_SIZE
        self._rows[row['id']] = row
        bucket.append(row['id'])
        if len(bucket) > limit:
            del self._rows[bucket.popleft()]
            if not system:
                self.trimmed[agent] = self.trimmed.get(agent, 0) + 1

    def edit(self, row_id: int) -> dict | None:
        """All in-place changes go through here. Iteration is for reads only."""
        row = self._rows.get(row_id)
        if row is not None:
            self._invalidate()
        return row

    def queued_by_agent(self, playing_id: int) -> dict[str, int]:
        if self._waiting is None or playing_id != self._playing_id:
            counts: dict[str, int] = {}
            for utterance in self:
                if utterance.get("role") not in ("claude", "daemon"):
                    continue
                if utterance["id"] == playing_id:
                    continue
                if utterance.get("status_code") in ("queued", "holding", "ready", "synthesizing", "unheard"):
                    key = str(utterance.get("agent") or "")
                    counts[key] = counts.get(key, 0) + 1
            self._waiting = counts
            self._playing_id = playing_id
        return self._waiting.copy()

    def display_rows(self, labels: dict[str, str], agent: str | None = None) -> list[dict]:
        rows = [dict(row) for row in self if agent is None or row.get("agent") == agent]
        for row in rows:
            if label := labels.get(row.get("agent")):
                row["agent_label"] = label
        return rows

    def stream_rows(self, labels: dict[str, str]) -> list[dict]:
        """Read-only snapshots. Never modify a previous diff baseline in place."""
        if self._stream_rows is None or labels != self._stream_labels:
            self._stream_rows = self.display_rows(labels)
            self._stream_labels = labels.copy()
        return self._stream_rows

    def snapshot(self, sequence: int) -> dict:
        return {
            'version': 2,
            'sequence': sequence,
            'conversations': {
                agent: [dict(self._rows[row_id]) for row_id in rows]
                for agent, rows in self._conversations.items()
            },
            'system': [dict(self._rows[row_id]) for row_id in self._system],
            'trimmed': dict(self.trimmed),
        }
