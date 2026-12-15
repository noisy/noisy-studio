"""Offline v2 benchmark. Run with uv run --frozen python tools/bench_state_stream.py.

Two local socket pairs drain status patches. This measures sendall, without
WebSocket framing, network delay or UI work. Lock timings are the longest
wait / hold by the snapshot reader in a tick, without competing writers.
"""

import os
import socket
import tempfile
import threading
from contextlib import ExitStack
from statistics import quantiles
from time import perf_counter_ns
from unittest.mock import patch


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


class Sink:
    def __init__(self, stack):
        writer, reader = socket.socketpair()
        self.writer = stack.enter_context(writer)
        self.elapsed = 0

        def drain():
            with reader:
                while reader.recv(65536):
                    pass

        threading.Thread(target=drain, daemon=True).start()

    def offer(self, payload):
        encoded = payload.encode()
        start = perf_counter_ns()
        self.writer.sendall(encoded)
        self.elapsed += perf_counter_ns() - start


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
    elapsed = 0

    def build():
        nonlocal elapsed
        start = perf_counter_ns()
        result = http_api.state_snapshot(state)
        elapsed = perf_counter_ns() - start
        return result

    broadcaster = StateBroadcaster(build)
    samples = []
    with ExitStack() as stack:
        sinks = [Sink(stack), Sink(stack)]
        for sink in sinks:
            if not broadcaster.attach(sink, 2):
                raise RuntimeError("could not attach local sink")
        for i in range(85):
            state.set_recording(bool(i % 2))  # a status patch with unchanged history
            for sink in sinks:
                sink.elapsed = 0
            lock.wait = lock.hold = 0
            start = perf_counter_ns()
            broadcaster.tick()
            total = perf_counter_ns() - start
            if i >= 5:
                samples.append((elapsed, lock.wait, lock.hold, sum(s.elapsed for s in sinks), total))
    print(conversations * 200, *(f"{quantiles(col, n=100)[94] / 1e6:.5f}" for col in zip(*samples)), flush=True)


def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ["NOISY_STUDIO_CONFIG_DIR"] = folder
        from noisy_studio.listener import http_api

        with (patch.object(http_api, "_maybe_refresh_latest_version", lambda _: None),
              patch.object(http_api.credentials, "api_key", lambda: ""),
              patch.object(http_api.credentials, "api_key_hint", lambda: "")):
            print("cards p95_ms_build wait hold send tick")
            for count in (1, 25, 100, 250):
                profile(count)


if __name__ == "__main__":
    main()
