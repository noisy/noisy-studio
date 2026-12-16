"""A microphone that needs longer than the deadline to open ends up in use.

A Bluetooth headset can take that long after the Mac wakes. Closing the
stream it delivered in the end sent every attempt into the same wait. The
capture loop, the guard and the stream's owner are real here; only
PortAudio is fake, and an open is held with an event, never with a sleep.
"""

import threading

import pytest

from noisy_studio.listener import daemon
from noisy_studio.listener.audio_guard import AudioCallGuard

from .replay import NoFrames, signal, silence

OPEN_INPUT = daemon._open_input_stream  # the replay fixture replaces it
STALL = NoFrames(2)  # long enough for the loop to reopen a silent stream
BEFORE_RETRY = NoFrames(18)  # the backoff after one failed reopen is 20 s


class FakePortAudio:
    def __init__(self):
        self.opens: list[str] = []
        self.alive: list[FakeStream] = []
        self.most_alive = 0
        self.cut_off: list[FakeStream] = []
        self.broken: set[str] = set()  # devices that refuse to open
        self.hold_at = ""  # "open": no stream yet; "handover": it delivers, but its opener has not returned
        self._release = threading.Event()

    def hold(self, where: str):
        self.hold_at = where
        self._release.clear()

    def wait_if_held(self, where: str):
        if self.hold_at == where:
            assert self._release.wait(10), "the test never released the open"

    def release(self):
        self.hold_at = ""
        self._release.set()
        for worker in threading.enumerate():
            if worker.name.startswith("audio-call"):
                worker.join(10)
                assert not worker.is_alive()

    def reinitialize(self):
        """Pa_Terminate frees every open stream, also one its owner still counts on."""
        self.cut_off += self.alive
        self.alive.clear()

    def deliver(self, frame):
        for stream in list(self.alive):
            stream.callback(frame)


class FakeStream:
    def __init__(self, portaudio: FakePortAudio, callback, device: str = "", **_options):
        self.portaudio, self.callback, self.name = portaudio, callback, device
        portaudio.opens.append(device)
        portaudio.wait_if_held("open")
        if device in portaudio.broken:
            raise daemon.sd.PortAudioError("Internal PortAudio error")

    def start(self):
        self.portaudio.alive.append(self)
        self.portaudio.most_alive = max(self.portaudio.most_alive, len(self.portaudio.alive))

    @property
    def device(self):
        self.portaudio.wait_if_held("handover")
        raise AttributeError("no hardware behind a fake")

    def stop(self):
        pass

    def close(self):
        self.portaudio.alive.remove(self)


class Guard(AudioCallGuard):
    """The real guard, giving up on a held open at once and never on another call.

    `return_after` lets the held open return right after the owner has seen
    it stuck that many times, so a test can place the return in any gap
    between two of the owner's steps.
    """

    def __init__(self, log, portaudio: FakePortAudio):
        super().__init__(log)
        self._portaudio = portaudio
        self.return_after = 0

    def run(self, label, call, **options):
        held = label == "opening the input stream" and self._portaudio.hold_at
        self._timeout = 0.02 if held else 10.0
        return super().run(label, call, **options)

    @property
    def wedged(self):
        stuck = super().wedged
        if stuck and self.return_after:
            self.return_after -= 1
            if not self.return_after:
                self._portaudio.release()
        return stuck


@pytest.fixture
def portaudio(replay, monkeypatch):
    portaudio = FakePortAudio()

    def open_input(listener, config, on_audio, wanted):
        if not portaudio.opens:
            replay.open_input(listener, config, on_audio, wanted)
            replay.on_audio = portaudio.deliver
        return OPEN_INPUT(listener, config, on_audio, wanted)

    monkeypatch.setattr(daemon, "_open_input_stream", open_input)
    monkeypatch.setattr(daemon, "_reinitialize_portaudio", portaudio.reinitialize)
    monkeypatch.setattr(daemon.sd, "InputStream", lambda **options: FakeStream(portaudio, **options))
    monkeypatch.setenv(daemon.INPUT_DEVICE_ENV_VAR, "Headset")
    yield portaudio
    portaudio.release()
    assert (portaudio.most_alive, portaudio.alive, portaudio.cut_off) == (1, [], [])  # whatever the test was about


