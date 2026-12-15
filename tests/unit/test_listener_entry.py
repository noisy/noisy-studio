import sys

import pytest

from noisy_studio.listener import __main__ as entry


def _passes() -> None:
    pass


def _missing_data() -> None:
    raise FileNotFoundError("config.json")


@pytest.fixture
def probes(monkeypatch):
    """Replace the real engine probes: each one passes or raises."""

    def install(**outcomes) -> None:
        monkeypatch.setattr(entry, "LOCAL_ENGINE_PROBES", outcomes)

    return install


def test_the_check_passes_when_every_engine_probe_passes(probes):
    probes(faster_whisper=_passes, kokoro_onnx=_passes)

    assert entry.check_local_engine() == 0


def test_the_check_names_every_failed_engine_with_its_error(probes, capsys):
    probes(faster_whisper=_missing_data, kokoro_onnx=_missing_data)

    result = entry.check_local_engine()
    error = capsys.readouterr().err

    assert (result, error.count("FileNotFoundError: config.json"), "faster_whisper (" in error) == (1, 2, True)


def test_the_frozen_binary_exits_with_the_check_result(probes, monkeypatch):
    probes(faster_whisper=_passes, kokoro_onnx=_missing_data)
    monkeypatch.setattr(sys, "argv", ["noisy-studio-daemon", "--check-local-engine"])

    with pytest.raises(SystemExit) as exited:
        entry.main()

    assert exited.value.code == 1


def test_the_real_probes_fail_without_the_local_extra():
    """The dev venv has no `--extra local`, so the real probes must report
    both engines missing rather than pass by accident."""
    if any(_importable(name) for name in ("faster_whisper", "kokoro_onnx")):
        pytest.skip("the local extra is installed here")

    assert entry.check_local_engine() == 1


def _importable(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None
