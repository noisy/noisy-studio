"""The running version, in the dialect of the tags, the plugin and the UI."""

import re
from importlib.metadata import PackageNotFoundError, version

_PRERELEASE_WORDS = {"a": "alpha", "b": "beta", "rc": "rc"}


def display_version(metadata_version: str) -> str:
    """Package metadata is PEP 440-normalised ("3.0.0a4"); the tag, the
    plugin manifest and the UI build all say "3.0.0-alpha.4". The badge
    compares strings, so the daemon must speak the same dialect (#100)."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(a|b|rc)(\d+)", metadata_version)
    if not match:
        return metadata_version
    base, word, number = match.groups()
    return f"{base}-{_PRERELEASE_WORDS[word]}.{number}"


try:
    DAEMON_VERSION = display_version(version("noisy-studio"))
except PackageNotFoundError:  # editable installs before metadata exists
    DAEMON_VERSION = "dev"