@pytest.fixture
def guard(portaudio, monkeypatch):
    guard = Guard(daemon._log, portaudio)
    monkeypatch.setattr(daemon, "AudioCallGuard", lambda _log: guard)
    return guard


def in_use(portaudio: FakePortAudio) -> list[str]:
    return [stream.name for stream in portaudio.alive]


@pytest.mark.parametrize("held_at", ["open", "handover"])
def test_a_late_open_is_adopted_and_heard_without_a_second_open(replay, portaudio, guard, held_at):
    seen = []

    state = replay.run(
        lambda _s: portaudio.hold(held_at), STALL, BEFORE_RETRY,
        signal(3),  # in a handover the stream already delivers; nobody listens yet
        lambda s: seen.append((in_use(portaudio) if held_at == "open" else [], s.active_input_device)),
        lambda _s: portaudio.release(), signal(1),
        lambda s: seen.append((in_use(portaudio), s.active_input_device)),
        signal(20), silence(75),
    )

    assert seen == [([], ""), (["Headset"], "Headset")]
    assert portaudio.opens == ["Headset", "Headset"]
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert replay.batches == [signal(20).tobytes() + silence(67).tobytes()]


# How often the owner looks at a stuck open from the deadline until just past
# the retry that comes due 20 s later; with a changed pick it looks more often.
@pytest.mark.parametrize(("pick", "looks"), [
    *(("Headset", looks) for looks in range(1, 13)),
    *(("Desk mic", looks) for looks in range(1, 23)),
])
def test_whenever_a_late_open_returns_there_is_one_stream_and_it_is_the_pick(replay, portaudio, guard, pick, looks):
    def abandon_next_open(_state):
        portaudio.hold("open")
        guard.return_after = looks

    state = replay.run(
        abandon_next_open, STALL, lambda s: s.set_input_device(pick),
        NoFrames(60, until=lambda: not portaudio.hold_at), signal(20), silence(75),
    )

    assert guard.return_after == 0, "the open never returned: this many looks do not happen"
    assert [t.text for t in state.drain("agent1")] == ["heard"]
    assert state.active_input_device == pick
    assert portaudio.opens == ["Headset", "Headset", *([pick] if pick != "Headset" else [])]


def test_a_late_open_of_a_microphone_no_longer_picked_is_closed_and_the_new_pick_opens(replay, portaudio, guard):
    seen = []

    replay.run(
        lambda _s: portaudio.hold("open"), STALL, lambda s: s.set_input_device("Desk mic"), BEFORE_RETRY,
        lambda _s: portaudio.release(), lambda s: seen.append((in_use(portaudio), s.active_input_device)), NoFrames(0.5),
        lambda s: seen.append((in_use(portaudio), s.active_input_device)),
    )

    # The loop decides what is in use, so the opener's thread never announces it.
    assert seen == [(["Headset"], ""), (["Desk mic"], "Desk mic")]
    assert portaudio.opens == ["Headset", "Headset", "Desk mic"]


def test_a_late_open_that_fails_is_retried_after_the_same_backoff(replay, portaudio, guard):
    opens = []

    def fail_late(_state):
        portaudio.broken = {"Headset", ""}
        portaudio.release()
        portaudio.broken = set()

    state = replay.run(
        lambda _s: portaudio.hold("open"), STALL, fail_late, BEFORE_RETRY,
        lambda _s: opens.append(len(portaudio.opens)), STALL, signal(20), silence(75),
    )

    assert opens == [3]  # the first open, the late one and its stand-in
    assert portaudio.opens == ["Headset", "Headset", "", "Headset"]
    assert [t.text for t in state.drain("agent1")] == ["heard"]


def test_a_stream_that_opens_after_the_daemon_stopped_listening_is_closed(replay, portaudio, guard):
    replay.run(lambda _s: portaudio.hold("open"), STALL)
    assert portaudio.alive == []

    portaudio.release()

    assert (portaudio.opens, portaudio.alive) == (["Headset", "Headset"], [])


