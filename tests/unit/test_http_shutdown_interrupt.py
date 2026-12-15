"""The shutdown and interruption routes, entered through the HTTP layer.

The logic under them has state-level tests; these pin what a client sees:
status codes, the JSON answer and the state change the request makes.
"""

import http.client
import json
import threading
import time

import pytest

from noisy_studio.listener import http_api
from noisy_studio.listener.http_api import start_http_api
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def state():
    return ListenerState()


@pytest.fixture
def post(state):
    server = start_http_api(state, 0)
    port = server.server_address[1]

    def _post(path: str, body: dict | None = None) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        connection.request("POST", path, body=None if body is None else json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield _post
    # serve_forever notices a shutdown only at its next 0.5 s poll; do not wait for it.
    threading.Thread(target=server.shutdown, daemon=True).start()


@pytest.fixture
def stopped_players(monkeypatch):
    stops = []
    monkeypatch.setattr(http_api.playback, "stop_all_players", lambda: stops.append("stop"))
    return stops


@pytest.fixture
def playing_clip(state):
    card = state.create_utterance(
        "claude", "playing through speakers…", status_code="playing", text="A long answer",
    )
    state.set_playing_utterance_id(card)
    return card


def _card(state: ListenerState, card: int) -> dict:
    return next(u for u in state.utterances() if u["id"] == card)


@pytest.mark.parametrize(
    "body, expected_delay",
    [
        pytest.param({"delay_seconds": 60}, 60, id="agent_restart_after_60s"),
        pytest.param(None, 300, id="default_is_five_minutes"),
        pytest.param({"delay_seconds": 5}, 60, id="agent_cannot_rush_below_60s"),
        pytest.param({"delay_seconds": 0}, 0, id="restart_now_button"),
    ],
)
def test_shutdown_schedules_the_countdown(post, state, body, expected_delay):
    requested_at = time.time()

    status, answer = post("/shutdown", body)

    assert (status, answer) == (200, {"shutdown_at": pytest.approx(requested_at + expected_delay, abs=2)})
    assert state.shutdown_at == answer["shutdown_at"]


def test_shutdown_with_a_negative_delay_still_gets_the_human_countdown(post, state):
    requested_at = time.time()

    _status, answer = post("/shutdown", {"delay_seconds": -1})

    assert answer == {"shutdown_at": pytest.approx(requested_at + 60, abs=2)}


@pytest.mark.parametrize(
    "delay",
    [
        pytest.param("60", id="string"),
        pytest.param(None, id="null"),
        pytest.param(True, id="bool"),
        pytest.param([60], id="list"),
    ],
)
def test_shutdown_with_a_malformed_delay_is_refused_and_schedules_nothing(post, state, delay):
    status, answer = post("/shutdown", {"delay_seconds": delay})

    assert (status, answer) == (400, {"error": "delay_seconds must be a number of seconds"})
    assert state.shutdown_at == 0


@pytest.mark.parametrize(
    "seconds",
    [pytest.param(-30, id="negative_would_rush_it"), pytest.param("soon", id="string")],
)
def test_shutdown_postpone_refuses_a_backward_or_malformed_postpone(post, state, seconds):
    _status, scheduled = post("/shutdown", {"delay_seconds": 60})

    status, answer = post("/shutdown-postpone", {"seconds": seconds})

    assert (status, answer) == (400, {"error": "seconds must be a non-negative number"})
    assert state.shutdown_at == scheduled["shutdown_at"]


@pytest.mark.parametrize(
    "body, expected_extra",
    [
        pytest.param({"seconds": 120}, 120, id="requested_seconds"),
        pytest.param(None, 60, id="default_is_one_minute"),
    ],
)
def test_shutdown_postpone_pushes_the_deadline_out(post, state, body, expected_extra):
    _status, scheduled = post("/shutdown", {"delay_seconds": 60})

    status, answer = post("/shutdown-postpone", body)

    assert (status, answer) == (200, {"shutdown_at": pytest.approx(scheduled["shutdown_at"] + expected_extra)})
    assert state.shutdown_at == answer["shutdown_at"]


def test_shutdown_postpone_without_a_countdown_schedules_nothing(post, state):
    status, answer = post("/shutdown-postpone", {"seconds": 120})

    assert (status, answer) == (200, {"shutdown_at": 0})
    assert state.shutdown_at == 0


def test_shutdown_cancel_stops_even_a_restart_now(post, state):
    post("/shutdown", {"delay_seconds": 0})

    status, answer = post("/shutdown-cancel")

    assert (status, answer) == (200, {"cancelled": True})
    assert state.shutdown_at == 0
    assert not state.claim_scheduled_shutdown()


def test_pause_and_resume_switch_listening_off_and_on(post, state):
    paused = post("/pause")
    paused_state = state.paused
    resumed = post("/resume")

    assert (paused, paused_state) == ((200, {"listening": False}), True)
    assert (resumed, state.paused) == ((200, {"listening": True}), False)


def test_interrupt_settles_the_playing_clip_as_skipped_and_stops_the_players(
    post, state, playing_clip, stopped_players,
):
    status, answer = post("/interrupt")

    assert (status, answer) == (200, {"stopped": True})
    assert (_card(state, playing_clip)["status_code"], _card(state, playing_clip)["status"]) == (
        "skipped", "skipped — stopped by you",
    )
    assert state.playing_clip() is None
    assert stopped_players == ["stop"]


def test_cancel_recalls_a_transcript_still_in_the_queue(post, state):
    card = state.create_utterance("user", "ready — awaiting pickup", text="never mind")
    state.add_transcript("never mind", card)

    status, answer = post("/cancel", {"utterance_id": card})

    assert (status, answer) == (200, {"cancelled": True})
    assert state.snapshot_transcripts() == []


def test_cancel_after_the_agent_drained_the_transcript_reports_false(post, state):
    card = state.create_utterance("user", "ready — awaiting pickup", text="already read")
    state.add_transcript("already read", card)
    state.drain()

    status, answer = post("/cancel", {"utterance_id": card})

    assert (status, answer) == (200, {"cancelled": False})


def _long_message(state, *, first_delivered: bool) -> tuple[int, int]:
    """Part 1 said "continues"; the final part 2 waits in the queue (#38)."""
    first = state.create_utterance("user", "recording…", status_code="recording", agent="agent1")
    state.update_utterance(first, message_id=first, part=1, final=False)
    state.add_transcript("first half", first)
    if first_delivered:
        state.drain("agent1")
    second = state.create_utterance("user", "recording…", status_code="recording", agent="agent1",
                                    message_id=first, part=2)
    state.update_utterance(second, final=True)
    state.add_transcript("second half", second)
    return first, second


def test_recalling_a_final_part_after_part_1_went_out_closes_the_message(post, state):
    _first, second = _long_message(state, first_delivered=True)

    status, answer = post("/cancel", {"utterance_id": second})

    assert (status, answer) == (200, {"cancelled": True})
    assert [t.text for t in state.drain("agent1")] == [
        "(part 2, final) [Noisy Studio: the user recalled this part. The message ends with the parts before it.]"]


def test_recalling_a_whole_long_message_part_by_part_tells_the_agent_nothing(post, state):
    first, second = _long_message(state, first_delivered=False)

    answers = [post("/cancel", {"utterance_id": card}) for card in (first, second)]

    assert (answers, state.drain("agent1")) == ([(200, {"cancelled": True})] * 2, [])


def _message_still_spoken(state, *, first_delivered: bool) -> tuple[int, int]:
    """Part 1 said "continues"; part 2 is still being transcribed (#38)."""
    first = state.create_utterance("user", "recording…", status_code="recording", agent="agent1")
    state.update_utterance(first, message_id=first, part=1, final=False)
    state.add_transcript("first half", first)
    if first_delivered:
        state.drain("agent1")
    second = state.create_utterance("user", "transcribing (Grok)…", status_code="transcribing", agent="agent1",
                                    message_id=first, part=2)
    return first, second


def _part_2_arrives(state, second: int) -> None:
    state.update_utterance(second, final=True)
    state.add_transcript("second half", second)


def test_recalling_part_1_while_part_2_is_spoken_says_so_with_part_2(post, state):
    first, second = _message_still_spoken(state, first_delivered=False)

    status, answer = post("/cancel", {"utterance_id": first})
    _part_2_arrives(state, second)

    assert (status, answer) == (200, {"cancelled": True})
    assert [t.text for t in state.drain("agent1")] == [
        "(part 2, final) [Noisy Studio: the user recalled part 1.] second half"]


def test_part_1_the_agent_already_read_stays_and_part_2_goes_out_as_before(post, state):
    first, second = _message_still_spoken(state, first_delivered=True)

    status, answer = post("/cancel", {"utterance_id": first})
    _part_2_arrives(state, second)

    assert (status, answer) == (200, {"cancelled": False})
    assert [t.text for t in state.drain("agent1")] == ["(part 2, final) second half"]


def test_recalling_part_1_and_then_part_2_tells_the_agent_nothing(post, state):
    first, second = _message_still_spoken(state, first_delivered=False)
    post("/cancel", {"utterance_id": first})
    _part_2_arrives(state, second)

    status, answer = post("/cancel", {"utterance_id": second})

    assert ((status, answer), state.drain("agent1")) == ((200, {"cancelled": True}), [])


def test_abort_recording_requests_a_scratch_of_the_current_utterance(post, state):
    status, answer = post("/abort-recording")

    assert (status, answer) == (200, {"requested": True})
    assert state.recording_abort_pending


@pytest.mark.parametrize(
    "body, expected_muted",
    [
        pytest.param({"muted": True}, True, id="mute"),
        pytest.param({"muted": False}, False, id="unmute"),
        pytest.param(None, True, id="default_mutes"),
    ],
)
def test_mute_sets_the_microphone_mute(post, state, body, expected_muted):
    state.set_user_muted(not expected_muted)

    status, answer = post("/mute", body)

    assert (status, answer) == (200, {"muted": expected_muted})
    assert state.user_muted is expected_muted


def test_voice_mute_parks_the_playing_clip_unheard_and_stops_the_players(
    post, state, playing_clip, stopped_players,
):
    status, answer = post("/voice-mute", {"muted": True})

    assert (status, answer) == (200, {"voice_muted": True})
    assert state.voice_muted
    assert (_card(state, playing_clip)["status_code"], _card(state, playing_clip)["status"]) == (
        "unheard", "unheard — voice muted",
    )
    assert stopped_players == ["stop"]


def test_voice_unmute_leaves_the_playing_clip_alone(post, state, playing_clip, stopped_players):
    state.set_voice_muted(True)

    status, answer = post("/voice-mute", {"muted": False})

    assert (status, answer) == (200, {"voice_muted": False})
    assert not state.voice_muted
    assert _card(state, playing_clip)["status_code"] == "playing"
    assert stopped_players == []
