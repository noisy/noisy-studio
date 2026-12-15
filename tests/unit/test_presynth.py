"""Messages that park unheard are rendered ahead, so catching up starts at once.

A fake TTS provider and a fake speaker: nothing here plays sound or calls a
real provider.
"""

import re
import threading
import time

import pytest

from noisy_studio import tts
from noisy_studio.listener import audio_cache, history, presynth, speech
from noisy_studio.listener.state import ListenerState

DAY = presynth.PRESYNTH_IDLE_CUTOFF_SECONDS
CAP = presynth.PRESYNTH_MAX_WAITING_PER_CONVERSATION
HOUR = 3600


class FakeTTS:
    """Renders at once, or when its gate opens, and records every paid call."""

    name = "fake"
    label = "fake TTS"

    def __init__(self):
        self.supports_streaming = False
        self.rendered: list[str] = []
        self.streamed: list[str] = []
        self._gates: dict[str, threading.Event] = {}
        self._started: dict[str, threading.Event] = {}

    def gate(self, text: str) -> threading.Event:
        """Hold the render of `text` until the returned event is set."""
        self._started[text] = threading.Event()
        self._gates[text] = threading.Event()
        return self._gates[text]

    def wait_started(self, text: str) -> bool:
        return self._started[text].wait(5)

    async def synthesize(self, text, voice_id, language, speed):
        self.rendered.append(text)
        if text in self._gates:
            self._started[text].set()
            assert self._gates[text].wait(5)
        return tts.SynthesizedAudio(f"audio:{text}".encode(), "audio/mpeg", 0.0)

    async def speak_streaming(self, text, voice_id, language, speed, on_first_audio=None,
                              on_audio_chunk=None, on_playback_complete=None):
        self.streamed.append(text)
        if on_audio_chunk:
            on_audio_chunk(f"audio:{text}".encode())
        if on_playback_complete:
            on_playback_complete()

    def cost_usd(self, text_chars):
        return text_chars / 1_000_000


@pytest.fixture
def fake_tts(monkeypatch):
    provider = FakeTTS()
    monkeypatch.setattr(speech.providers, "active_tts", lambda: provider)
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: False)
    monkeypatch.setattr(speech, "ECHO_TAIL_SECONDS", 0)
    return provider


@pytest.fixture
def speakers(monkeypatch):
    """What reached the speaker, in order."""
    played = []

    async def play(audio, _content_type):
        played.append(audio)

    monkeypatch.setattr(speech.playback, "play", play)
    return played


@pytest.fixture
def state(request):
    listener = ListenerState()
    listener.speech.cache = audio_cache.AudioCache(directory=None)
    request.addfinalizer(listener.shutdown_speech)
    for agent in ("a1", "a2"):
        listener.register_agent(agent)
    listener.set_active_agent("a1")
    return listener


def _drain(state):
    assert state.speech.ahead.drain(5)


def _replay(state, card):
    """The dashboard's replay: the card's id and its agent, no speaker, and the
    text without a voice tag or outer quotes (replaySpeechText)."""
    text = re.match(r'(?:\[[^\]]+\]\s*)?[„"]?([\s\S]*?)[”"]?\Z', card["text"]).group(1).strip()
    future = speech.submit(state, text, agent=card["agent"], card=False, source_id=card["id"])
    future.result(timeout=5)


def _park(state, text, agent="a2", **options):
    speech.submit(state, text, agent=agent, **options).result(timeout=5)
    return next(card for card in state.utterances(agent) if card["text"] == text)


def _row(row_id, role, at, status, code, agent="a2", **fields):
    return {"id": row_id, "role": role, "status": status, "status_code": code, "status_coded_text": status,
            "text": f"{role} {row_id}", "agent": agent, "started_at": at, "updated_at": at,
            "committed_at": at, **fields}


def _restore(state, rows):
    """History as a daemon restart restores it."""
    state.load_history({"version": 2, "sequence": max(row["id"] for row in rows),
                        "conversations": {"a2": rows}})


def _hand_muted(state):
    state.set_agent_muted("a2", True)
    return lambda: state.set_agent_muted("a2", False)


def _focus_elsewhere(state):
    state.set_listening_mode("focus")
    return lambda: state.set_listening_mode("adhd")


def _all_muted(state):
    state.set_voice_muted(True)
    return lambda: state.set_voice_muted(False)


def _realtime_has_the_speaker(state):
    state.route_to_realtime("a1")
    return state.end_realtime_route


def _parked_realtime_session(state):
    # Handed to a real-time session that does not take the answer (closed,
    # or not the agent's own words): it parks unheard. One that takes it is
    # covered in test_an_answer_its_real_time_session_never_voiced_...
    state.set_live_agents(frozenset({"a2"}))
    return lambda: state.set_live_agents(frozenset())


