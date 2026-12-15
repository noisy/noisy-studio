import os
from pathlib import Path

from noisy_studio.config_dir import CONFIG_DIR


def test_tests_never_touch_a_real_config_folder():
    real = {Path.home() / ".config" / "noisy-studio", Path.home() / ".config" / "noisy-studio-dev"}

    assert CONFIG_DIR.resolve() not in {path.resolve() for path in real}


def test_hook_logs_go_to_the_throwaway_folder_too():
    # 2026-12-15: hooks started without it had left ~460 log files in
    # ~/Library/Logs/Noisy Studio, one per test daemon's random port.
    assert Path(os.environ["NOISY_STUDIO_HOOK_LOG"]).parent == CONFIG_DIR
