import pytest

from .replay import Replay, isolate


@pytest.fixture
def replay(monkeypatch, tmp_path):
    driver = Replay()
    isolate(driver, monkeypatch, tmp_path)
    return driver
