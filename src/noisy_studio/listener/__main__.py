"""Entry point for the frozen daemon.

A console_script cannot be frozen - PyInstaller needs a real module to
start from. `python -m noisy_studio.listener` works the same way, so this
serves both the frozen binary and anyone who prefers it to the script.
"""

import sys


def _whisper_files() -> None:
    """faster-whisper and the VAD model it reads next to its own code (the
    local STT runs with vad_filter=True)."""
    from faster_whisper.vad import get_vad_model

    get_vad_model()


def _kokoro_files() -> None:
    """kokoro-onnx (it reads config.json on import) and the espeak-ng library
    and data its tokenizer loads from espeakng_loader's folder."""
    from pathlib import Path

    import espeakng_loader
    import kokoro_onnx  # noqa: F401

    espeakng_loader.get_data_path()  # raises when espeak-ng-data is missing
    if not Path(espeakng_loader.get_library_path()).is_file():
        raise FileNotFoundError("libespeak-ng is missing")


# Written out as imports, not looked up by name, so PyInstaller's analysis
# sees every module the check needs.
LOCAL_ENGINE_PROBES = {"faster_whisper": _whisper_files, "kokoro_onnx": _kokoro_files}


def check_local_engine() -> int:
    """Prove the offline speech engine travels with this build (#94).

    PyInstaller bundles only what is installed and copies no data files
    unless told, while the local provider loads its engines lazily - so a
    broken build starts fine and fails only when someone picks the offline
    engine. The release job runs this against the frozen binary instead.
    Any exception counts: a missing native library raises OSError and a
    missing data file FileNotFoundError, not ImportError.
    """
    problems = []
    for name, probe in LOCAL_ENGINE_PROBES.items():
        try:
            probe()
        except Exception as error:
            problems.append(f"{name} ({type(error).__name__}: {error})")
    if problems:
        print("The offline engine is not in this build: " + "; ".join(problems), file=sys.stderr)
        return 1
    print("The offline engine is in this build: " + ", ".join(LOCAL_ENGINE_PROBES) + ".")
    return 0


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--integration":
        from noisy_studio.integration import run

        run(sys.argv[2])
        return
    if sys.argv[1:] == ["--check-local-engine"]:
        sys.exit(check_local_engine())
    from noisy_studio.listener.daemon import main as run_daemon

    run_daemon()

if __name__ == "__main__":
    main()
