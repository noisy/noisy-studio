import json
import re

import pytest

from noisy_studio.listener.state_stream import (
    STATE_VOLATILE_INTERVAL_SECONDS,
    StateBroadcaster,
    diff_status,
    diff_utterances,
    requested_version,
)


class FakeSocket:
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def offer(self, payload):
        if self.fail:
            raise ConnectionError("gone")
        self.sent.append(json.loads(payload))


class FakeDaemon:
    """The two things the broadcaster reads: a snapshot and the event log."""

    def __init__(self):
        self.status = {"agents": {"a": 1}, "active_agent": "a", "nudge_clocks": {"a": 1}}
        self.utterances = [{"id": 1, "text": "hi"}]
        self.events = []
        self.builds = 0
        self.now = 100.0

    def snapshot(self):
        self.builds += 1
        return {"type": "snapshot", "status": json.loads(json.dumps(self.status)),
                "utterances": json.loads(json.dumps(self.utterances))}

    def events_since(self, seq):
        return [e for e in self.events if e["seq"] > seq]

    def broadcaster(self):
        return StateBroadcaster(self.snapshot, self.events_since, clock=lambda: self.now)


@pytest.fixture
def daemon():
    return FakeDaemon()


def test_status_diff_reaches_into_nested_dicts_and_replaces_everything_else():
    old = {"conversations": {"a": {"state": "live", "label": "A"}, "b": {}}, "agents": ["a"], "gone": 1}
    new = {"conversations": {"a": {"state": "idle", "label": "A"}, "c": {}}, "agents": ["a", "b"], "active_agent": None}

    assert diff_status(old, new) == [
        [["conversations", "a", "state"], "idle"],
        [["conversations", "c"], {}],
        [["conversations", "b"]],
        [["agents"], ["a", "b"]],
        [["active_agent"], None],
        [["gone"]],
    ]


def test_status_diff_is_empty_for_equal_states():
    assert diff_status({"a": {"b": [1]}}, {"a": {"b": [1]}}) == []


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ([{"id": 1}], [{"id": 1}], None),
        (
            [{"id": 1, "s": "rec"}, {"id": 2}],
            [{"id": 1, "s": "done"}, {"id": 2}, {"id": 3}],
            {"remove": [], "upsert": [{"id": 1, "s": "done"}, {"id": 3}]},
        ),
        ([{"id": 1}, {"id": 2}], [{"id": 2}, {"id": 3}], {"remove": [1], "upsert": [{"id": 3}]}),
        ([{"id": 1}, {"id": 2}], [{"id": 2}, {"id": 1}], {"replace": [{"id": 2}, {"id": 1}]}),
        ([{"id": 1}], [{"id": 1}, {"id": 1, "x": 1}], {"replace": [{"id": 1}, {"id": 1, "x": 1}]}),
    ],
    ids=["unchanged", "edit-and-append", "trimmed-head", "reordered", "duplicate-ids"],
)
def test_utterance_diff(old, new, expected):
    assert diff_utterances(old, new) == expected


@pytest.mark.parametrize(
    "path, expected",
    [("/state?v=2", 2), ("/state", 1), ("/state?v=9", 2), ("/state?v=x", 1), ("/", None), ("/stateful", None)],
)
def test_requested_version(path, expected):
    assert requested_version(path) == expected


def test_new_client_gets_everything_once_then_only_the_change(daemon):
    daemon.events = [{"seq": 1, "kind": "stt_error"}]
    broadcaster = daemon.broadcaster()
    client = FakeSocket()
    broadcaster.attach(client, 2)
    broadcaster.tick()  # nothing changed: no message
    daemon.status["active_agent"] = "b"
    daemon.utterances.append({"id": 2, "text": "new"})
    broadcaster.tick()

    assert client.sent == [
        {"type": "snapshot", "v": 2, "seq": 0, "status": daemon.status | {"active_agent": "a"},
         "utterances": [{"id": 1, "text": "hi"}], "events": [{"seq": 1, "kind": "stt_error"}]},
        {"type": "patch", "v": 2, "seq": 1, "status": [[["active_agent"], "b"]],
         "utterances": {"remove": [], "upsert": [{"id": 2, "text": "new"}]}},
    ]


def test_a_volatile_only_change_waits_for_the_relaxed_cadence(daemon):
    broadcaster = daemon.broadcaster()
    client = FakeSocket()
    broadcaster.attach(client, 2)
    daemon.status["nudge_clocks"] = {"a": 2}
    broadcaster.tick()
    daemon.now += STATE_VOLATILE_INTERVAL_SECONDS
    broadcaster.tick()

    assert client.sent[1:] == [{"type": "patch", "v": 2, "seq": 1, "status": [[["nudge_clocks", "a"], 2]]}]


