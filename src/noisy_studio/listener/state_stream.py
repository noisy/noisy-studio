"""Live dashboard state over WebSocket (#73); this socket never carries audio.

One broadcaster per daemon builds the state at most every
STATE_PUSH_INTERVAL_SECONDS while a dashboard is connected, compares it with
what it sent last, and pushes only what changed to every client.

Protocol v2 (requested with ``/state?v=2``):

- on connect: ``{"type": "snapshot", "v": 2, "seq": n, "status": {...},
  "utterances": [...], "events": [...]}`` - everything, once;
- afterwards: ``{"type": "patch", "v": 2, "seq": n + 1, ...}`` with any of
  ``status`` (ops: ``[path, value]`` sets, ``[path]`` deletes; dicts are
  diffed key by key, anything else is replaced whole), ``utterances``
  (``{"remove": [ids], "upsert": [items]}`` or ``{"replace": [...]}``) and
  ``events`` (new log entries). A client that sees a seq gap reconnects.
  A lagging client can also receive a new snapshot to reset its baseline.
  As on reconnect, this includes only events still in the daemon's log.

Protocol v1 (no ``v``): a full snapshot on every change, as before, so a
dashboard bundle older than the daemon keeps working.

The status is whatever GET /status returns - the stream never names a field,
so new /status fields reach the dashboard with no change here.
"""
from __future__ import annotations

import json
import os
import socket
import threading
import time
from collections import deque
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from urllib.parse import parse_qs, urlparse

from noisy_studio.listener import web_guard
from noisy_studio.listener.log import log

STATE_PORT_OFFSET = 1  # WS lives one port above the HTTP API
STATE_PATH = "/state"   # same port, this path: the pushed state stream (#73)
STATE_PROTOCOL_VERSION = 2
LEGACY_PROTOCOL_VERSION = 1
STATE_PUSH_INTERVAL_SECONDS = 0.1
MAX_PENDING_UPDATES = 8
# A dashboard that stops reading fills the socket buffers and one send blocks
# in sendall. websockets 16 holds the connection's protocol lock across that
# sendall, and its keepalive ping, pong and close need the same lock, so the
# library never notices. A send still unfinished after this long cuts the
# socket; the dashboard reconnects into a fresh snapshot. Loopback delivers a
# whole patch in milliseconds, and the handler checks at the slower cadence,
# so a cut lands between the deadline and the deadline plus one check.
STATE_SEND_DEADLINE_SECONDS = 10.0
STATE_SEND_CHECK_SECONDS = 1.0
# Fields that change on every tick by nature (clocks, meter levels). A change
# in ONLY these is not "something happened"; they ride along with real
# changes and otherwise refresh at this relaxed cadence.
STATE_VOLATILE_KEYS = frozenset({"nudge_clocks", "mic_level"})
STATE_VOLATILE_INTERVAL_SECONDS = 1.0

StatusOp = list  # [path, value] sets, [path] deletes
Snapshot = Callable[[], dict]
EventsSince = Callable[[int], list[dict]]


def _log(message: str) -> None:
    try:
        log(message)
    except (OSError, ValueError):  # a broken stdout must not stop the stream
        pass


def _origin(exc: BaseException) -> str:
    """Where an exception was raised: code, never the data it was handling."""
    frame = exc.__traceback__
    while frame is not None and frame.tb_next is not None:
        frame = frame.tb_next
    if frame is None:
        return "an unknown place"
    return f"{os.path.basename(frame.tb_frame.f_code.co_filename)}:{frame.tb_lineno}"


def diff_status(old: Any, new: Any, path: tuple = ()) -> list[StatusOp]:
    """The ops that turn ``old`` into ``new``. Dicts recurse so a change deep
    in ``conversations`` costs one entry, not the whole registry; lists and
    scalars are replaced whole."""
    if isinstance(old, dict) and isinstance(new, dict):
        ops: list[StatusOp] = []
        for key, value in new.items():
            if key not in old:
                ops.append([[*path, key], value])
            elif old[key] != value:
                ops.extend(diff_status(old[key], value, (*path, key)))
        ops.extend([[*path, key]] for key in old if key not in new)
        return ops
    return [] if old == new else [[list(path), new]]


