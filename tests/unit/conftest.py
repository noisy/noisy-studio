"""Background renders (listener/presynth.py) stay inside the test that caused them."""

import threading
import time

import pytest

from noisy_studio import tts
from noisy_studio.listener.presynth import AheadWorker


@pytest.fixture(autouse=True)
def contained_background_renders(monkeypatch):
    """Any message that parks unheard is rendered in the background, also in
    tests about something else. Such a render must not run on into the next
    test, nor reach the real TTS call when the test faked none."""
    workers = []
    initialize, synthesize = AheadWorker.__init__, tts.synthesize

    def tracked(worker, *args, **kwargs):
        initialize(worker, *args, **kwargs)
        workers.append(worker)

    async def never_from_the_background(*args, **kwargs):
        if threading.current_thread().name == "tts-ahead":
            raise RuntimeError("this test fakes no TTS")
        return await synthesize(*args, **kwargs)

    monkeypatch.setattr(AheadWorker, "__init__", tracked)
    monkeypatch.setattr(tts, "synthesize", never_from_the_background)
    yield
    for worker in workers:
        worker.stop()
    for worker in workers:
        worker.join(time.monotonic() + 5)
