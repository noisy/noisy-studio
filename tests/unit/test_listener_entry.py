import sys
import types

import pytest

from noisy_studio.listener import __main__ as entry


@pytest.fixture
def engines(monkeypatch):
    """Make each offline engine importable (a stub module) or missing."""

    def install(**importable: bool) -> None:
        for name, ok in importable.items():
            monkeypatch.setitem(sys.modules, name, types.ModuleType(name) if ok else None)

    return install


def test_the_check_passes_when_both_offline_engines_import(engines):
    engines(faster_whisper=True, kokoro_onnx=True)

    assert entry.check_local_engine() == 0


def test_the_check_names_every_missing_offline_engine(engines, capsys):
    engines(faster_whisper=False, kokoro_onnx=False)

    result = entry.check_local_engine()
    error = capsys.readouterr().err

    assert (result, "faster_whisper (" in error, "kokoro_onnx (" in error) == (1, True, True)


def test_the_frozen_binary_exits_with_the_check_result(engines, monkeypatch):
    engines(faster_whisper=True, kokoro_onnx=False)
    monkeypatch.setattr(sys, "argv", ["noisy-studio-daemon", "--check-local-engine"])

    with pytest.raises(SystemExit) as exited:
        entry.main()

    assert exited.value.code == 1