SILENCED = [
    pytest.param(_hand_muted, id="conversation muted by hand"),
    pytest.param(_focus_elsewhere, id="focus on another conversation"),
    pytest.param(_all_muted, id="mute all agents"),
    pytest.param(_realtime_has_the_speaker, id="a real-time session has the speaker"),
    pytest.param(_parked_realtime_session, id="real-time session that does not take it"),
]


@pytest.mark.parametrize("silence", SILENCED)
def test_a_parked_message_is_rendered_ahead_and_its_replay_plays_from_the_cache(state, fake_tts, speakers, silence):
    restore = silence(state)
    card = _park(state, "The build is green.")
    _drain(state)
    parked = (state.utterances("a2")[0]["status_code"], list(fake_tts.rendered), list(speakers))
    restore()
    _replay(state, card)

    assert (parked, fake_tts.rendered, speakers) == (
        ("unheard", ["The build is green."], []),
        ["The build is green."],
        [b"audio:The build is green."],
    )


def test_live_tts_mode_renders_ahead_in_batch_and_never_streams(state, fake_tts, speakers, monkeypatch):
    fake_tts.supports_streaming = True
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: True)
    state.set_agent_muted("a2", True)

    _park(state, "Parked in live mode.")
    _drain(state)

    assert (fake_tts.rendered, fake_tts.streamed, speakers) == (["Parked in live mode."], [], [])


@pytest.mark.parametrize("cut", [
    pytest.param(lambda state: state.set_voice_muted(True), id="mute all agents"),
    pytest.param(lambda state: state.set_listening_mode("focus"), id="focus moves to another conversation"),
])
def test_a_streamed_clip_cut_short_is_rendered_for_catch_up(state, fake_tts, speakers, monkeypatch, cut):
    """Live TTS caches only a stream that finished: the cut card needs a clip."""
    fake_tts.supports_streaming = True
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: True)

    async def cut_mid_stream(text, *_args, on_audio_chunk=None, **_kwargs):
        fake_tts.streamed.append(text)
        on_audio_chunk(b"half a clip")
        cut(state)
        state.interrupt_playing_as_unheard("silenced mid-clip")
        raise speech.playback.PlaybackInterrupted("player stopped")

    monkeypatch.setattr(fake_tts, "speak_streaming", cut_mid_stream)
    card = _park(state, "Cut in the middle.")  # a2 speaks aloud: ADHD, the mic on a1
    _drain(state)
    state.set_voice_muted(False)
    state.set_listening_mode("adhd")
    _replay(state, card)

    assert (fake_tts.streamed, fake_tts.rendered, speakers) == (
        ["Cut in the middle."], ["Cut in the middle."], [b"audio:Cut in the middle."])


def test_a_message_ending_in_a_quote_is_rendered_as_its_replay_will_ask_for_it(state, fake_tts, speakers):
    state.set_agent_muted("a2", True)
    card = _park(state, 'I called it "presynth"')
    _drain(state)
    state.set_agent_muted("a2", False)
    _replay(state, card)

    assert len(fake_tts.rendered) == 1


def test_a_subagents_message_is_rendered_in_the_voice_its_replay_uses(state, fake_tts, speakers):
    state.set_agent_muted("a2", True)
    card = _park(state, "From the researcher.", speaker="researcher", voice_override="rex")
    _drain(state)
    state.set_agent_muted("a2", False)
    _replay(state, card)

    assert (fake_tts.rendered, speakers) == (["From the researcher."], [b"audio:From the researcher."])


def test_an_answer_its_real_time_session_never_voiced_is_rendered_ahead(state, fake_tts, speakers):
    from noisy_studio.listener import live_sessions

    card_id = state.create_utterance("claude", speech.LIVE_SESSION_WAITING_STATUS, status_code="holding",
                                     text="Never voiced.", agent="a2")
    live_sessions._return_unvoiced(state, card_id)
    _drain(state)

    assert (fake_tts.rendered, speakers, state.utterances("a2")[0]["status_code"]) == (
        ["Never voiced."], [], "unheard")


def test_rendering_ahead_leaves_the_card_unheard_and_records_its_cost(state, fake_tts, speakers):
    state.set_voice_muted(True)

    _park(state, "Twelve chars")
    _drain(state)
    card = state.utterances("a2")[0]

    assert (card["status"], card["cost_usd"], state.usage["tts_chars"]) == (
        "unheard — voice muted", 12 / 1_000_000, 12)