def test_events_reach_each_client_exactly_once(daemon):
    broadcaster = daemon.broadcaster()
    early = FakeSocket()
    broadcaster.attach(early, 2)
    daemon.events.append({"seq": 1, "kind": "tts_error"})
    broadcaster.tick()
    late = FakeSocket()
    broadcaster.attach(late, 2)
    daemon.events.append({"seq": 2, "kind": "stt_error"})
    broadcaster.tick()

    delivered = lambda client: [e["seq"] for m in client.sent for e in m.get("events", [])]  # noqa: E731
    assert (delivered(early), delivered(late)) == ([1, 2], [1, 2])


def test_one_build_serves_every_client_and_a_dead_one_is_dropped(daemon):
    broadcaster = daemon.broadcaster()
    healthy, dying = FakeSocket(), FakeSocket()
    broadcaster.attach(healthy, 2)
    broadcaster.attach(dying, 2)
    dying.fail = True
    builds_before = daemon.builds
    daemon.status["active_agent"] = "b"
    broadcaster.tick()

    assert (daemon.builds - builds_before, len(healthy.sent), broadcaster.client_count) == (1, 2, 1)


def test_legacy_client_gets_full_snapshots_on_change(daemon):
    broadcaster = daemon.broadcaster()
    legacy = FakeSocket()
    broadcaster.attach(legacy, 1)
    daemon.status["active_agent"] = "b"
    broadcaster.tick()

    assert legacy.sent[-1] == {"type": "snapshot", "status": daemon.status, "utterances": daemon.utterances}


def test_no_client_means_no_build(daemon):
    broadcaster = daemon.broadcaster()
    broadcaster.tick()
    assert daemon.builds == 0


def test_character_change_updates_status_and_stream():
    from noisy_studio.listener.http_api import state_snapshot, status_payload
    from noisy_studio.listener.state import ListenerState

    state = ListenerState()
    state.register_agent("a1")
    before = state_snapshot(state)
    saved = state.set_character({"voice": "iris", "humor": 80}, "a1")
    after = state_snapshot(state)

    changed_paths = [op[0][:2] for op in diff_status(before["status"], after["status"])]
    assert (after["status"]["agent_characters"]["a1"], status_payload(state)["agent_characters"]["a1"],
            ["agent_characters", "a1"] in changed_paths) == (saved, saved, True)


def test_provider_capability_change_reaches_status_and_stream(monkeypatch):
    from noisy_studio.listener import http_api
    from noisy_studio.listener.state import ListenerState

    capabilities = {'version': 1, 'stt': {'model': 'model-a'}, 'tts': None}
    monkeypatch.setattr(http_api, 'audio_capabilities', lambda: dict(capabilities))
    state = ListenerState()
    before = http_api.state_snapshot(state)
    capabilities['stt'] = {'model': 'model-b'}
    after = http_api.state_snapshot(state)

    assert (http_api.status_payload(state)['audio_capabilities'],
            diff_status(before['status'], after['status'])) == (
        capabilities, [[['audio_capabilities', 'stt', 'model'], 'model-b']])


def test_status_distinguishes_idle_capture_from_an_unconsumed_recording_abort(monkeypatch):
    from noisy_studio.listener import http_api
    from noisy_studio.listener.state import ListenerState

    monkeypatch.setattr(http_api, '_maybe_refresh_latest_version', lambda state: None)
    state = ListenerState()
    before = http_api.status_payload(state)
    state.request_recording_abort()
    requested = http_api.status_payload(state)
    state.consume_recording_abort()
    consumed = http_api.status_payload(state)

    assert [
        (snapshot['recording'], snapshot['recording_abort_pending'])
        for snapshot in (before, requested, consumed)
    ] == [(False, False), (False, True), (False, False)]


def test_real_socket_receives_snapshot_then_patch(daemon):
    import threading

    from websockets.sync.client import connect
    from websockets.sync.server import serve

    from noisy_studio.listener.state_stream import StateStream

    stream = StateStream(daemon.snapshot, daemon.events_since)
    with serve(stream._handle, "127.0.0.1", 0) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.socket.getsockname()[1]
        with connect(f"ws://127.0.0.1:{port}/state?v=2") as client:
            snapshot = json.loads(client.recv(timeout=2))
            daemon.status["active_agent"] = "b"
            stream.broadcaster.tick()
            patch = json.loads(client.recv(timeout=2))
        server.shutdown()

    assert ((snapshot["type"], snapshot["seq"]), patch) == (
        ("snapshot", 0), {"type": "patch", "v": 2, "seq": 1, "status": [[["active_agent"], "b"]]})


