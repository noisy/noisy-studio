import sqlite3

import pytest

from noisy_studio.harness.claude.journal import Journal
from noisy_studio.harness.provider import Speech

SESSION = '00000000-0000-4000-8000-000000000001'


class CommitFailsOnce:
    """The journal's connection, except that the next commit fails like a
    locked database does."""

    def __init__(self, connection):
        self._connection = connection
        self.fail_next_commit = False

    def commit(self):
        if self.fail_next_commit:
            self.fail_next_commit = False
            raise sqlite3.OperationalError('database is locked')
        return self._connection.commit()

    def __getattr__(self, name):
        return getattr(self._connection, name)


@pytest.fixture
def journal(tmp_path):
    journal = Journal(tmp_path / 'deliveries.sqlite3')
    journal._connection = CommitFailsOnce(journal._db())
    return journal


def test_a_claim_whose_commit_failed_can_be_claimed_again(journal):
    speech = Speech(1, SESSION, 'hello', 100.0)
    journal.add(speech)
    journal._connection.fail_next_commit = True
    with pytest.raises(sqlite3.OperationalError):
        journal.claim([speech])

    assert journal.claim([speech]) == [speech]


def test_a_failed_claim_is_not_saved_by_the_next_write(journal):
    speech, other = Speech(1, SESSION, 'hello', 100.0), Speech(2, SESSION, 'again', 101.0)
    journal.add(speech)
    journal._connection.fail_next_commit = True
    with pytest.raises(sqlite3.OperationalError):
        journal.claim([speech])
    journal.add(other)

    assert [(s.utterance_id, r.state) for s, r in journal.entries()] == [(1, 'queued'), (2, 'queued')]