@pytest.mark.parametrize(("first_unheard_hours_ago", "rendered"), [(23, True), (25, False)])
def test_a_conversation_unheard_for_over_a_day_is_no_longer_rendered_ahead(
        state, fake_tts, speakers, first_unheard_hours_ago, rendered):
    now = time.time()
    state.speech.ahead.clock = lambda: now
    _restore(state, [
        _row(1, "claude", now - 30 * HOUR, "played", "played"),
        _row(2, "claude", now - first_unheard_hours_ago * HOUR, "unheard — conversation muted", "unheard"),
    ])
    state.set_agent_muted("a2", True)

    _park(state, "Still working.")
    _drain(state)

    assert fake_tts.rendered == (["Still working."] if rendered else [])


def _listen(state):
    state.set_agent_muted("a2", False)
    _park(state, "Heard aloud.")
    state.set_agent_muted("a2", True)


def _speak_to_it(state):
    state.create_utterance("user", "delivered", text="How is it going?", agent="a2")


@pytest.mark.parametrize("come_back", [
    pytest.param(_listen, id="listening to it"), pytest.param(_speak_to_it, id="speaking to it")])
def test_coming_back_to_a_conversation_resumes_rendering_ahead(state, fake_tts, speakers, come_back):
    now = time.time()
    state.speech.ahead.clock = lambda: now
    _restore(state, [_row(1, "claude", now - 2 * DAY, "unheard — conversation muted", "unheard")])
    state.set_agent_muted("a2", True)
    _park(state, "Nobody listens.")
    _drain(state)

    come_back(state)
    _park(state, "Welcome back.")
    _drain(state)

    assert [text for text in fake_tts.rendered if text != "Heard aloud."] == ["Welcome back."]


@pytest.mark.parametrize("code", ["empty", "dropped"])
def test_a_noise_the_microphone_picked_up_is_not_coming_back(state, fake_tts, speakers, code):
    now = time.time()
    state.speech.ahead.clock = lambda: now
    _restore(state, [
        _row(1, "claude", now - 25 * HOUR, "unheard — conversation muted", "unheard"),
        _row(2, "user", now - HOUR, f"{code} — no speech", code),
    ])
    state.set_agent_muted("a2", True)

    _park(state, "Still nobody.")
    _drain(state)

    assert fake_tts.rendered == []


def test_a_thread_outgrowing_its_history_still_reaches_the_cutoff(state, fake_tts, speakers, monkeypatch):
    """More messages than history keeps, all unheard: the first one is gone."""
    monkeypatch.setattr(history, "CONVERSATION_HISTORY_SIZE", 2)
    now = time.time()
    state.speech.ahead.clock = lambda: now
    _restore(state, [_row(1, "claude", now - 23 * HOUR, "unheard — conversation muted", "unheard")])
    state.set_agent_muted("a2", True)
    for text in ("One.", "Two.", "Three."):
        _park(state, text)
        _drain(state)

    state.speech.ahead.clock = lambda: now + 2 * HOUR
    _park(state, "A day after the first.")
    _drain(state)

    assert fake_tts.rendered == ["One.", "Two.", "Three."]


def test_a_long_backlog_has_its_newest_ready_and_renders_its_oldest_on_demand(state, fake_tts, speakers):
    state.set_agent_muted("a2", True)
    cards = []
    for n in range(CAP + 1):
        cards.append(_park(state, f"Message {n}."))
        _drain(state)
    ahead = list(fake_tts.rendered)
    state.set_agent_muted("a2", False)

    _replay(state, cards[-1])
    after_newest = fake_tts.rendered[len(ahead):]
    for card in cards[:-1]:  # catch-up: oldest first
        _replay(state, card)

    assert (ahead, after_newest, fake_tts.rendered[len(ahead):]) == (
        [card["text"] for card in cards], [], ["Message 0."])


def test_after_a_burst_the_freshest_is_rendered_first_and_the_overtaken_are_not_paid_for(state, fake_tts, speakers):
    release = fake_tts.gate("Live answer.")
    live = speech.submit(state, "Live answer.", agent="a1")
    assert fake_tts.wait_started("Live answer.")
    for n in range(CAP + 2):
        speech.render_ahead(state, state.create_utterance(
            "claude", "unheard — conversation muted", status_code="unheard", text=f"Message {n}.", agent="a2"))

    release.set()
    live.result(timeout=5)
    _drain(state)

    assert fake_tts.rendered == ["Live answer."] + [f"Message {n}." for n in reversed(range(2, CAP + 2))]


@pytest.fixture
def small_disk(state, tmp_path, monkeypatch):
    """A disk with room for one full cap, and no memory tier to hide behind."""
    monkeypatch.setattr(audio_cache, "DISK_MAX_CLIPS", CAP)
    monkeypatch.setattr(audio_cache, "MEMORY_MAX_CLIPS", 0)
    state.speech.cache = audio_cache.AudioCache(directory=tmp_path)


