import pytest

from noisy_studio.harness import message_parts


@pytest.mark.parametrize(("card", "queued"), [
    (None, "words"),
    ({"id": 1}, "words"),
    ({"part": 1, "final": False}, "(part 1 of a longer message, continues) words"),
    ({"part": 2, "final": True}, "(part 2, final) words"),
    # A part that never learned it was not the last one ends the message.
    ({"part": 2}, "(part 2, final) words"),
], ids=["note", "one-part message", "continues", "final", "unmarked part"])
def test_queued_text_opens_with_the_part_marker(card, queued):
    assert message_parts.delivered_text("words", card) == queued


@pytest.mark.parametrize(("texts", "waits"), [
    ([], False),
    (["plain words"], False),
    (["(part 1 of a longer message, continues) a", "[PERSONA] note", "summary please"], True),
    (["(part 1 of a longer message, continues) a", "(part 2, final) [Noisy Studio: scratched.]", "[PERSONA] note"], False),
], ids=["empty", "one-part message", "notes after a continuing part", "notes after a closing note"])
def test_the_last_part_in_a_batch_decides_whether_more_is_coming(texts, waits):
    assert message_parts.awaits_final(texts) is waits


def test_only_a_continuing_part_promises_more():
    texts = ["(part 1 of a longer message, continues) a", "(part 2, final) b", "plain (part 1 of a longer message, continues)"]

    assert [message_parts.continues(text) for text in texts] == [True, False, False]


def test_a_part_after_a_recalled_one_says_so_after_its_marker():
    card = {"part": 3, "final": False, "recalled_before": [2, 1]}

    queued = message_parts.delivered_text("words", card)

    assert (queued, message_parts.awaits_final([queued])) == (
        "(part 3 of a longer message, continues) [Noisy Studio: the user recalled parts 1 and 2.] words", True)


def test_a_lost_part_carries_the_recall_it_was_to_tell():
    assert message_parts.lost_part_note(2, True, "this part held no words", [1]) == (
        "(part 2, final) [Noisy Studio: the user recalled part 1.] "
        "[Noisy Studio: this part held no words. The message ends with the parts before it.]")
