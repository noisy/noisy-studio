import json

import pytest

from noisy_studio import config_dir
from noisy_studio.listener import settings
from noisy_studio.listener.state import ListenerState


@pytest.fixture
def installed_app(tmp_path, monkeypatch):
    """A stand-in for the installed app's folder, with settings in it, and
    nobody having named a folder. Never the real one."""
    monkeypatch.setattr(config_dir, "INSTALLED_APP_CONFIG_DIR", tmp_path / "noisy-studio")
    monkeypatch.delenv(config_dir.CONFIG_DIR_ENV_VAR)
    path = tmp_path / "noisy-studio" / "settings.json"
    path.parent.mkdir()
    path.write_text('{"language": "pl"}')
    return path


def test_a_checkout_cannot_replace_the_installed_apps_settings(installed_app):
    with pytest.raises(PermissionError, match="NOISY_STUDIO_CONFIG_DIR"):
        settings.save(ListenerState(), installed_app)

    assert installed_app.read_text() == '{"language": "pl"}'


def test_a_folder_named_on_purpose_is_written(installed_app, monkeypatch):
    monkeypatch.setenv(config_dir.CONFIG_DIR_ENV_VAR, str(installed_app.parent))

    settings.save(ListenerState(), installed_app)

    assert json.loads(installed_app.read_text())["detection_mode"]


def test_the_packaged_app_writes_its_own_folder(installed_app, monkeypatch, tmp_path):
    monkeypatch.setattr(config_dir, "_CHECKOUT_MARKER", tmp_path / "no pyproject here")

    settings.save(ListenerState(), installed_app)

    assert json.loads(installed_app.read_text())["detection_mode"]
