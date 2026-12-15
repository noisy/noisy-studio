"""Feed PCM and between-frame actions to the native daemon on a virtual clock."""

import io
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from noisy_studio import playback, providers
from noisy_studio.harness.agent_provider import AgentProviders
from noisy_studio.listener import capture, daemon, dictation, hotkey, state
from noisy_studio.listener.audio_guard import StampedFrames
from noisy_studio.listener.microphone_input import OpenedInput
from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.vad import VadConfig

CONFIG = VadConfig()


@dataclass(frozen=True)
class NoFrames:
    """The microphone delivers nothing: the capture loop's waits run out."""

    seconds: float
    until: Callable[[], bool] = lambda: False


Step = np.ndarray | NoFrames | Callable[[ListenerState], object]


def silence(count: int) -> np.ndarray:
    return np.zeros((count, CONFIG.frame_samples), dtype=np.int16)


def signal(count: int, seed: int = 1) -> np.ndarray:
    # Distinct frames make dropped, repeated and reordered samples observable.
    return np.random.default_rng(seed).integers(-8000, 8000, (count, CONFIG.frame_samples), dtype=np.int16)


def read_pcm(source) -> bytes:
    with wave.open(source, "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (CONFIG.sample_rate, 1, 2)
        return wav.readframes(wav.getnframes())


def short_phrase() -> np.ndarray:
    clip = Path(__file__).parents[2] / "fixtures/audio/lux-2.wav"
    samples = np.frombuffer(read_pcm(str(clip)), dtype=np.int16)
    padded = np.pad(samples, (CONFIG.sample_rate, 3 * CONFIG.sample_rate))
    return padded[:len(padded) // CONFIG.frame_samples * CONFIG.frame_samples].reshape(-1, CONFIG.frame_samples)


class Replay:
    def __init__(self):
        self.now = 100.0
        self.slept = 0.0  # time the Mac spent asleep: only the wall clock counts it
        self.frames = StampedFrames(clock=self.monotonic)
        self.stream = Mock(spec=providers.STTStreamSession)
        self.provider = Mock(spec=providers.STTProvider, label="Replay", supports_streaming=True)
        self.provider.cost_usd.return_value = self.provider.streaming_cost_usd.return_value = 0.0
        self.provider.open_stream.return_value = self.stream
        self.stream.finish.return_value = self.provider.transcribe.return_value = "heard"
        self.executor = Mock()
        self.executor.submit.side_effect = lambda fn, *args: fn(*args)
        self.archive = Mock()
        self.stop_playback = Mock()
        self.submit_speech = Mock()
        self.realtime = Mock(agents=[])
        self.dictation = Mock(spec=dictation.Dictation)

    def monotonic(self):
        return self.now

    def time(self):
        return self.now + self.slept

    def open_input(self, listener, config, on_audio, wanted):
        self.state = listener
        listener.register_agent("agent1")
        listener.register_agent("agent2")
        self.on_audio = on_audio
        return OpenedInput(Mock(spec=["stop", "close"]), wanted, wanted, wanted)

    def run(self, *steps: Step, mode: str = "batch", config: VadConfig = CONFIG) -> ListenerState:
        if mode == "fallback":
            self.provider.open_stream.side_effect = providers.STTError("connection refused")
        self.mode = "live" if mode == "fallback" else mode
        self.script = self._play(steps)
        self.finished = False
        daemon.run(config)
        assert self.finished, "daemon exited before consuming all frames"
        return self.state

    def _play(self, steps):
        # Actions change state between frames. Follow them with PCM to exercise the loop.
        self.state.set_mode(self.mode)
        for step in steps:
            if callable(step):
                step(self.state)
                continue
            if isinstance(step, NoFrames):
                end = self.now + step.seconds
                while self.now < end - 1e-6 and not step.until():
                    self.now += min(self.wait, end - self.now)
                    yield
                continue
            for frame in step:
                self.now += CONFIG.frame_ms / 1000
                self.on_audio(frame[:, None])
                yield

    def next_frame(self, timeout):
        self.wait = timeout
        try:
            next(self.script)
        except StopIteration:
            self.finished = True
            raise KeyboardInterrupt from None  # normal daemon shutdown
        return StampedFrames.get(self.frames, timeout=0)

    @property
    def streamed(self):
        return b"".join(call.args[0] for call in self.stream.send.call_args_list)

    @property
    def batches(self):
        return [read_pcm(io.BytesIO(call.args[0])) for call in self.provider.transcribe.call_args_list]


def isolate(replay, monkeypatch, tmp_path):
    # Keep daemon.run, on_audio, StampedFrames, the segmenter and transcript routing real.
    monkeypatch.setattr(daemon, "CONFIG_DIR", tmp_path)
    for name in ("CHARACTER_FILE", "VOICE_CLAIMS_FILE", "SPEAKER_COLORS_FILE", "SETTINGS_FILE",
                 "HISTORY_FILE", "PENDING_FILE", "UTTERANCE_AUDIO_DIR"):
        monkeypatch.setattr(daemon, name, tmp_path / getattr(daemon, name).name)
    monkeypatch.setenv(daemon.INPUT_DEVICE_ENV_VAR, "")
    monkeypatch.setenv(daemon.PORT_ENV_VAR, "0")
    monkeypatch.setattr(daemon, "threading", Mock())  # no watchdogs or periodic workers
    monkeypatch.setattr(daemon, "start_http_api", Mock())
    monkeypatch.setattr(daemon, "start_state_stream", Mock())
    monkeypatch.setattr(AgentProviders, "start", Mock())
    monkeypatch.setattr(hotkey, "HotkeyListener", Mock())
    monkeypatch.setattr(dictation, "Dictation", Mock(return_value=replay.dictation))
    monkeypatch.setattr(ListenerState, "live_sessions", replay.realtime)
    monkeypatch.setattr(playback, "prepare_stop_all_players", lambda: replay.stop_playback)
    monkeypatch.setattr(daemon.speech, "submit", replay.submit_speech)
    monkeypatch.setattr(daemon, "_reinitialize_portaudio", Mock())
    monkeypatch.setattr(daemon, "MicrophoneHistory", Mock())  # its cards would shift the utterance ids
    guard = Mock(wedged=False)
    guard.run.side_effect = lambda label, operation, **kwargs: (True, operation())
    monkeypatch.setattr(daemon, "AudioCallGuard", Mock(return_value=guard))
    monkeypatch.setattr(daemon, "_archive_utterance_audio", replay.archive)
    monkeypatch.setattr(daemon, "time", replay)
    monkeypatch.setattr(capture, "time", replay)
    monkeypatch.setattr(state, "time", replay)
    monkeypatch.setattr(daemon, "_open_input_stream", replay.open_input)
    monkeypatch.setattr(replay.frames, "get", replay.next_frame)
    monkeypatch.setattr(daemon, "StampedFrames", lambda: replay.frames)
    monkeypatch.setattr(providers, "direction_ready", lambda direction: True)
    monkeypatch.setattr(providers, "active_stt", lambda: replay.provider)
    monkeypatch.setattr(daemon.warning_log, "WatchedExecutor", Mock(return_value=replay.executor))
