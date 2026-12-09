"""POST /conversation-message: text delivered to a named conversation."""

import http.client
import json

import pytest

from noisy_studio.listener import http_api
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def state():
    state = ListenerState()
    state.register_agent("front")
    state.register_agent("worker")
    state.set_active_agent("front")
    return state


@pytest.fixture
def post(state):
    server = http_api.start_http_api(state, 0)

    def _post(body: dict) -> tuple[int, dict]:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("POST", "/conversation-message", body=json.dumps(body))
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    yield _post
    server.shutdown()


def test_the_message_reaches_the_named_conversation_not_the_active_one(state, post):
    status, _ = post({"agent": "worker", "text": "Which file handles live STT?"})

    assert (status, [t.text for t in state.drain("worker")], state.drain("front")) == (
        200, ["Which file handles live STT?"], []
    )


def test_the_message_shows_as_the_users_words_in_that_conversation(state, post):
    _, body = post({"agent": "worker", "text": "Which file handles live STT?"})

    card = next(u for u in state.utterances("worker") if u["id"] == body["utterance_id"])
    assert (card["role"], card["text"]) == ("user", "Which file handles live STT?")


@pytest.mark.parametrize("body", [{"agent": "worker"}, {"text": "hello"}, {"agent": " ", "text": "hi"}])
def test_a_message_without_a_conversation_or_text_is_refused(state, post, body):
    status, _ = post(body)

    assert (status, state.drain("worker")) == (400, [])