def diff_utterances(old: list[dict], new: list[dict]) -> dict | None:
    """None when nothing changed. Otherwise removals and upserts by id, as
    long as the list only lost items and grew at the end; any other reshape
    (or duplicate ids) is sent whole, so the client can never reorder wrong."""
    if old is new or old == new:
        return None
    old_ids = [u.get("id") for u in old]
    new_ids = [u.get("id") for u in new]
    if len(set(old_ids)) != len(old_ids) or len(set(new_ids)) != len(new_ids):
        return {"replace": new}
    new_set = set(new_ids)
    removed = [i for i in old_ids if i not in new_set]
    kept = [i for i in old_ids if i in new_set]
    if new_ids[: len(kept)] != kept:
        return {"replace": new}
    previous = {u.get("id"): u for u in old}
    upsert = [u for u in new if previous.get(u.get("id")) != u]
    return {"remove": removed, "upsert": upsert}


def requested_version(request_path: str) -> int | None:
    """The protocol a client asked for: None for a path this socket does not
    serve, v1 when it named none, never more than this daemon speaks."""
    url = urlparse(request_path or "")
    if url.path != STATE_PATH:
        return None
    try:
        asked = int(parse_qs(url.query).get("v", [LEGACY_PROTOCOL_VERSION])[0])
    except ValueError:
        asked = LEGACY_PROTOCOL_VERSION
    return max(LEGACY_PROTOCOL_VERSION, min(asked, STATE_PROTOCOL_VERSION))


