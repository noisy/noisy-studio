"""A cancel reaches words still being recorded or recognized (#27).

The scratch key and the card's ✕ used to be lost once recording ended:
recognition finished and the words went to the agent anyway.
"""

import pytest

from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.vad import VadConfig

from .replay import signal, silence

# Two parts: the first is committed mid-speech, the second ends the message (#38).
SHORT_PARTS = VadConfig(part_ms=300, part_grace_ms=300)
CLOSING_NOTE = "(part 2, final) [Noisy Studio: the user recalled this part. The message ends with the parts before it.]"


def newest_user_card(state):
    return max((u for u in state.utterances() if u["role"] == "user"), key=lambda u: u["id"])


def statuses(state):
    return [u["status"] for u in state.utterances()]


def during_recognition(replay, mode, cancel, *, call=1):
    """Run `cancel` while the `call`-th recognition is still in progress."""
    calls = []

    def recognize(*_args):
        calls.append(1)
        if len(calls) == call:
            cancel(replay.state)
        return "heard"

    if mode == "live":
        replay.stream.finish.side_effect = recognize
    else:
        replay.provider.transcribe.side_effect = recognize


@pytest.fixture
def cancel_by_id(post):
    """The card's ✕: POST /cancel with the card's id, as the dashboard sends it."""
    answers = []

    def cancel(state):
        answers.append(post("/cancel", {"utterance_id": newest_user_card(state)["id"]}))

    cancel.answers = answers
    return cancel


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_the_scratch_key_during_recognition_drops_the_words_and_spares_the_next_turn(replay, mode):
    during_recognition(replay, mode, lambda state: state.request_recording_abort("cancel hotkey"))

    state = replay.run(signal(20), silence(75), signal(20, seed=2), silence(75), mode=mode)

    assert (statuses(state), [t.text for t in state.drain("agent1")]) == (
        ["cancelled by you", "ready — awaiting pickup"], ["heard"],
    )


@pytest.mark.parametrize("mode", ["batch", "live"])
def test_the_cards_cancel_during_recognition_drops_the_words(replay, mode, cancel_by_id):
    during_recognition(replay, mode, cancel_by_id)

    state = replay.run(signal(20), silence(75), mode=mode)

    assert (cancel_by_id.answers, statuses(state), state.drain("agent1")) == (
        [{"cancelled": True}], ["cancelled by you"], [],
    )


def test_a_cancel_before_recognition_starts_never_pays_for_it(replay, cancel_by_id):
    jobs = []
    replay.executor.submit.side_effect = lambda fn, *args: jobs.append((fn, args))

    def recognize_now(_state):
        while jobs:
            fn, args = jobs.pop(0)
            fn(*args)

    state = replay.run(signal(20), silence(75), cancel_by_id, recognize_now, silence(2))

    assert (cancel_by_id.answers, statuses(state), state.drain("agent1"), replay.provider.transcribe.called) == (
        [{"cancelled": True}], ["cancelled by you"], [], False,
    )


def test_a_dictation_cancelled_in_recognition_types_nothing(replay):
    def begin(state):
        state.set_dictation_session(1)
        state.refresh_ptt_hold()

    def end(state):
        state.set_dictation_session(0)
        state.release_ptt()

    during_recognition(replay, "batch", lambda state: state.request_recording_abort("cancel hotkey"))

    state = replay.run(begin, signal(20), end, silence(2))

    assert (statuses(state), replay.dictation.deliver.called) == (["cancelled by you"], False)


def test_the_cards_cancel_while_recording_scratches_the_turn(replay, cancel_by_id):
    state = replay.run(signal(20), cancel_by_id, silence(75))

    assert (cancel_by_id.answers, statuses(state), state.drain("agent1"), replay.batches) == (
        [{"cancelled": True}], ["cancelled by you"], [], [],
    )


@pytest.mark.parametrize("how", ["card", "scratch route"])
def test_cancelling_the_final_part_in_recognition_closes_the_message_once(replay, cancel_by_id, post, how):
    during_recognition(replay, "batch", cancel_by_id if how == "card" else lambda _state: post("/abort-recording"), call=2)

    state = replay.run(silence(4), signal(30), silence(75), config=SHORT_PARTS)

    assert (statuses(state), [t.text for t in state.drain("agent1")]) == (
        ["ready — awaiting pickup", "cancelled by you"],
        ["(part 1 of a longer message, continues) heard", CLOSING_NOTE],
    )


def test_recognition_finishing_after_a_cancel_neither_reopens_the_card_nor_queues_words():
    state = ListenerState()
    state.register_agent("agent1")
    card = state.create_utterance("user", "transcribing…", status_code="transcribing", agent="agent1")
    cancelled = state.cancel_transcript(card)

    # The STT worker's writers, racing the cancel: the job-start status, then the words.
    state.update_utterance(card, status="transcribing (Replay)…", status_code="transcribing")
    queued = state.add_transcript("heard", card)

    assert (cancelled, queued, statuses(state), state.drain("agent1")) == (True, False, ["cancelled by you"], [])


def test_a_real_time_transcript_is_never_what_a_cancel_means():
    state = ListenerState()
    heard = state.create_utterance("user", "hearing…", status_code="transcribing", text="hi", live=True)

    assert (state.request_recording_abort("cancel hotkey"), state.cancel_transcript(heard), statuses(state)) == (
        0, False, ["hearing…"],
    )
