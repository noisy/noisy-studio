"""Canonical V3 config location; upgrades explicitly copy their existing data.

No automatic move or merge: production and development must stay isolated.
"""
import os
from pathlib import Path

CONFIG_DIR_ENV_VAR = "NOISY_STUDIO_CONFIG_DIR"
INSTALLED_APP_CONFIG_DIR = Path.home() / ".config" / "noisy-studio"
CONFIG_DIR = Path(os.environ.get(CONFIG_DIR_ENV_VAR) or INSTALLED_APP_CONFIG_DIR).expanduser()

# Present in a checkout, absent from the packaged app and from an installed wheel.
_CHECKOUT_MARKER = Path(__file__).resolve().parents[2] / "pyproject.toml"


def belongs_to_installed_app(path: Path) -> bool:
    """True when code run from a checkout is about to write into the installed
    app's folder only because nobody named another one. A test or a one-off
    script that forgot NOISY_STUDIO_CONFIG_DIR twice replaced a user's real
    settings with defaults this way. Naming the folder is taken as intent."""
    return (
        not os.environ.get(CONFIG_DIR_ENV_VAR)
        and _CHECKOUT_MARKER.is_file()
        and path.is_relative_to(INSTALLED_APP_CONFIG_DIR)
    )
