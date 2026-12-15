"""Offline v2 benchmark. Run with uv run --frozen python tools/bench_state_stream.py.

It drives the production StateBroadcaster and one _Outbox writer thread per
client, as the daemon does since #213. Each client's socket is a local
socket pair: the fake WebSocket length-prefixes a message and sendall()s it,
and a reader on the other end timestamps each message once it has all of it.
There is no WebSocket framing, network delay or UI work.

Each sample changes the state (a status patch with unchanged history), calls
tick() once and waits until the healthy client has read that patch. The
daemon's ticker runs every 100 ms, so in production a change also waits up to
that long for its tick; delivery here starts at the tick.

Columns (p95 over 80 ticks, ms):
- build: http_api.state_snapshot;
- hold: the longest the snapshot reader held ListenerState._lock in the tick;
- tick: the whole tick() - build, diff, encode and enqueue for every client;
- deliver: state change -> the patch fully read from the healthy client.

Each runs twice: with the healthy client alone ("alone"), then with a
stalled one beside it ("+stalled"). A stalled client never reads during the
80 ticks: its writer blocks in sendall on the first snapshot and its queue
overflows into a resync. Then it is released. "resync" is how long rebuilding
its snapshot holds the broadcaster lock; "recover" runs from the release to
the moment it has read that new snapshot.
"""

import os
import queue
import re
import socket
import tempfile
import threading
from statistics import quantiles
from time import perf_counter_ns
from unittest.mock import patch

TICKS = 80
WARMUP = 5
PATCH_SEQ = re.compile(rb'^\{"type": "patch", "v": 2, "seq": (\d+)')


class TimedLock:
    def __init__(self, lock):
        self.lock = lock
        self.wait = self.hold = 0

    def __enter__(self):
        started = perf_counter_ns()
        self.lock.acquire()
        self.acquired = perf_counter_ns()
        self.wait = max(self.wait, self.acquired - started)

    def __exit__(self, *_):
        self.hold = max(self.hold, perf_counter_ns() - self.acquired)
        self.lock.release()


class Peer:
    """One dashboard: the production outbox and writer, a socket pair, a reader."""

    def __init__(self, broadcaster, reading=True):
        from noisy_studio.listener.state_stream import _Outbox

        self.ours, self.theirs = socket.socketpair()
        self.received = queue.Queue()  # (kind, seq, perf_counter_ns) per complete message
        self.reading = threading.Event()
        if reading:
            self.reading.set()
        self.outbox = _Outbox(2)
        if not broadcaster.attach(self.outbox, 2):
            raise RuntimeError("could not attach a local client")
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.writer = threading.Thread(target=self.outbox.write, args=(self, broadcaster),
                                       daemon=True, name="state-writer")
        self.reader.start()
        self.writer.start()

    def send(self, payload):  # the writer's ws.send
        data = payload.encode()
        self.ours.sendall(len(data).to_bytes(4, "big") + data)

    def close(self):  # the writer's ws.close
        pass

    def _read(self):
        self.reading.wait()
        with self.theirs.makefile("rb") as stream:
            while len(header := stream.read(4)) == 4:
                body = stream.read(int.from_bytes(header, "big"))
                arrived = perf_counter_ns()
                match = PATCH_SEQ.match(body[:64])
                self.received.put(("patch", int(match[1]), arrived) if match else ("snapshot", None, arrived))

    def until(self, kind, seq=None):
        while True:
            got, number, arrived = self.received.get(timeout=120)
            if got == kind and (seq is None or number == seq):
                return arrived

    def shut(self):
        self.reading.set()
        self.outbox.close()
        self.writer.join(10)
        self.ours.close()
        self.reader.join(10)
        self.theirs.close()


def p95(values):
    return quantiles(values, n=100)[94] / 1e6


def profile(conversations):
    from noisy_studio.listener import http_api
    from noisy_studio.listener.state import ListenerState
    from noisy_studio.listener.state_stream import StateBroadcaster

    state = ListenerState()
    for i in range(conversations):
        agent = f"agent-{i}"
        state.register_agent(agent, f"Conversation {i}")
        for _ in range(200):
            state.create_utterance("claude", "played", agent=agent, text="x" * 100)
    lock = state._lock = TimedLock(state._lock)
    built = 0

    def build():
        nonlocal built
        start = perf_counter_ns()
        result = http_api.state_snapshot(state)
        built = perf_counter_ns() - start
        return result

    broadcaster = StateBroadcaster(build)
    resyncs = []
    original_resync = broadcaster.resync

    def timed_resync(client):
        start = perf_counter_ns()
        try:
            return original_resync(client)
        finally:
            resyncs.append(perf_counter_ns() - start)

    broadcaster.resync = timed_resync
    flip = False

    def sample(healthy):
        nonlocal flip
        rows = []
        for i in range(TICKS + WARMUP):
            flip = not flip
            changed = perf_counter_ns()
            state.set_recording(flip)
            lock.wait = lock.hold = 0
            start = perf_counter_ns()
            broadcaster.tick()
            ticked = perf_counter_ns() - start
            delivered = healthy.until("patch", broadcaster._seq) - changed
            if i >= WARMUP:
                rows.append((built, lock.hold, ticked, delivered))
        return [p95(column) for column in zip(*rows)]

    healthy = Peer(broadcaster)
    healthy.until("snapshot")
    try:
        build_ms, hold_ms, tick_alone, deliver_alone = sample(healthy)
        stalled = Peer(broadcaster, reading=False)
        try:
            _, _, tick_stalled, deliver_stalled = sample(healthy)
            if not stalled.outbox._resync:
                raise RuntimeError("the stalled client never overflowed its queue")
            released = perf_counter_ns()
            stalled.reading.set()
            stalled.until("snapshot")  # the first snapshot, finally read
            recover = (stalled.until("snapshot") - released) / 1e6
        finally:
            stalled.shut()
    finally:
        healthy.shut()
    resync = max(resyncs) / 1e6 if resyncs else float("nan")
    print(f"{conversations * 200:>6} {build_ms:8.3f} {hold_ms:7.3f} {tick_alone:8.3f} {deliver_alone:8.3f} "
          f"{tick_stalled:8.3f} {deliver_stalled:8.3f} {resync:8.3f} {recover:8.1f}", flush=True)


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["NOISY_STUDIO_CONFIG_DIR"] = folder
        from noisy_studio.listener import http_api

        with (patch.object(http_api, "_maybe_refresh_latest_version", lambda _: None),
              patch.object(http_api.credentials, "api_key", lambda: ""),
              patch.object(http_api.credentials, "api_key_hint", lambda: "")):
            print("                          ----- alone -----  ---- +stalled ----")
            print(" cards    build    hold     tick  deliver     tick  deliver   resync  recover   (ms)")
            for count in (1, 25, 100, 250):
                profile(count)


if __name__ == "__main__":
    main()
