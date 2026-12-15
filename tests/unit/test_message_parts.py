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