class StateBroadcaster:
    """Builds the state once per tick for all clients and sends each one the
    change since the last message it got. Thread-safe: connection handlers
    attach/detach, one ticker thread calls ``tick``."""

    def __init__(self, snapshot: Snapshot, events_since: EventsSince = lambda _seq: [],
                 clock: Callable[[], float] = time.monotonic):
        self._snapshot = snapshot
        self._events_since = events_since
        self._clock = clock
        self._lock = threading.Lock()
        self._clients: dict[Any, int] = {}
        self._status: dict | None = None
        self._utterances: list[dict] = []
        self._event_seq = 0
        self._seq = 0
        self._volatile_sent_at = 0.0
        self._refresh_errors = 0
        self._failing = 0  # failed attempts since the last success
        self._notices: list[str] = []  # log lines, printed once the lock is free
        self._last_success_at: float | None = None

    def health(self) -> dict:
        """Reader diagnostics stay out of /status to avoid triggering their own patches."""
        with self._lock:
            return {"clients": len(self._clients), "refresh_errors": self._refresh_errors,
                    "last_success_at": self._last_success_at}

    def attach(self, client, version: int) -> bool:
        """Bring the shared state up to date, then hand the newcomer all of
        it. Clients must accept messages without waiting for network I/O."""
        with self._reporting():
            try:
                self._refresh()
                initial = json.dumps(self._full_message(version, with_events=True))
            except Exception as exc:
                self._failed("refresh", exc)
                return False
            self._succeeded()
            try:
                client.offer(initial)
            except Exception:
                return False
            self._clients[client] = version
            return True

    def detach(self, client) -> None:
        with self._lock:
            self._clients.pop(client, None)

    def resync(self, client: _Outbox) -> bool:
        # The snapshot and the next patch must agree on their sequence.
        # Only build this once the stalled writer is ready to send again.
        with self._reporting():
            version = self._clients.get(client)
            if version is None:
                return False
            try:
                snapshot = json.dumps(self._full_message(version, with_events=True))
            except Exception as exc:
                self._failed("resync", exc)
                return False
            client.replace(snapshot)
            return True

    def tick(self) -> None:
        with self._reporting():
            if not self._clients:
                return
            try:
                self._refresh()
            except Exception as exc:  # retry on the next tick without advancing the baseline
                self._failed("refresh", exc)
            else:
                self._succeeded()

    @property
    def client_count(self) -> int:
        with self._lock:
            return len(self._clients)

    @contextmanager
    def _reporting(self) -> Iterator[None]:
        """The broadcaster lock. Lines logged under it print after release,
        so a slow stdout never holds up a tick or health()."""
        try:
            with self._lock:
                yield
        finally:
            if self._notices:
                with self._lock:
                    notices, self._notices = self._notices, []
                for notice in notices:
                    _log(notice)

    def _failed(self, step: str, exc: Exception) -> None:
        self._refresh_errors += 1
        self._failing += 1
        if self._failing == 1:  # health counts the rest of the run
            # The type and the raising line only: an exception's text can
            # quote the state it was handling.
            self._notices.append(
                f"noisy-studio-listener: state stream {step} failed with {type(exc).__name__}"
                f" at {_origin(exc)}; repeats are counted in /state-stream/health until it recovers")

    def _succeeded(self) -> None:
        self._last_success_at = time.time()
        if self._failing:
            self._notices.append(
                f"noisy-studio-listener: state stream recovered after {self._failing} failed attempts")
            self._failing = 0

    def _refresh(self) -> None:
        built = self._snapshot()
        status, utterances = built.get("status") or {}, built.get("utterances") or []
        events = self._events_since(self._event_seq)
        if self._status is None:  # first build: nothing to diff against yet
            self._adopt(status, utterances, events)
            return
        ops = diff_status(self._status, status)
        meaningful = [op for op in ops if not op[0] or op[0][0] not in STATE_VOLATILE_KEYS]
        utterance_patch = diff_utterances(self._utterances, utterances)
        now = self._clock()
        volatile_due = now - self._volatile_sent_at >= STATE_VOLATILE_INTERVAL_SECONDS
        if not (meaningful or utterance_patch or events or (ops and volatile_due)):
            return  # nothing worth a message; the base keeps the old clocks
        patch: dict[str, Any] = {"type": "patch", "v": STATE_PROTOCOL_VERSION, "seq": self._seq + 1}
        if ops:
            patch["status"] = ops
        if utterance_patch:
            patch["utterances"] = utterance_patch
        if events:
            patch["events"] = events
        # Encode every required version before committing. A serialization
        # failure must not consume events, advance seq or update half the clients.
        encoded = {
            version: json.dumps(patch if version >= STATE_PROTOCOL_VERSION else
                                {"type": "snapshot", "status": status, "utterances": utterances})
            for version in set(self._clients.values())
        }
        self._adopt(status, utterances, events)
        self._volatile_sent_at = now
        self._seq += 1
        self._broadcast(encoded)

    def _adopt(self, status: dict, utterances: list[dict], events: list[dict]) -> None:
        self._status, self._utterances = status, utterances
        if events:
            self._event_seq = events[-1].get("seq", self._event_seq)

    def _full_message(self, version: int, with_events: bool = False) -> dict:
        message = {"type": "snapshot", "status": self._status, "utterances": self._utterances}
        if version >= STATE_PROTOCOL_VERSION:
            message["v"] = STATE_PROTOCOL_VERSION
            message["seq"] = self._seq
            if with_events:
                # Only what the patches have not covered yet would be a
                # duplicate later, so cut at what the broadcaster has seen.
                message["events"] = [e for e in self._events_since(0)
                                     if e.get("seq", 0) <= self._event_seq]
        return message

    def _broadcast(self, encoded: dict[int, str]) -> None:
        for client, version in list(self._clients.items()):
            try:
                client.offer(encoded[version])
            except Exception:  # the dashboard went away mid-send
                self._clients.pop(client, None)