@pytest.mark.parametrize("flood_is_muted", [
    pytest.param(True, id="a muted backlog"), pytest.param(False, id="a conversation speaking aloud")])
def test_a_busy_conversation_never_pushes_out_what_another_has_ready(
        state, small_disk, fake_tts, speakers, flood_is_muted):
    state.set_agent_muted("a1", True)
    state.set_agent_muted("a2", flood_is_muted)
    waiting = [_park(state, f"Quiet {n}.", agent="a1") for n in range(3)]
    _drain(state)

    for n in range(2 * CAP):
        _park(state, f"Flood {n}.")
        _drain(state)
    state.set_agent_muted("a1", False)
    for card in waiting:
        _replay(state, card)

    assert sorted(text for text in fake_tts.rendered if text.startswith("Quiet")) == ["Quiet 0.", "Quiet 1.", "Quiet 2."]


def test_an_abandoned_message_makes_room_once_the_cache_is_full(state, small_disk, fake_tts, speakers):
    state.set_agent_muted("a1", True)
    abandoned = _park(state, "Abandoned.", agent="a1")
    _drain(state)

    state.speech.ahead.clock = lambda: time.time() + DAY + HOUR
    for n in range(CAP):
        _park(state, f"Spoken {n}.")
    cached = state.speech.cache.card_ids()

    assert (abandoned["id"] in cached, len(cached)) == (False, CAP)


def test_a_replay_during_its_background_render_waits_for_it_instead_of_paying_again(
        state, fake_tts, speakers, monkeypatch):
    fake_tts.supports_streaming = True
    monkeypatch.setattr(speech, "_tts_streaming", lambda _state, _provider: True)
    release = fake_tts.gate("Slow to render.")
    state.set_agent_muted("a2", True)
    card = _park(state, "Slow to render.")
    assert fake_tts.wait_started("Slow to render.")

    state.set_agent_muted("a2", False)
    replay = speech.submit(state, card["text"], agent="a2", card=False, source_id=card["id"])
    release.set()
    replay.result(timeout=5)

    assert (fake_tts.rendered, fake_tts.streamed, speakers) == (
        ["Slow to render."], [], [b"audio:Slow to render."])


def test_a_card_scheduled_twice_is_rendered_once(state, fake_tts, speakers):
    card_id = state.create_utterance("claude", "unheard — conversation muted", status_code="unheard",
                                     text="Only once.", agent="a2")

    speech.render_ahead(state, card_id)
    speech.render_ahead(state, card_id)
    _drain(state)
    speech.render_ahead(state, card_id)
    _drain(state)

    assert fake_tts.rendered == ["Only once."]


def test_a_message_dismissed_before_its_turn_is_never_rendered(state, fake_tts, speakers):
    release = fake_tts.gate("Live answer.")
    card_id = state.create_utterance("claude", "unheard — conversation muted", status_code="unheard",
                                     text="Dismissed.", agent="a2")
    live = speech.submit(state, "Live answer.", agent="a1")
    assert fake_tts.wait_started("Live answer.")

    speech.render_ahead(state, card_id)
    state.skip_unheard("a2")
    release.set()
    live.result(timeout=5)
    _drain(state)

    assert fake_tts.rendered == ["Live answer."]


def test_background_rendering_waits_while_live_speech_is_rendering(state, fake_tts, speakers):
    release = fake_tts.gate("Live answer.")
    card_id = state.create_utterance("claude", "unheard — conversation muted", status_code="unheard",
                                     text="Later.", agent="a2")
    live = speech.submit(state, "Live answer.", agent="a1")
    assert fake_tts.wait_started("Live answer.")

    speech.render_ahead(state, card_id)
    time.sleep(3 * presynth.IDLE_POLL_SECONDS)
    while_live = list(fake_tts.rendered)
    release.set()
    live.result(timeout=5)
    _drain(state)

    assert (while_live, fake_tts.rendered) == (["Live answer."], ["Live answer.", "Later."])


def test_a_slow_background_render_does_not_delay_live_speech(state, fake_tts, speakers):
    release = fake_tts.gate("Later.")
    card_id = state.create_utterance("claude", "unheard — conversation muted", status_code="unheard",
                                     text="Later.", agent="a2")
    speech.render_ahead(state, card_id)
    assert fake_tts.wait_started("Later.")
    try:
        speech.submit(state, "Live answer.", agent="a1").result(timeout=5)
        heard_meanwhile = list(speakers)
    finally:
        release.set()

    assert heard_meanwhile == [b"audio:Live answer."]
