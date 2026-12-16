"""Pinned: you hear the pinned conversations and the one the mic is on."""

import http.client
import json
import threading

import pytest

from noisy_studio.listener import http_api, settings
from noisy_studio.listener.pinned import set_pinned
from noisy_studio.listener.state import ADHD, FOCUS, PINNED, ListenerState


@pytest.fixture
def state():
    state = ListenerState()
    state.stopped = 0

    def stop():
        state.stopped += 1

    state.stop_playback = stop
    for key in ("a", "b", "c", "d"):
        state.register_agent(key, key.upper())
    state.set_active_agent("a")
    return state


def _playing(state, agent):
    clip = state.create_utterance("claude", "playing…", agent=agent)
    state.set_playing_utterance_id(clip)
    return clip


@pytest.mark.parametrize("mode, silenced", [
    (FOCUS, ["b", "c", "d"]),  # only the mic's, whatever is pinned
    (PINNED, ["c", "d"]),  # the pinned one and the mic's; the muted one stays silent
    (ADHD, ["d"]),  # everyone but the muted one
])
def test_each_mode_silences_its_own_set(state, mode, silenced):
    set_pinned(state, "b", True)
    state.set_agent_muted("d", True)

    state.set_listening_mode(mode)

    assert state.silenced_agents == silenced


def test_pinned_mode_hears_the_mics_conversation_without_a_pin(state):
    set_pinned(state, "b", True)
    state.set_listening_mode(PINNED)

    state.set_active_agent("c")

    assert (state.agent_mute_reason("c"), state.agent_mute_reason("b"), state.agent_mute_reason("a"), state.pins.snapshot()) == (
        None, None, "not pinned", ["b"])


def test_a_pinned_conversation_muted_by_hand_stays_silent_and_keeps_its_pin(state):
    set_pinned(state, "b", True)
    state.set_listening_mode(PINNED)

    state.set_agent_muted("b", True)

    assert (state.agent_mute_reason("b"), state.pins.snapshot()) == ("conversation muted", ["b"])


def test_the_conversation_the_mic_leaves_is_cut_unless_it_is_pinned(state):
    set_pinned(state, "b", True)
    state.set_listening_mode(PINNED)
    left = _playing(state, "a")

    state.set_active_agent("b")
    pinned = _playing(state, "b")
    state.set_active_agent("c")

    assert (state.utterance_is_unheard(left), state.stopped, state.playing_utterance_id) == (True, 1, pinned)


@pytest.mark.parametrize("mode, cut", [(PINNED, True), (ADHD, False)])
def test_unpinning_cuts_the_playing_clip_only_while_pinned_mode_is_on(state, mode, cut):
    set_pinned(state, "b", True)
    state.set_listening_mode(mode)
    clip = _playing(state, "b")

    set_pinned(state, "b", False)

    assert (state.stopped, state.utterance_is_unheard(clip)) == (int(cut), cut)


def test_turning_pinned_on_cuts_a_clip_from_a_conversation_that_is_not_pinned(state):
    set_pinned(state, "b", True)
    clip = _playing(state, "c")

    state.set_listening_mode(PINNED)

    assert (state.stopped, state.utterance_is_unheard(clip)) == (1, True)


def test_pins_survive_a_restart_before_their_conversations_return(state, tmp_path):
    path = tmp_path / "settings.json"
    settings.update_pinned(state, path, "b", True)
    settings.update_pinned(state, path, "c", True)
    settings.update_mode(state, path, "listening_mode", PINNED)  # another write keeps them
    restarted = ListenerState()

    settings.restore(restarted, path)
    restarted.register_agent("d", "D")

    assert (restarted.pins.snapshot(), restarted.listening_mode, restarted.agent_mute_reason("b"), restarted.agent_mute_reason("d")) == (
        ["b", "c"], PINNED, None, "not pinned")


def test_a_damaged_pin_list_is_ignored_on_restore(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"pinned_agents": ["a", 7]}))
    state = ListenerState()

    settings.restore(state, path)

    assert state.pins.snapshot() == []