class _Outbox:
    """One bounded queue per connection. Only its writer calls socket.send."""

    def __init__(self, version: int):
        self._legacy = version == LEGACY_PROTOCOL_VERSION
        self._ready = threading.Condition()
        self._pending: deque[str] = deque()
        self._resync = False
        self._closed = False
        self._sending_since: float | None = None  # monotonic, only during a socket write

    def offer(self, payload: str) -> None:
        with self._ready:
            if self._closed or self._resync:
                return
            if self._legacy:
                self._pending.clear()  # every v1 message is already a snapshot
            if len(self._pending) >= MAX_PENDING_UPDATES:
                self._pending.clear()
                self._resync = True
            else:
                self._pending.append(payload)
            self._ready.notify()

    def replace(self, snapshot: str) -> None:
        with self._ready:
            self._resync = False
            self._pending.append(snapshot)

    def close(self) -> None:
        with self._ready:
            self._closed = True
            self._pending.clear()
            self._ready.notify()

    def send_overdue(self) -> bool:
        """True while one socket write has run past the deadline. Waiting for
        work or rebuilding a snapshot never counts, so an idle reader stays."""
        started = self._sending_since
        return started is not None and time.monotonic() - started > STATE_SEND_DEADLINE_SECONDS

    def write(self, ws, broadcaster: StateBroadcaster) -> None:
        try:
            while True:
                with self._ready:
                    self._ready.wait_for(lambda: self._pending or self._resync or self._closed)
                    if self._closed:
                        return
                    payload = None if self._resync else self._pending.popleft()
                # Never take the broadcaster lock or do I/O under the queue lock.
                if payload is None:
                    if not broadcaster.resync(self):
                        break
                else:
                    self._timed(ws.send, payload)
        except Exception:  # peer disconnected during a send
            pass
        broadcaster.detach(self)
        self._timed(ws.close)  # its close frame can stall like any other send

    def _timed(self, write: Callable[..., Any], *args: Any) -> None:
        self._sending_since = time.monotonic()
        try:
            write(*args)
        finally:
            self._sending_since = None


def _cut(ws) -> None:
    """End a connection whose send is stuck. ws.close() would wait for the
    lock that the stuck sendall holds; a shutdown fails that sendall at once."""
    try:
        ws.socket.shutdown(socket.SHUT_RDWR)
    except OSError:  # already gone
        pass


def _refuse_foreign_pages(connection, request):
    """Before the handshake: browsers let any page open a WebSocket here."""
    reason = web_guard.refusal(request.headers, "GET", request.path)
    return None if reason is None else connection.respond(403, reason + "\n")


class StateStream:
    def __init__(self, snapshot: Snapshot, events_since: EventsSince = lambda _seq: []):
        self.broadcaster = StateBroadcaster(snapshot, events_since)

    def _handle(self, ws):
        version = requested_version(getattr(getattr(ws, 'request', None), 'path', ''))
        if version is None:
            ws.close(code=1008, reason='Only dashboard state updates are supported')
            return
        client = _Outbox(version)
        if not self.broadcaster.attach(client, version):
            return
        writer = threading.Thread(target=client.write, args=(ws, self.broadcaster), daemon=True, name="state-writer")
        try:
            writer.start()
            while True:
                # Client messages are heartbeats or nothing; a closed socket
                # raises here and ends the connection. Raw bytes: decoding
                # text could need the lock a stuck send holds.
                try:
                    ws.recv(timeout=STATE_SEND_CHECK_SECONDS, decode=False)
                except TimeoutError:
                    if client.send_overdue():
                        _cut(ws)  # before returning: the server's own close needs the lock too
                        _log("noisy-studio-listener: state stream cut a dashboard that stopped reading;"
                             " it resyncs when it reconnects")
                        break
        except Exception:
            pass
        finally:
            client.close()
            self.broadcaster.detach(client)

    def run_ticker(self) -> None:  # pragma: no cover — thread shell
        while True:
            time.sleep(STATE_PUSH_INTERVAL_SECONDS)
            self.broadcaster.tick()

    def serve_forever(self, port: int) -> None:  # pragma: no cover — thread shell
        from websockets.sync.server import serve

        # Same bind rule as the HTTP API: loopback by default, explicitly overridable.
        host = os.environ.get("NOISY_STUDIO_BIND", "127.0.0.1")
        with serve(self._handle, host, port, process_request=_refuse_foreign_pages) as server:
            server.serve_forever()


def start_state_stream(http_port: int, snapshot: Snapshot,
                       events_since: EventsSince = lambda _seq: []) -> StateStream:
    stream = StateStream(snapshot, events_since)
    threading.Thread(target=stream.serve_forever, args=(http_port + STATE_PORT_OFFSET,), daemon=True).start()
    threading.Thread(target=stream.run_ticker, daemon=True).start()
    return stream