def test_status_only_changes_reuse_history_without_copying_cards(monkeypatch):
    from noisy_studio.listener import http_api
    from noisy_studio.listener.state import ListenerState

    state = ListenerState()
    state.register_agent("agent-1", "First")
    card = state.create_utterance("claude", "played", agent="agent-1", text="Hello")
    monkeypatch.setattr(http_api, "status_payload", lambda s: {"recording": s.recording})
    original = http_api.state_snapshot(state)["utterances"]
    state.set_recording(True)
    state.register_agent("agent-1", "First")
    assert http_api.state_snapshot(state)["utterances"] is original
    state.utterances()[0]["text"] = "mutated by caller"
    assert original[0]["text"] == "Hello"
    state.begin_replay(card)
    replay = http_api.state_snapshot(state)["utterances"]
    assert original[0]["status_code"] == "played"
    assert replay[0]["status_code"] == "queued"
    state.update_utterance(card, text="Updated")
    assert http_api.state_snapshot(state)["utterances"][0]["text"] == "Updated"
    assert replay[0]["text"] == "Hello"


def test_label_changes_reach_both_protocols_without_changing_the_card(monkeypatch):
    from noisy_studio.listener import http_api
    from noisy_studio.listener.state import ListenerState

    state = ListenerState()
    monkeypatch.setattr(http_api, "status_payload", lambda _: {})
    state.register_agent("agent-1", "First")
    state.create_utterance("claude", "played", agent="agent-1")
    broadcaster = StateBroadcaster(lambda: http_api.state_snapshot(state))
    legacy, current = FakeSocket(), FakeSocket()
    broadcaster.attach(legacy, 1)
    broadcaster.attach(current, 2)
    state.register_agent("agent-1", "Renamed")
    broadcaster.tick()
    assert legacy.sent[-1]["utterances"][0]["agent_label"] == "Renamed"
    assert current.sent[-1]["utterances"]["upsert"][0]["agent_label"] == "Renamed"
    state.dismiss_agent("agent-1", force=True)
    broadcaster.tick()
    assert "agent_label" not in current.sent[-1]["utterances"]["upsert"][0]
    assert len(legacy.sent) == len(current.sent) == 3


def test_stream_refreshes_after_restore_pickup_and_retention():
    from noisy_studio.listener.history import CONVERSATION_HISTORY_SIZE
    from noisy_studio.listener.state import ListenerState

    state = ListenerState()
    assert state.stream_utterances() == []
    state.load_utterances([{"id": 1, "role": "user", "agent": "agent-1", "text": "Hi", "status": "recording"}])
    before = state.stream_utterances()
    state.load_transcripts([{"utterance_id": 1, "addressee": "agent-1", "text": "Hi", "timestamp": 10}], now=11)
    ready = state.stream_utterances()
    assert before[0]["status"] != ready[0]["status"]
    assert ready[0]["status_code"] == "ready"
    for _ in range(CONVERSATION_HISTORY_SIZE):
        state.create_utterance("claude", "played", agent="agent-1")
    after = state.stream_utterances()
    assert len(after) == CONVERSATION_HISTORY_SIZE and after[0]["id"] == 2
    assert len(ready) == 1


def test_warm_status_and_stream_do_not_scan_history_again(monkeypatch):
    from noisy_studio.listener.history import ConversationHistory
    from noisy_studio.listener.state import ListenerState

    def unexpected_scan(_):
        pytest.fail("unchanged history was scanned again")

    state = ListenerState()
    card = state.create_utterance("claude", "queued", agent="agent-1")
    state.queued_by_agent.clear()  # callers can mutate their copy
    state.stream_utterances()
    with monkeypatch.context() as scoped:
        scoped.setattr(ConversationHistory, "__iter__", unexpected_scan)
        assert state.queued_by_agent == {"agent-1": 1}
        assert state.stream_utterances()[0]["id"] == card
    state.set_playing_utterance_id(card)
    assert state.queued_by_agent == {}
    state.set_playing_utterance_id(0)
    assert state.queued_by_agent == {"agent-1": 1}
    state.update_utterance(card, status="played")
    assert state.queued_by_agent == {}
    state.create_utterance("claude", "queued", agent="agent-2")
    assert state.queued_by_agent == {"agent-2": 1}


