from collections.abc import Callable, Iterable
from types import MappingProxyType

from gridplayer.params.settings_fields.advanced import ADVANCED_FIELDS
from gridplayer.params.settings_fields.general import GENERAL_FIELDS
from gridplayer.params.settings_fields.kinds import Applies, SettingField
from gridplayer.params.settings_fields.playlist import PLAYLIST_FIELDS
from gridplayer.params.settings_fields.streaming import (
    SPONSORBLOCK_FIELDS,
    STREAMING_FIELDS,
)
from gridplayer.params.settings_fields.video import VIDEO_FIELDS

ALL_FIELDS: tuple[SettingField, ...] = (
    *GENERAL_FIELDS,
    *PLAYLIST_FIELDS,
    *VIDEO_FIELDS,
    *STREAMING_FIELDS,
    *SPONSORBLOCK_FIELDS,
    *ADVANCED_FIELDS,
)

_fields: dict[str, SettingField] = {spec.settings_key: spec for spec in ALL_FIELDS}

# every setting the settings dialogs edit, by its key, those registered too
FIELDS: MappingProxyType[str, SettingField] = MappingProxyType(_fields)


def register(fields: Iterable[SettingField]) -> Callable[[], None]:
    """More of them, a plugin's."""

    added = {spec.settings_key: spec for spec in fields}

    taken = _fields.keys() & added.keys()
    if taken:
        raise ValueError(f"There is a field for {sorted(taken)} already")

    _fields.update(added)

    def undo():
        for key in added:
            del _fields[key]

    return undo


def settings_applied(when: Applies) -> frozenset[str]:
    """The settings a change of which takes effect then."""

    return frozenset(key for key, spec in FIELDS.items() if spec.applies is when)
