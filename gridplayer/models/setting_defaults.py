"""What a model's field is at until it is given a value: what the settings have.

The settings are a layer above the models and import some of them. So they say
how they are read as they are imported, and nothing here imports them.
"""

from collections.abc import Callable
from typing import Any

from pydantic import Field

from gridplayer.models.videos_read_with import defaults_read_with

_Read = Callable[[str], Any]


def _not_there(setting_name: str) -> Any:
    raise RuntimeError(f"{setting_name}: asked for before the settings are imported")


class _Settings:
    """How they are read: as the viewer has them, and as they are in effect,
    the open playlist's own values first."""

    stored: _Read = staticmethod(_not_there)
    # as stored till there can be a playlist open
    in_effect: _Read | None = None


def read_stored_by(read: _Read) -> None:
    _Settings.stored = staticmethod(read)


def read_in_effect_by(read: _Read) -> None:
    _Settings.in_effect = staticmethod(read)


def stored(setting_name: str) -> Any:
    """A setting whatever the playlist open has of its own."""

    return _Settings.stored(setting_name)


def video_default(setting_name: str) -> Any:
    """What a new video has a setting at: one of a playlist being read, as
    that playlist has it."""

    read = defaults_read_with()
    if read is None:
        return (_Settings.in_effect or _Settings.stored)(setting_name)
    if setting_name in read:
        return read[setting_name]
    return stored(setting_name)


def default_field(setting_name: str) -> Any:
    return Field(default_factory=lambda: stored(setting_name))


def session_field(setting_name: str, validate: bool = False) -> Any:
    return Field(
        default_factory=lambda: video_default(setting_name),
        validate_default=validate,
    )