def test_refresh_failure_does_not_consume_a_sequence_or_advance_the_event_cursor(daemon, monkeypatch):
    from noisy_studio.listener import state_stream

    now = [10.0]
    monkeypatch.setattr(state_stream.time, "time", lambda: now[0])
    broadcaster = daemon.broadcaster()
    client = FakeSocket()
    assert broadcaster.attach(client, 2)
    daemon.events.append({"seq": 1, "kind": "ready"})
    now[0] = 11.0
    daemon.events[0]["bad"] = object()  # cannot be encoded on the wire
    broadcaster.tick()
    assert broadcaster.health() == {"clients": 1, "last_success_at": 10.0, "refresh_errors": 1}
    del daemon.events[0]["bad"]
    broadcaster.tick()
    assert client.sent[1] == {"type": "patch", "v": 2, "seq": 1, "events": daemon.events}
    assert broadcaster.health()["last_success_at"] == 11.0
    now[0] = 12.0
    broadcaster.tick()  # healthy but no visible change
    assert len(client.sent) == 2
    assert broadcaster.health() == {"clients": 1, "last_success_at": 12.0, "refresh_errors": 1}


def failing_broadcaster(daemon, failing):
    def snapshot():
        if failing.is_set():
            raise ValueError(f"cannot encode {daemon.status}")  # an exception's text can quote state
        return daemon.snapshot()

    return StateBroadcaster(snapshot, daemon.events_since)


def test_a_run_of_failed_refreshes_logs_its_first_failure_once_and_never_the_state(daemon, monkeypatch):
    import threading

    from noisy_studio.listener import state_stream

    logged = []
    monkeypatch.setattr(state_stream, "_log", logged.append)
    failing = threading.Event()
    broadcaster = failing_broadcaster(daemon, failing)
    assert broadcaster.attach(FakeSocket(), 2)
    daemon.status["transcript"] = "a private sentence"
    failing.set()
    for _ in range(5):
        broadcaster.tick()
    errors_during_the_run = broadcaster.health()["refresh_errors"]
    failing.clear()
    broadcaster.tick()
    failing.set()
    broadcaster.tick()

    first_failure = re.compile(r"noisy-studio-listener: state stream refresh failed with ValueError"
                               r" at test_state_stream\.py:\d+; repeats are counted in /state-stream/health"
                               r" until it recovers")
    assert (errors_during_the_run, [bool(first_failure.fullmatch(line)) for line in logged], logged[1]) == (
        5, [True, False, True], "noisy-studio-listener: state stream recovered after 5 failed attempts")


def test_health_answers_while_the_failure_log_line_is_stuck(daemon, monkeypatch):
    import threading

    from noisy_studio.listener import state_stream

    stuck, release = threading.Event(), threading.Event()

    def stuck_log(_line):
        stuck.set()
        release.wait(5)

    monkeypatch.setattr(state_stream, "_log", stuck_log)
    failing = threading.Event()
    broadcaster = failing_broadcaster(daemon, failing)
    assert broadcaster.attach(FakeSocket(), 2)
    failing.set()
    ticker = threading.Thread(target=broadcaster.tick, daemon=True)
    ticker.start()
    try:
        assert stuck.wait(1)
        answered = []
        reader = threading.Thread(target=lambda: answered.append(broadcaster.health()), daemon=True)
        reader.start()
        reader.join(1)
        answered_while_stuck = list(answered)
    finally:
        release.set()
    ticker.join(1)
    assert [(health["clients"], health["refresh_errors"]) for health in answered_while_stuck] == [(1, 1)]


def test_health_is_available_over_http_even_if_the_snapshot_builder_fails():
    import http.client

    from noisy_studio.listener.http_api import start_http_api
    from noisy_studio.listener.state import ListenerState
    from noisy_studio.listener.state_stream import StateStream

    def broken():
        raise ValueError("private diagnostic")

    server = start_http_api(ListenerState(), 0)
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=2)
        connection.request("GET", "/state-stream/health")
        response = connection.getresponse()
        response.read()
        assert response.status == 503
        server.state_stream = StateStream(broken)
        assert not server.state_stream.broadcaster.attach(FakeSocket(), 2)
        connection.request("GET", "/state-stream/health")
        response = connection.getresponse()
        assert response.status == 200
        assert json.loads(response.read()) == {"clients": 0, "last_success_at": None, "refresh_errors": 1}
        connection.close()
    finally:
        server.shutdown()
