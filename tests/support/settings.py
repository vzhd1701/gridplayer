"""What a test did to the settings, those of its own (see conftest.py)."""

from gridplayer.settings import Settings


def settings_set() -> dict:
    """All that was set in them, by name: nothing is as a test starts."""

    settings = Settings()

    return {name: settings.get(name) for name in settings.settings.allKeys()}
