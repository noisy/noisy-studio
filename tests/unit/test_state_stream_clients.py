"""Drive the socket handlers with deterministic backpressure."""

import json
import queue
import threading
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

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

    def recv(self):
        self.closed.wait(10)
        raise ConnectionError("closed")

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
