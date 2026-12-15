"""Entry point for the frozen daemon.

A console_script cannot be frozen - PyInstaller needs a real module to
start from. `python -m noisy_studio.listener` works the same way, so this
serves both the frozen binary and anyone who prefers it to the script.
"""

import sys


def check_local_engine() -> int:
    """Prove the offline speech engine travels with this build (#94).

    PyInstaller bundles only what is installed, and the local provider
    imports its engines lazily, so a build made without `--extra local`
    starts fine and fails only when someone picks the offline engine. The
    release job runs this against the frozen binary instead. The imports are
    written out, not looked up by name, so PyInstaller's analysis sees them;
    any exception counts, because a missing native library raises OSError,
    not ImportError.
    """
    problems = []
    try:
        import faster_whisper  # noqa: F401
    except Exception as error:
        problems.append(f"faster_whisper ({type(error).__name__}: {error})")
    try:
        import kokoro_onnx  # noqa: F401
    except Exception as error:
        problems.append(f"kokoro_onnx ({type(error).__name__}: {error})")
    if problems:
        print("The offline engine is not in this build: " + "; ".join(problems), file=sys.stderr)
        return 1
    print("The offline engine is in this build: faster_whisper, kokoro_onnx.")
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
