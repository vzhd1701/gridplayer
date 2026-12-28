"""The sums and the bookkeeping of the mpv driver, with no libmpv. How it plays
is in tests/real_app/scenarios/mpv_basics.py."""

import pytest

from gridplayer.mpv_player import abilities
from gridplayer.mpv_player import player as player_module
from gridplayer.mpv_player.player import (
    _REFUSED_MODES,
    _ROOM_FILTER_BROKE,
    _AudioDevices,
)


@pytest.fixture(autouse=True)
def _built_in_scripts_read(monkeypatch):
    """As if read already: reading makes an mpv of its own."""

    scripts = player_module._BuiltInScripts()
    scripts._options = {}
    monkeypatch.setattr(player_module, "_BUILT_IN_SCRIPTS_OFF", scripts)


@pytest.fixture(autouse=True)
def _abilities_known(monkeypatch):
    """As if asked already, with nothing said: asking makes an mpv of its own."""

    monkeypatch.setattr(
        abilities, "_known", abilities.Abilities(frozenset(), frozenset())
    )


@pytest.fixture(autouse=True)
def _no_refused_modes():
    _REFUSED_MODES.clear()

    yield

    _REFUSED_MODES.clear()


@pytest.fixture(autouse=True)
def audio_devices(monkeypatch):
    devices = _AudioDevices()
    monkeypatch.setattr(player_module, "_AUDIO_DEVICES", devices)
    _ROOM_FILTER_BROKE.clear()

    yield devices

    _ROOM_FILTER_BROKE.clear()
