"""Drive the socket handlers with deterministic backpressure."""

import base64
import json
import os
import queue
import socket
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from websockets.sync.client import connect
from websockets.sync.server import serve

from noisy_studio.listener import state_stream
from noisy_studio.listener.state_stream import StateStream


class Socket:
    def __init__(self, version, block_at):
        self.request = SimpleNamespace(path=f"/state?v={version}")
        self.block_at = block_at
        self.blocked = threading.Event()
        self.release = threading.Event()
        self.closed = threading.Event()
        self.messages = queue.Queue()
        self.sends = 0

    def send(self, payload):
        self.sends += 1
        if self.sends == self.block_at:
            self.blocked.set()
            if not self.release.wait(5):
                raise TimeoutError("test did not release stalled client")
        self.messages.put(json.loads(payload))

    def recv(self, timeout=None, decode=None):
        if self.closed.wait(10 if timeout is None else timeout):
            raise ConnectionError("closed")
        raise TimeoutError

    def close(self):
        self.closed.set()

    def next(self):
        return self.messages.get(timeout=1)


@contextmanager
def connected(stream, version=2, block_at=None):
    socket = Socket(version, block_at)
    handler = threading.Thread(target=stream._handle, args=(socket,), daemon=True)
    handler.start()
    try:
        yield socket
    finally:
        socket.release.set()
        socket.close()
        handler.join(2)
        assert not handler.is_alive()


@pytest.mark.parametrize("version", [1, 2])
def test_stalled_snapshot_does_not_block_a_new_client_or_lose_the_next_patch(version):
    updates = []
    stream = StateStream(lambda: {"status": {"n": len(updates)}}, lambda seq: updates[seq:])
    with connected(stream, version, block_at=1) as slow:
        assert slow.blocked.wait(1)
        with connected(stream) as fast:
            assert fast.next()["seq"] == 0
            for seq in range(1, 21):
                updates.append({"seq": seq})
                stream.broadcaster.tick()
                assert fast.next()["seq"] == seq
            slow.release.set()
            assert slow.next()["status"] == {"n": 0}
            latest = slow.next()
            assert latest["type"] == "snapshot"
            assert latest["status"] == {"n": 20}
            if version == 2:
                assert latest["seq"] == 20
                assert latest["events"] == updates
            updates.append({"seq": 21})
            stream.broadcaster.tick()
            last = slow.next()
            if version == 2:
                assert (last["type"], last["seq"], last["events"]) == ("patch", 21, [{"seq": 21}])
            else:
                assert last["status"] == {"n": 21}
    assert stream.broadcaster.client_count == 0


def test_stalled_patch_does_not_block_other_clients_and_a_short_burst_stays_ordered():
    status = {"n": 0}
    stream = StateStream(lambda: {"status": status.copy()})
    with connected(stream, block_at=2) as slow, connected(stream) as fast:
        assert slow.next()["seq"] == fast.next()["seq"] == 0
        status["n"] = 1
        tick = threading.Thread(target=stream.broadcaster.tick, daemon=True)
        tick.start()
        try:
            assert slow.blocked.wait(1)
            tick.join(1)
            assert not tick.is_alive()
            assert fast.next()["seq"] == 1
            status["n"] = 2
            stream.broadcaster.tick()
            assert fast.next()["seq"] == 2
        finally:
            slow.release.set()
        assert [slow.next()["seq"], slow.next()["seq"]] == [1, 2]


def test_writer_ends_when_event_log_cannot_supply_a_recovery_snapshot():
    status = {"n": 0}
    broken = False

    def events_since(seq):
        if broken:
            raise OSError("event log unavailable")
        return []

    stream = StateStream(lambda: {"status": status.copy()}, events_since)
    with connected(stream, block_at=1) as slow:
        assert slow.blocked.wait(1)
        for n in range(1, 21):
            status["n"] = n
            stream.broadcaster.tick()
        broken = True
        slow.release.set()
        assert slow.closed.wait(1)
        assert stream.broadcaster.health()["refresh_errors"] == 1
        assert stream.broadcaster.client_count == 0


def test_a_failed_socket_send_detaches_only_its_writer():
    status = {"n": 0}
    stream = StateStream(lambda: {"status": status.copy()})

    def fail(_payload):
        raise ConnectionError("broken socket")

    with connected(stream) as broken, connected(stream) as healthy:
        assert healthy.next()["seq"] == broken.next()["seq"] == 0
        broken.send = fail
        status["n"] = 1
        stream.broadcaster.tick()
        assert broken.closed.wait(1)
        assert stream.broadcaster.client_count == 1
        assert healthy.next()["seq"] == 1


