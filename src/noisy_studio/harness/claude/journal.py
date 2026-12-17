"""Durable attempt history: commit before I/O, never replay an ambiguous write."""
from contextlib import contextmanager
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time

from noisy_studio.harness import delivery_log
from noisy_studio.harness.provider import HOOK_PICKUP, Receipt, Registration, Speech


class Journal:
    def __init__(self, path: Path | None = None):
        self._path = path
        self._connection = None
        self._lock = threading.RLock()

    def _db(self):
        if self._connection is None:
            if self._path:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.touch(mode=0o600, exist_ok=True)
            self._connection = sqlite3.connect(str(self._path) if self._path else ':memory:', check_same_thread=False)
            self._connection.execute('PRAGMA synchronous=FULL')
            self._connection.execute('CREATE TABLE IF NOT EXISTS deliveries (id TEXT PRIMARY KEY, speech TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL)')
            self._connection.execute('CREATE TABLE IF NOT EXISTS wake_requests (prompt TEXT PRIMARY KEY, conversation TEXT NOT NULL, state TEXT NOT NULL)')
            self._connection.execute('CREATE TABLE IF NOT EXISTS registrations (conversation TEXT PRIMARY KEY, registration TEXT NOT NULL)')
            columns = {row[1] for row in self._connection.execute('PRAGMA table_info(deliveries)')}
            if 'written_at' not in columns:
                self._connection.execute('ALTER TABLE deliveries ADD COLUMN written_at REAL')
            self._connection.commit()
        return self._connection

    @contextmanager
    def _write(self):
        """One write, all or nothing. A failed commit is rolled back here:
        left open, the next write's commit would save it half-done - a claim
        marked 'uncertain' that no drain ever hands out."""
        with self._lock:
            db = self._db()
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def save_registration(self, registration: Registration) -> None:
        with self._write() as db:
            db.execute('INSERT OR REPLACE INTO registrations VALUES (?, ?)',
                       (registration.conversation, json.dumps(asdict(registration))))

    def forget_registration(self, conversation: str) -> None:
        with self._write() as db:
            db.execute('DELETE FROM registrations WHERE conversation=?', (conversation,))

    def registrations(self) -> list[Registration]:
        with self._lock:
            rows = self._db().execute('SELECT conversation, registration FROM registrations').fetchall()
        registrations = []
        for conversation, raw in rows:
            try:
                registration = Registration(**json.loads(raw))
                if (registration.conversation != conversation or registration.participant
                        or not isinstance(registration.native_session_id, str)):
                    continue
                registrations.append(registration)
            except (TypeError, ValueError):
                continue
        return registrations

    @staticmethod
    def key(speech: Speech) -> str:
        identity = [speech.conversation, speech.utterance_id, float(speech.created_at)]
        return hashlib.sha256(json.dumps(identity).encode()).hexdigest()

    def claim_wake(self, conversation: str, prompt: str) -> bool:
        with self._write() as db:
            if db.execute("SELECT 1 FROM wake_requests WHERE conversation=? AND state IN ('uncertain','requested')", (conversation,)).fetchone():
                return False
            db.execute("INSERT INTO wake_requests VALUES (?, ?, 'uncertain')", (prompt, conversation))
            return True

    def finish_wake(self, prompt: str, state: str) -> None:
        with self._write() as db:
            db.execute("UPDATE wake_requests SET state=? WHERE prompt=? AND state!='handled'", (state, prompt))

    def accept_wake(self, conversation: str, prompt: str) -> bool:
        with self._write() as db:
            row = db.execute('SELECT 1 FROM wake_requests WHERE conversation=? AND prompt=?', (conversation, prompt)).fetchone()
            if row is None:
                return False
            db.execute("UPDATE wake_requests SET state='handled' WHERE prompt=?", (prompt,))
            return True

    def retire_wakes(self, conversation: str) -> None:
        with self._write() as db:
            db.execute("UPDATE wake_requests SET state='retired' WHERE conversation=? AND state IN ('requested','uncertain')", (conversation,))

    def add(self, speech: Speech) -> Receipt:
        with self._write() as db:
            db.execute('INSERT OR IGNORE INTO deliveries (id, speech, state, detail) VALUES (?, ?, ?, ?)',
                       (self.key(speech), json.dumps(asdict(speech)), 'queued', ''))
            state, detail = db.execute('SELECT state, detail FROM deliveries WHERE id=?', (self.key(speech),)).fetchone()
            return Receipt(speech.utterance_id, speech.conversation, state, detail)

    def record(self, speeches: list[Speech], state: str, detail: str, *, written_at: float | None = None) -> None:
        with self._write() as db:
            timestamp = (time.time() if written_at is None else written_at) if state == 'sent' else None
            db.executemany("UPDATE deliveries SET state=?, detail=?, written_at=COALESCE(?, written_at) WHERE id=? AND state!='confirmed'",
                           [(state, detail, timestamp, self.key(s)) for s in speeches])

    def acknowledge(self, conversation: str, message_ids: list[str]) -> list[tuple[Speech, Receipt]]:
        with self._write() as db:
            confirmed = []
            for message_id in dict.fromkeys(message_ids):
                row = db.execute('SELECT speech, state FROM deliveries WHERE id=?', (message_id,)).fetchone()
                if row is None:
                    continue
                speech = Speech(**json.loads(row[0]))
                if speech.conversation != conversation or row[1] not in ('sent', 'unknown', 'uncertain', 'confirmed'):
                    continue
                detail = 'Receiving agent acknowledged this message; task completion is separate.'
                db.execute("UPDATE deliveries SET state='confirmed', detail=? WHERE id=?", (detail, message_id))
                confirmed.append((speech, Receipt(speech.utterance_id, conversation, 'confirmed', detail, message_id=message_id)))
            return confirmed

    def expire_sent(self, cutoff: float, detail: str) -> list[tuple[Speech, Receipt]]:
        """Bound unconfirmed status without turning missing evidence into failure."""
        with self._write() as db:
            rows = db.execute("UPDATE deliveries SET state='unknown', detail=? WHERE state='sent' AND (written_at IS NULL OR written_at<=?) RETURNING speech", (detail, cutoff)).fetchall()
            speeches = [Speech(**json.loads(row[0])) for row in rows]
            return [(speech, Receipt(speech.utterance_id, speech.conversation, 'unknown', detail)) for speech in speeches]

    def entries(self, state: str | None = None) -> list[tuple[Speech, Receipt]]:
        with self._lock:
            query = 'SELECT speech, state, detail FROM deliveries'
            if state is not None:
                query += ' WHERE state=?'
            rows = self._db().execute(query + ' ORDER BY rowid', (state,) if state is not None else ()).fetchall()
            result = []
            for raw, state, detail in rows:
                speech = Speech(**json.loads(raw))
                result.append((speech, Receipt(speech.utterance_id, speech.conversation, state, detail)))
            return result

    def replay(self, entries, record_receipt, restore=None) -> None:
        """At boot, tell the listener what became of earlier speech. What it
        no longer takes back is closed here too, or it would wait forever."""
        for speech, receipt in entries:
            if receipt.state == 'expired':
                continue
            if receipt.state in ('cancelled', 'confirmed'):
                with delivery_log.retold():
                    record_receipt(speech, receipt)
            elif restore is None:
                record_receipt(speech, receipt)
            elif restore(speech, receipt) is False:
                self.expire(speech)

    def expire(self, speech: Speech) -> None:
        """Only speech that was never handed out; an unclear send stays unclear."""
        placeholders = ",".join("?" for _ in HOOK_PICKUP)
        with self._write() as db:
            db.execute(f"UPDATE deliveries SET state='expired', detail='waited too long' WHERE id=? AND state IN ({placeholders})",
                       (self.key(speech), *HOOK_PICKUP))

    def claim(self, speeches: list[Speech], *, hook_pickup: bool = False) -> list[Speech]:
        # A hook can collect known pre-write failures after socket rollback.
        # Socket retries still require explicit re-registration.
        eligible = HOOK_PICKUP if hook_pickup else ("queued",)
        placeholders = ",".join("?" for _ in eligible)
        with self._write() as db:
            claimed = []
            for speech in speeches:
                result = db.execute(
                    "UPDATE deliveries SET state='uncertain', detail='send attempt started; outcome unknown' "
                    f"WHERE id=? AND state IN ({placeholders})", (self.key(speech), *eligible),
                )
                if result.rowcount:
                    claimed.append(speech)
            return claimed

    def cancel(self, speech: Speech) -> bool:
        with self._write() as db:
            inserted = db.execute('INSERT OR IGNORE INTO deliveries (id, speech, state, detail) VALUES (?, ?, ?, ?)',
                                  (self.key(speech), json.dumps(asdict(speech)), 'cancelled', 'cancelled by user'))
            eligible = (*HOOK_PICKUP, "cancelled")
            placeholders = ",".join("?" for _ in eligible)
            result = db.execute(
                "UPDATE deliveries SET state='cancelled', detail='cancelled by user' "
                f"WHERE id=? AND state IN ({placeholders})", (self.key(speech), *eligible),
            )
            return bool(inserted.rowcount or result.rowcount)
