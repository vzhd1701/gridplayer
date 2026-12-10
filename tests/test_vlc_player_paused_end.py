"""A paused video loaded near its end: VLC 3 never says it has buffered
after a seek made paused with less than its file-caching left, and the load
waited for it until it gave up (see FILE_CACHING_MS)."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.vlc_player import player_base
from gridplayer.vlc_player.player_base import FILE_CACHING_MS, VlcPlayerBase

LENGTH_MS = 20_000


def _player(is_paused: bool):
    waiter = MagicMock()
    waiter.waiting_for.return_value = nullcontext()

    player = SimpleNamespace(
        media_input=SimpleNamespace(is_live=False),
        media=SimpleNamespace(length=LENGTH_MS, is_audio_only=False),
        init_time_left=120,
        _is_paused=is_paused,
        _media_player=MagicMock(),
        _event_waiter=waiter,
    )
    player._is_paused_at_the_end = lambda seek_ms: VlcPlayerBase._is_paused_at_the_end(
        player, seek_ms
    )
    return player


@pytest.fixture(autouse=True)
def _not_macos(monkeypatch):
    monkeypatch.setattr(player_base.env, "IS_MACOS", False)


@pytest.mark.parametrize("left_ms", [FILE_CACHING_MS - 1, 250, 1])
def test_paused_at_the_end_it_waits_for_no_buffering(left_ms):
    player = _player(is_paused=True)

    VlcPlayerBase._set_time_initial(player, LENGTH_MS - left_ms)

    player._media_player.set_time.assert_called_once_with(LENGTH_MS - left_ms)
    player._event_waiter.waiting_for.assert_not_called()


@pytest.mark.parametrize(
    ("is_paused", "left_ms"),
    [
        # paused with the whole cache left before the end
        (True, FILE_CACHING_MS),
        (True, 10_000),
        # playing, it reaches the end and says so
        (False, 250),
    ],
)
def test_elsewhere_it_waits_for_its_buffering(is_paused, left_ms):
    player = _player(is_paused=is_paused)

    VlcPlayerBase._set_time_initial(player, LENGTH_MS - left_ms)

    player._event_waiter.waiting_for.assert_called_once_with("buffering", 120)
    player._media_player.set_time.assert_called_once_with(LENGTH_MS - left_ms)