def test_a_tick_during_resync_waits_so_the_snapshot_and_next_patch_stay_consecutive():
    status = {"n": 0}
    building = threading.Event()
    finish = threading.Event()

    def events_since(seq):
        # Only the recovery snapshot (built on the writer thread) is held.
        if seq == 0 and threading.current_thread().name == "state-writer" and status["n"] > 0:
            building.set()
            if not finish.wait(5):
                raise TimeoutError("test did not finish the snapshot")
        return []

    stream = StateStream(lambda: {"status": status.copy()}, events_since)
    with connected(stream, block_at=1) as slow:
        assert slow.blocked.wait(1)
        for n in range(1, 21):  # more than the outbox holds: the writer must resync
            status["n"] = n
            stream.broadcaster.tick()
        slow.release.set()
        tick = threading.Thread(target=stream.broadcaster.tick, daemon=True)
        try:
            assert building.wait(1)
            status["n"] = 21
            tick.start()
            tick.join(0.2)  # long enough to finish if the resync did not hold the lock
        finally:
            finish.set()
        tick.join(1)
        assert slow.next()["seq"] == 0
        snapshot = slow.next()
        status["n"] = 22
        stream.broadcaster.tick()
        patch = slow.next()
        assert (snapshot["type"], patch["type"], patch["seq"]) == ("snapshot", "patch", snapshot["seq"] + 1)


def test_disconnecting_an_idle_client_ends_the_writer_waiting_on_its_empty_queue():
    stream = StateStream(lambda: {"status": {}})
    before = set(threading.enumerate())
    with connected(stream) as idle:
        assert idle.next()["seq"] == 0
        (writer,) = [t for t in threading.enumerate() if t not in before and t.name == "state-writer"]
        idle.close()  # the peer goes away: recv raises in the handler
        writer.join(1)
        assert not writer.is_alive()
    assert stream.broadcaster.client_count == 0


def eventually(condition, within=5.0):
    deadline = time.monotonic() + within
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def open_peer_that_never_reads(port):
    """A dashboard that completes the handshake and then never reads again."""
    peer = socket.socket()
    peer.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
    peer.connect(("127.0.0.1", port))
    key = base64.b64encode(os.urandom(16)).decode()
    peer.sendall(f"GET /state?v=2 HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                 f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
    response = b""
    while not response.endswith(b"\r\n\r\n"):
        response += peer.recv(1)
    return peer


def read_until_closed(peer):
    peer.settimeout(5)
    try:
        while peer.recv(65536):
            pass
    except ConnectionResetError:
        pass
    return True


def test_a_peer_that_never_reads_is_cut_at_the_send_deadline_and_resyncs_on_reconnect(monkeypatch):
    monkeypatch.setattr(state_stream, "STATE_SEND_CHECK_SECONDS", 0.02)
    monkeypatch.setattr(state_stream, "STATE_SEND_DEADLINE_SECONDS", 60.0)
    status = {"n": 0, "blob": ""}
    stream = StateStream(lambda: {"status": dict(status)})
    sockets = []

    def handle(ws):
        # Small fixed buffers, so the stall does not depend on autotuning.
        ws.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 16384)
        sockets.append(ws)
        stream._handle(ws)

    url = "ws://127.0.0.1:{}/state?v=2"
    with serve(handle, "127.0.0.1", 0, ping_interval=0.1, ping_timeout=0.1) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.socket.getsockname()[1]
        with connect(url.format(port), max_size=None) as healthy:
            assert json.loads(healthy.recv(timeout=2))["seq"] == 0
            status["blob"] = "x" * (1 << 20)
            stream.broadcaster.tick()
            assert json.loads(healthy.recv(timeout=2))["seq"] == 1
            writers = {t for t in threading.enumerate() if t.name == "state-writer"}
            # Its first snapshot alone overfills the buffers: sendall blocks
            # before the first keepalive ping is even due.
            stalled = open_peer_that_never_reads(port)

            def new_writers():  # the handler attaches first, then starts the writer
                return [t for t in threading.enumerate() if t.name == "state-writer" and t not in writers]

            assert eventually(lambda: stream.broadcaster.client_count == 2 and new_writers())
            (stalled_writer,) = new_writers()
            for n in range(2, 22):  # more than its outbox holds
                status["n"] = n
                stream.broadcaster.tick()
                assert json.loads(healthy.recv(timeout=2))["seq"] == n
            time.sleep(0.6)  # three keepalive periods: a ping that got out would have timed out
            # The library cannot help: its ping waits for the lock that sendall holds.
            assert (stream.broadcaster.client_count, sockets[-1].protocol_mutex.locked()) == (2, True)

            monkeypatch.setattr(state_stream, "STATE_SEND_DEADLINE_SECONDS", 0.2)
            assert eventually(lambda: stream.broadcaster.client_count == 1)
            stalled_writer.join(2)
            assert not stalled_writer.is_alive()
            assert read_until_closed(stalled)  # what makes a real dashboard reconnect
            stalled.close()

            time.sleep(0.5)  # idle for longer than the deadline: waiting is not a stalled send
            status["n"] = 22
            stream.broadcaster.tick()
            assert json.loads(healthy.recv(timeout=2))["seq"] == 22
        with connect(url.format(port), max_size=None) as returning:
            snapshot = json.loads(returning.recv(timeout=2))
            status["n"] = 23
            stream.broadcaster.tick()
            patch = json.loads(returning.recv(timeout=2))
        server.shutdown()

    assert ((snapshot["type"], snapshot["seq"], snapshot["status"]["n"]), (patch["type"], patch["seq"])) == (
        ("snapshot", 22, 22), ("patch", 23))
