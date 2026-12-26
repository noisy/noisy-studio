import threading

import pytest

from noisy_studio.listener.audio_guard import (
    STALL_RETRY_MAX_SECONDS,
    AudioCallGuard,
    SleepWatch,
    StampedFrames,
    stall_retry_seconds,
)


def test_a_call_that_finishes_in_time_returns_its_value():
    guard = AudioCallGuard(lambda _m: None, timeout=1)
    assert guard.run('open', lambda: 42) == (True, 42)


def test_errors_reach_the_caller_so_existing_fallbacks_still_apply():
    guard = AudioCallGuard(lambda _m: None, timeout=1)
    with pytest.raises(ValueError):
        guard.run('open', lambda: (_ for _ in ()).throw(ValueError('no device')))


def test_a_stuck_call_is_abandoned_and_blocks_further_calls_until_it_returns():
    logs = []
    release = threading.Event()
    late = []
    guard = AudioCallGuard(logs.append, timeout=0.05)

    def stuck():
        release.wait(5)
        return 'stream'

    assert guard.run('closing the old input stream', stuck, on_late_result=late.append) == (False, None)
    assert guard.wedged
    ran = []
    assert guard.run('PortAudio reinit', lambda: ran.append(1)) == (False, None)
    assert ran == []  # never terminate PortAudio under a stuck call

    release.set()
    for _ in range(100):
        if late:
            break
        threading.Event().wait(0.01)
    assert late == ['stream']  # a stream opened too late is handed back to be closed
    assert guard.run('PortAudio reinit', lambda: 'ok') == (True, 'ok')
    assert any('did not return' in m for m in logs)
    assert any('finally returned' in m for m in logs)


def test_an_abandoned_call_reports_how_long_it_really_took_even_when_noticed_much_later():
    logs = []
    release = threading.Event()
    clock = FakeClock()
    guard = AudioCallGuard(logs.append, timeout=0.05, clock=clock)

    def slow_open():
        release.wait(5)
        clock.now += 8.2

    guard.run('opening the input stream', slow_open)
    release.set()
    for worker in threading.enumerate():
        if worker.name.startswith('audio-call'):
            worker.join(5)
    clock.now += 60.0

    assert not guard.wedged
    assert logs[-1] == '[mic] opening the input stream finally returned after 8.2 s — audio calls resume'


def test_silent_reopens_back_off_instead_of_spinning():
    waits = [stall_retry_seconds(streak, base=2.0) for streak in range(8)]
    assert waits[0] == 2.0  # a fresh stall is still caught quickly
    assert waits == sorted(waits)
    assert waits[-1] == STALL_RETRY_MAX_SECONDS


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def gaps_after(frames, count):
    return [round(frames.get(timeout=0)[1], 2) for _ in range(count)]


def test_a_capture_loop_that_falls_behind_is_not_a_quiet_microphone():
    clock = FakeClock()
    frames = StampedFrames(clock)
    for _ in range(3):
        clock.now += 0.03
        frames.put("frame")
    clock.now += 6.0  # the loop was stuck elsewhere, the mic was not
    assert gaps_after(frames, 3) == [0.03, 0.03, 0.03]


def test_a_microphone_that_stops_delivering_shows_the_gap():
    clock = FakeClock()
    frames = StampedFrames(clock)
    frames.put("before")
    clock.now += 6.0
    frames.put("after")
    assert gaps_after(frames, 2) == [0.0, 6.0]


def test_frames_queued_before_a_slow_reopen_do_not_read_as_a_gap():
    clock = FakeClock()
    frames = StampedFrames(clock)
    frames.put("old stream")
    clock.now += 7.0  # closing, re-initializing and reopening took a while
    frames.restart()
    clock.now += 0.03
    frames.put("new stream")
    assert max(gaps_after(frames, 2)) < 5.0


class Machine:
    """A Mac's clocks and display, moved by hand."""

    def __init__(self):
        self.wall, self.monotonic, self.dark = 1000.0, 50.0, False

    def run(self, seconds):
        self.wall += seconds
        self.monotonic += seconds

    def sleep(self, seconds):
        self.wall += seconds  # mach_absolute_time stands still while the Mac sleeps

    def watch(self):
        return SleepWatch(lambda: self.wall, lambda: self.monotonic, lambda: self.dark)


def test_a_dark_wake_running_into_the_users_wake_counts_as_waking_up():
    mac = Machine()
    mac.dark = True
    watch = mac.watch()
    mac.sleep(900)
    woke_dark = watch.woke()  # the Mac woke by itself, display off: opens fail there
    mac.run(2000)
    during = [watch.woke() for _ in range(3)]
    mac.dark = False  # the lid opens: no sleep in between, so the clocks do not jump
    mac.run(2)

    assert (woke_dark, during, watch.woke(), watch.woke()) == (True, [False, False, False], True, False)


def test_the_display_is_asked_at_most_once_a_second():
    mac = Machine()
    asked = []
    watch = SleepWatch(lambda: mac.wall, lambda: mac.monotonic, lambda: asked.append(1) or False)
    for _ in range(10):
        mac.run(0.03)  # one frame
        watch.woke()

    assert len(asked) == 1  # the one at the start