@pytest.fixture
def post(state, tmp_path, monkeypatch):
    monkeypatch.setattr(http_api, "SETTINGS_FILE", tmp_path / "settings.json")
    server = http_api.start_http_api(state, 0)

    def _post(path: str, body: dict) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("POST", path, body=json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield _post
    server.shutdown()


def test_pinning_over_http_is_idempotent_saved_and_shown_in_the_status(state, post, tmp_path):
    answers = [post("/pin-agent", {"agent": "b"}), post("/pin-agent", {"agent": "c", "pinned": True}), post("/pin-agent", {"agent": "b"})]

    saved = json.loads((tmp_path / "settings.json").read_text())
    assert (answers[-1], saved["pinned_agents"], http_api.status_payload(state)["pinned_agents"]) == (
        (200, {"pinned_agents": ["b", "c"]}), ["b", "c"], ["b", "c"])


def test_pins_are_put_in_order_one_move_at_a_time(state, post, tmp_path):
    for name in ("b", "c", "d"):
        post("/pin-agent", {"agent": name})

    orders = [post("/pin-agent", body)[1]["pinned_agents"] for body in (
        {"agent": "d", "before": "b"},   # to the front
        {"agent": "d", "before": "b"},   # the same move twice changes nothing
        {"agent": "d", "before": None},  # to the end
        {"agent": "a", "before": "c"},   # a new pin straight into its place
        {"agent": "b"},                  # pinning again without a place keeps it
        {"agent": "b", "before": "gone"},  # unpinned meanwhile: last, not lost
        {"agent": "c", "before": "c"},   # in front of itself is no place: last
    )]

    assert orders == [["d", "b", "c"], ["d", "b", "c"], ["b", "c", "d"], ["b", "a", "c", "d"], ["b", "a", "c", "d"],
                      ["a", "c", "d", "b"], ["a", "d", "b", "c"]]
    assert json.loads((tmp_path / "settings.json").read_text())["pinned_agents"] == orders[-1]
    assert post("/pin-agent", {"agent": "b", "before": 3})[0] == 400


def test_unpinning_over_http_takes_the_pin_off_even_twice(state, post):
    post("/pin-agent", {"agent": "b"})

    answers = [post("/pin-agent", {"agent": "b", "pinned": False}), post("/pin-agent", {"agent": "b", "pinned": False})]

    assert answers == [(200, {"pinned_agents": []})] * 2


def test_the_pinned_mode_is_picked_over_http(state, post):
    post("/pin-agent", {"agent": "b"})

    answer = post("/listening-mode", {"mode": "pinned"})

    assert (answer, http_api.status_payload(state)["silenced_agents"]) == ((200, {"listening_mode": "pinned"}), ["c", "d"])


def test_a_conversation_muted_by_hand_cannot_be_pinned(state, post):
    state.set_agent_muted("b", True)

    status, body = post("/pin-agent", {"agent": "b"})

    assert (status, "muted" in body["error"], state.pins.snapshot()) == (409, True, [])


@pytest.mark.parametrize("body, status", [({}, 400), ({"agent": "nobody"}, 404)])
def test_http_refuses_a_pin_without_a_known_conversation(state, post, body, status):
    assert (post("/pin-agent", body)[0], state.pins.snapshot()) == (status, [])


@pytest.mark.parametrize("value", ["false", "true", 0, 1, None, []])
def test_http_refuses_a_pinned_value_that_is_not_a_json_boolean(state, post, value):
    post("/pin-agent", {"agent": "b"})

    status, _ = post("/pin-agent", {"agent": "c", "pinned": value})
    unpin_status, _ = post("/pin-agent", {"agent": "b", "pinned": value})

    assert (status, unpin_status, state.pins.snapshot()) == (400, 400, ["b"])


def _together(calls):
    start = threading.Barrier(len(calls))

    def run(call):
        start.wait()
        call()

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def test_many_pins_at_once_all_land_in_memory_and_in_the_saved_file(state, tmp_path):
    path = tmp_path / "settings.json"
    names = [f"n{index}" for index in range(40)]

    _together([lambda name=name: settings.update_pinned(state, path, name, True) for name in names])

    saved = json.loads(path.read_text())["pinned_agents"]
    assert (sorted(state.pins.snapshot()), sorted(saved), saved) == (sorted(names), sorted(names), state.pins.snapshot())


def test_pins_and_unpins_at_once_in_memory_lose_no_change(state):
    names = [f"n{index}" for index in range(40)]
    for name in names[:20]:
        set_pinned(state, name, True)

    _together([lambda name=name: set_pinned(state, name, name not in names[:20]) for name in names] * 5)

    assert sorted(state.pins.snapshot()) == sorted(names[20:])


def test_settling_a_conversation_takes_its_pin_off_for_good(state, post, tmp_path):
    post("/pin-agent", {"agent": "b"})
    post("/pin-agent", {"agent": "c"})

    post("/dismiss-agent", {"name": "b"})  # Settle; Snooze settles the same way

    saved = json.loads((tmp_path / "settings.json").read_text())
    assert (state.pins.snapshot(), saved["pinned_agents"]) == (["c"], ["c"])


def test_a_pin_that_cannot_be_saved_is_not_applied(state, post, monkeypatch):
    def fail(*_):
        raise OSError("disk full")

    monkeypatch.setattr(settings, "_store", fail)

    status, _ = post("/pin-agent", {"agent": "b"})

    assert (status, state.pins.snapshot()) == (503, [])