def test_the_footer_stops_naming_the_microphone_once_the_late_one_is_heard(replay, portaudio, guard):
    seen = []

    def look(state):
        seen.append(state.attention.codes({}, {}))

    replay.run(
        lambda _s: portaudio.hold("open"), STALL, look, lambda _s: portaudio.release(), signal(3), look,
    )

    assert seen == [["microphone_stuck"], []]


def sleep_for_an_hour(replay):
    replay.slept += 3600


def press_the_talk_key(replay):
    replay.state.refresh_ptt_hold()


@pytest.mark.parametrize("comes_back", [sleep_for_an_hour, press_the_talk_key])
def test_a_long_backoff_ends_when_the_mac_wakes_or_the_user_wants_to_talk(replay, portaudio, guard, comes_back):
    portaudio.broken = {"Headset", ""}
    opens = []

    state = replay.run(
        NoFrames(32), lambda _s: opens.append(len(portaudio.opens)),  # tried at 0, 10 and 30 s; next at 70 s
        lambda _s: portaudio.broken.clear(), NoFrames(5), lambda _s: opens.append(len(portaudio.opens)),
        lambda _s: comes_back(replay), NoFrames(0.5), lambda _s: opens.append(len(portaudio.opens)),
        signal(20), silence(75),
    )

    assert opens == [6, 6, 7]  # each failed try also asks for the system default
    assert [t.text for t in state.drain("agent1")] == ["heard"]


def test_a_held_talk_key_asks_for_one_retry_not_for_a_storm(replay, portaudio, guard):
    portaudio.broken = {"Headset", ""}
    opens = []
    hold = [step for _ in range(8) for step in (press_the_talk_key, NoFrames(1))]

    replay.run(
        NoFrames(32), lambda _s: opens.append(len(portaudio.opens)),
        *[(lambda _s, act=step: act(replay)) if step is press_the_talk_key else step for step in hold],
        lambda _s: opens.append(len(portaudio.opens)),
        lambda _s: portaudio.broken.clear(), NoFrames(20),
    )

    assert opens == [6, 8]


def test_waking_while_an_open_still_hangs_retries_as_soon_as_it_lets_go(replay, portaudio, guard):
    opens = []

    def fail_late(_state):
        portaudio.broken = {"Headset", ""}
        portaudio.release()
        portaudio.broken = set()

    replay.run(
        lambda _s: portaudio.hold("open"), STALL, lambda _s: sleep_for_an_hour(replay),
        NoFrames(21),  # past a scheduled retry, which an open still hanging turns away
        fail_late, lambda _s: opens.append(len(portaudio.opens)),
        NoFrames(0.5), lambda _s: opens.append(len(portaudio.opens)),
    )

    assert opens == [3, 4]


def test_an_outage_is_one_warning_of_each_kind_however_long_it_lasts(replay, portaudio, guard):
    portaudio.broken = {"Headset", ""}
    counts = []

    def count(state):
        counts.append(sorted(event["detail"].split(" ")[0] for event in state.events_since(0) if event["kind"] == "mic_error"))

    replay.run(
        NoFrames(12), count, NoFrames(600), count,  # ten more minutes of failing retries
        lambda _s: portaudio.broken.clear(), NoFrames(70), signal(5),
        lambda _s: portaudio.broken.update({"Headset", ""}), NoFrames(60), count,
    )

    once = ["No", "cannot", "input"]
    assert counts[:2] == [once, once]
    assert len(counts[2]) > len(once)  # it worked in between, so a new outage is news again


def test_a_missing_headset_is_one_warning_while_the_stand_in_works(replay, portaudio, guard):
    portaudio.broken = {"Headset"}
    seen = []

    replay.run(silence(1200), lambda s: seen.append([e["kind"] for e in s.events_since(0) if e["kind"] == "mic_error"]))

    assert (seen, portaudio.opens.count("Headset") > 2) == ([["mic_error"]], True)  # it keeps trying, it doesn't keep telling
