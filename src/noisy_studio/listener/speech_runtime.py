"""Per-listener synthesis and playback queues. No threads until first use."""

import itertools
import threading
import time
from collections import deque
from concurrent.futures import Future

from noisy_studio.listener.audio_cache import AudioCache
from noisy_studio.listener.presynth import AheadWorker, Renders

# A pair of network renders can run ahead of the single speaker.
_SYNTH_WORKERS = 2
_SHUTDOWN_TIMEOUT = 1.0


class _SerialWorker:
    """Daemon worker(s) starting jobs in strict submit order — with a fast
    lane.

    Fresh speech appends to the tail; a user's replay click means "play
    this NOW", so it jumps ahead of everything still queued (but never cuts
    into the job already running — one voice at a time stays inviolable).
    Replays keep click order among themselves: a jump lands behind earlier
    jumps, not in front of them, so CATCH UP replays a backlog in sequence.

    `workers` > 1 keeps the START order strict but lets jobs overlap — the
    synth stage uses this so a whole queued burst renders concurrently
    (the clip closest to playing always starts first). is_next() is only
    meaningful on a single-worker instance (the playback stage).
    """

    def __init__(self, name: str, workers: int = 1) -> None:
        self._jobs: deque[tuple[int, object, tuple, Future, bool]] = deque()
        self._cond = threading.Condition()
        self._current: int | None = None
        self._running = 0
        self._stopping = False
        self._threads = [
            threading.Thread(target=self._run, name=f"{name}-{i}" if workers > 1 else name, daemon=True)
            for i in range(workers)
        ]
        self._started = False

    def submit(self, seq, fn, *args, jump_queue: bool = False) -> Future:
        future: Future = Future()
        job = (seq, fn, args, future, jump_queue)
        with self._cond:
            if self._stopping:
                raise RuntimeError("speech worker closed")
            if not self._started:
                for thread in self._threads:
                    thread.start()
                self._started = True
            if jump_queue:
                behind_earlier_jumps = 0
                for queued in self._jobs:
                    if not queued[4]:
                        break
                    behind_earlier_jumps += 1
                self._jobs.insert(behind_earlier_jumps, job)
            else:
                self._jobs.append(job)
            self._cond.notify()
        return future

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._jobs and not self._stopping:
                    self._cond.wait()
                if self._stopping:
                    return
                seq, fn, args, future, _ = self._jobs.popleft()
                self._current = seq
                self._running += 1
            try:
                if future.set_running_or_notify_cancel():
                    try:
                        future.set_result(fn(*args))
                    except BaseException as error:  # delivered via future.result()
                        future.set_exception(error)
            finally:
                with self._cond:
                    self._current = None
                    self._running -= 1

    def is_next(self, seq: int) -> bool:
        """Is `seq` the job this worker runs now, or the very next one?"""
        with self._cond:
            if self._current is not None:
                return self._current == seq
            return bool(self._jobs) and self._jobs[0][0] == seq

    def idle(self) -> bool:
        """Nothing queued and nothing running on any of its workers."""
        with self._cond:
            return not self._jobs and not self._running

    def stop(self) -> None:
        with self._cond:
            self._stopping = True
            pending, self._jobs = self._jobs, deque()
            self._cond.notify_all()
        # Future callbacks may acquire the admission lock or inspect the queue.
        for _, _, _, future, _ in pending:
            future.cancel()

    def join(self, deadline: float) -> None:
        if self._started:
            for thread in self._threads:
                if thread is not threading.current_thread():
                    thread.join(max(0, deadline - time.monotonic()))


class SpeechRuntime:
    def __init__(self) -> None:
        self.synth = _SerialWorker("tts-synth", workers=_SYNTH_WORKERS)
        self.playback = _SerialWorker("playback")
        self.cache = AudioCache()
        # Paid renders of one clip are never doubled (presynth.Renders), and
        # parked cards render in the background while both stages are idle.
        self.renders = Renders()
        self.ahead = AheadWorker(is_idle=lambda: self.synth.idle() and self.playback.idle())
        self.sequence = itertools.count(1)
        self.pending_cards: set[int] = set()
        self.deferred_resumes: dict[int, tuple[str, str | None]] = {}
        # A completed future can synchronously release or resubmit its card.
        self.admission = threading.RLock()
        self.closed = False

    def close_admission(self) -> None:
        """Freeze new cards and automatic resumes before the final history snapshot."""
        with self.admission:
            self.closed = True
            self.deferred_resumes.clear()

    def close(self) -> None:
        self.close_admission()
        self.playback.stop()
        self.synth.stop()
        self.ahead.stop()

    def join(self) -> None:
        # A provider call already in progress may not be interruptible.
        deadline = time.monotonic() + _SHUTDOWN_TIMEOUT
        self.synth.join(deadline)
        self.playback.join(deadline)
        self.ahead.join(deadline)
