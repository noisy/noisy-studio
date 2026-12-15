"""Per-conversation routes: mute, skip-all, the log, real-time keep-open and harness rendering."""

import pytest


@pytest.fixture
def two_conversations(state):
    state.register_agent("builder", "Builder")
    state.register_agent("reviewer", "Reviewer")
    state.set_active_agent("builder")
    return state


def _play(state, agent: str) -> int:
    card = state.create_utterance("claude", "playing through speakers…", status_code="playing", text="Done.", agent=agent)
    state.set_playing_utterance_id(card)
    return card


def _statuses(state) -> list[tuple[str, str]]:
    return [(card["agent"], card["status"]) for card in state.utterances()]


def _kinds(state) -> list[str]:
    return [event["kind"] for event in state.events_since(0)]


def test_muting_a_conversation_cuts_its_own_clip_and_keeps_it_for_catch_up(post, two_conversations, stopped_players):
    _play(two_conversations, "builder")

    answer = post("/mute-agent", {"agent": "builder"})

    assert answer == (200, {"muted_agents": ["builder"]})
    assert (stopped_players, _statuses(two_conversations)) == (["stop"], [("builder", "unheard — conversation muted")])


def test_muting_a_conversation_does_not_cut_another_ones_clip(post, two_conversations, stopped_players):
    _play(two_conversations, "reviewer")

    answer = post("/mute-agent", {"agent": "builder"})

    assert answer == (200, {"muted_agents": ["builder"]})
    assert (stopped_players, _statuses(two_conversations)) == ([], [("reviewer", "playing through speakers…")])


def test_unmuting_gives_a_conversation_its_voice_back(post, two_conversations):
    two_conversations.set_agent_muted("builder", True)
    two_conversations.set_agent_muted("reviewer", True)

    answer = post("/mute-agent", {"agent": "builder", "muted": False})

    assert answer == (200, {"muted_agents": ["reviewer"]})


def test_muting_needs_a_conversation(post, two_conversations):
    answer = post("/mute-agent", {"muted": True})

    assert (answer, two_conversations.muted_agents) == ((400, {"error": "agent required"}), [])


@pytest.mark.parametrize(
    "body, skipped_agent, kept_agent",
    [
        pytest.param({"agent": "reviewer"}, "reviewer", "builder", id="the_named_conversation"),
        pytest.param({}, "builder", "reviewer", id="the_active_one_by_default"),
    ],
)
def test_skip_all_settles_one_conversations_backlog(post, two_conversations, body, skipped_agent, kept_agent):
    for agent in ("builder", "reviewer"):
        two_conversations.create_utterance("claude", "unheard — voice muted", text="Old news.", agent=agent, status_code="unheard")
        two_conversations.create_utterance("claude", "queued", text="Next answer.", agent=agent, status_code="queued")

    answer = post("/skip-unheard", body)

    assert answer == (200, {"skipped": 2})
    assert sorted(_statuses(two_conversations)) == sorted([
        (skipped_agent, "skipped — dismissed by you"),
        (skipped_agent, "skipped — dismissed by you"),
        (kept_agent, "unheard — voice muted"),
        (kept_agent, "queued"),
    ])


def test_skip_all_with_nothing_unheard_stays_quiet(post, two_conversations):
    answer = post("/skip-unheard", {"agent": "builder"})

    assert (answer, "agent" in _kinds(two_conversations)) == ((200, {"skipped": 0}), False)


def test_the_log_can_be_read_whole_or_for_one_conversation(get, two_conversations):
    for agent in ("builder", "reviewer"):
        two_conversations.create_utterance("claude", "played", text=f"{agent} speaks", agent=agent, status_code="played")

    whole = get("/utterances")
    one = get("/utterances?agent=reviewer")

    assert ([card["text"] for card in whole[1]["utterances"]], [card["text"] for card in one[1]["utterances"]]) == (
        ["builder speaks", "reviewer speaks"], ["reviewer speaks"])


class _RealtimeSessions:
    def __init__(self):
        self.kept = []

    def keep_open(self, agent: str) -> None:
        self.kept.append(agent)


@pytest.mark.parametrize(
    "body, expected_answer, expected_kept",
    [
        pytest.param({"agent": " builder "}, (200, {"ok": True}), ["builder"], id="named_conversation"),
        pytest.param({}, (400, {"error": "agent required"}), [], id="no_conversation"),
    ],
)
def test_keep_open_reaches_the_conversations_realtime_session(post, state, body, expected_answer, expected_kept):
    state.live_sessions = _RealtimeSessions()

    answer = post("/realtime/keep", body)

    assert (answer, state.live_sessions.kept) == (expected_answer, expected_kept)


@pytest.mark.parametrize(
    "moment, exit_code",
    [
        pytest.param("wake", 2, id="waking_an_idle_session_blocks_its_stop"),
        pytest.param("mid_turn", 0, id="mid_turn_only_adds_context"),
        pytest.param(None, 0, id="mid_turn_by_default"),
    ],
)
def test_rendering_dresses_messages_for_the_conversations_harness(post, state, moment, exit_code):
    state.conversations.adopt("session-1", "Builder", harness="claude-hooks")

    status, answer = post("/harness/render", {"conversation": "session-1", "messages": ["run the tests"], "moment": moment})

    assert (status, answer["exit_code"], "run the tests" in answer["context"]) == (200, exit_code, True)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"conversation": "stranger", "messages": ["hello"]}, id="unknown_conversation"),
        pytest.param({"conversation": "session-1", "messages": ["  ", ""]}, id="only_blank_messages"),
        pytest.param({"conversation": "session-1"}, id="no_messages"),
    ],
)
def test_there_is_nothing_to_render_without_a_conversation_and_words(post, state, body):
    state.conversations.adopt("session-1", "Builder", harness="claude-hooks")

    assert post("/harness/render", body) == (404, {"error": "unknown conversation or no messages"})


@pytest.mark.parametrize(
    "body, expected_agent",
    [
        pytest.param({"agent": "reviewer"}, "reviewer", id="the_speaking_conversation"),
        pytest.param({}, "builder", id="the_active_one_when_unnamed"),
    ],
)
def test_speech_events_draw_the_speakers_card(post, two_conversations, body, expected_agent):
    cards = []
    for kind in ("speak", "speak_audio", "speak_done"):
        post("/event", {"kind": kind, "detail": "Tests are green.", "chars": 1_000_000, **body})
        [card] = two_conversations.utterances()
        cards.append((card["agent"], card["text"], card["status_code"]))

    assert cards == [
        (expected_agent, "Tests are green.", "synthesizing"),
        (expected_agent, "Tests are green.", "playing"),
        (expected_agent, "Tests are green.", "played"),
    ]


def test_a_speech_event_counts_what_the_synthesis_cost(post, two_conversations):
    post("/event", {"kind": "speak", "detail": "Tests are green.", "chars": 1_000_000})

    [card] = two_conversations.utterances()
    assert card["cost_usd"] == pytest.approx(two_conversations.session_cost_usd["claude"])
    assert card["cost_usd"] > 0
