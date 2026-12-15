"""#41: a microphone that fails to open must not overwrite the user's pick."""

from __future__ import annotations

from types import SimpleNamespace

from noisy_studio.listener import daemon
from noisy_studio.listener.state import ListenerState
from noisy_studio.listener.vad import VadConfig


class _Stream:
    def __init__(self, **kw):
        self.kw = kw
        self.started = False

    def start(self):
        self.started = True


def _fake_input_stream(fail_for: set[str | None]):
    def factory(**kw):
        device = kw.get("device")
        if device in fail_for:
            raise daemon.sd.PortAudioError(f"cannot open {device!r}")
        return _Stream(**kw)
    return factory


def _open(state):
    """One open as the capture loop makes it: the device opens, then the state names it."""
    opened = daemon._open_input_stream(state, VadConfig(), lambda *a: None, state.input_device)
    current = opened if opened.stream is not None else None
    daemon._use_input(state, daemon.MicrophoneHistory(state), current)
    return opened.stream, opened.device


def test_failed_pick_falls_back_for_now_but_keeps_the_preference(monkeypatch):
    state = ListenerState()
    state.set_input_device("Jabra Link 380")
    monkeypatch.setattr(daemon.sd, "InputStream", _fake_input_stream({"Jabra Link 380"}))
    stream, opened = _open(state)
    assert isinstance(stream, _Stream) and stream.started
    assert opened == ""                                   # system default for now
    assert state.input_device == "Jabra Link 380"          # the pick survives
    assert state.active_input_device == ""
    rows = [u["text"] for u in state.utterances() if u["role"] == "system"]
    assert rows == ["MIC → system default (waiting for 'Jabra Link 380')"]


def test_every_open_logs_how_long_it_took_whether_it_worked_or_not(monkeypatch, capsys):
    now = [0.0]

    class SlowStream(_Stream):
        def start(self):
            now[0] += 8.2
            if self.kw.get("device"):
                raise daemon.sd.PortAudioError("Internal PortAudio error")

        def close(self):
            pass

    monkeypatch.setattr(daemon, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(daemon.sd, "InputStream", SlowStream)

    daemon._open_selected_input_stream(ListenerState(), VadConfig(), lambda *a: None, wanted="Headset")

    failed, opened = capsys.readouterr().out.splitlines()
    assert "[mic] cannot open 'Headset' after 8.2 s: Internal PortAudio error" in failed
    assert opened.endswith("[mic] listening on system default — opened after 8.2 s")


def test_pick_opens_when_available(monkeypatch):
    state = ListenerState()
    state.set_input_device("Jabra Link 380")
    monkeypatch.setattr(daemon.sd, "InputStream", _fake_input_stream(set()))
    _stream, opened = _open(state)
    assert opened == "Jabra Link 380"
    assert state.active_input_device == "Jabra Link 380"


def test_no_hardware_waits_for_native_microphone_without_browser_fallback(monkeypatch):
    state = ListenerState()  # pick = system default
    monkeypatch.setattr(daemon.sd, "InputStream", _fake_input_stream({None}))
    stream, opened = _open(state)
    assert stream is None and opened == ""
    assert state.input_device == ""                        # preference untouched
    assert state.active_input_device == ""
