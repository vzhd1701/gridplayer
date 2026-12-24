"""Where a model's fields take their defaults from."""

import subprocess
import sys

import pytest

from gridplayer.models import setting_defaults
from gridplayer.models.videos_read_with import videos_read_with

KEY = "video_defaults/volume"


@pytest.fixture
def readers(monkeypatch):
    """Nothing says how the settings are read yet."""

    monkeypatch.setattr(
        setting_defaults._Settings, "stored", staticmethod(setting_defaults._not_there)
    )
    monkeypatch.setattr(setting_defaults._Settings, "in_effect", None)


@pytest.mark.usefixtures("readers")
class TestWhereADefaultIsReadFrom:
    def test_before_the_settings_are_there_it_says_so(self):
        with pytest.raises(RuntimeError, match=KEY):
            setting_defaults.video_default(KEY)

    def test_as_stored_with_no_playlists_yet(self):
        setting_defaults.read_stored_by({KEY: 0.5}.get)

        assert setting_defaults.video_default(KEY) == 0.5

    def test_the_open_playlists_own_first(self):
        setting_defaults.read_stored_by({KEY: 0.5}.get)
        setting_defaults.read_in_effect_by({KEY: 0.7}.get)

        assert setting_defaults.video_default(KEY) == 0.7
        assert setting_defaults.stored(KEY) == 0.5

    def test_one_being_read_goes_by_its_own_not_the_open_ones(self):
        setting_defaults.read_stored_by({KEY: 0.5}.get)
        setting_defaults.read_in_effect_by({KEY: 0.7}.get)

        with videos_read_with({}):
            assert setting_defaults.video_default(KEY) == 0.5
        with videos_read_with({KEY: 0.9}):
            assert setting_defaults.video_default(KEY) == 0.9


def test_the_settings_say_how_they_are_read_as_they_are_imported():
    """In a process of its own: here they are imported long since."""

    code = (
        "import gridplayer.settings\n"
        "from gridplayer.models import setting_defaults\n"
        f"print(setting_defaults.stored({KEY!r}))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
