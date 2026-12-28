"""Seek sync: a seek of one cell sends the others there, and only the others
(#164). The one sought is already on its way: seeking it again doubled what a
quick drag of its bar asked of it, and VLC came out of it too late to play on
together with the rest."""

from functools import partial
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from gridplayer.params.static import SeekSyncMode
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.playlist_settings import PlaylistSettings
from tests.support.managers import nothing_synced


@pytest.fixture
def cells():
    leader = MagicMock()
    leader.is_live = False
    others = [MagicMock(), MagicMock()]
    manager = SimpleNamespace(
        _ctx=SimpleNamespace(video_blocks=[others[0], leader, others[1]]),
        **nothing_synced(),
    )
    manager.seek_others_timecode = partial(
        VideoBlocksManager.seek_others_timecode, manager
    )
    # 2 s into its file, the moment the others have at 0
    leader.sync.shared_time.side_effect = lambda time_ms: time_ms - 2000

    return manager, leader, others


def test_by_timecode_the_others_go_there(cells):
    manager, leader, others = cells
    PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.TIMECODE)

    VideoBlocksManager.seek_sync_timecode(manager, leader, 5200)

    # the moment the leader is at, each placing it by its own offset
    for vb in others:
        vb.sync.go_to.assert_called_once_with(3200)
    assert not leader.seek.to.called
    assert not leader.sync.go_to.called


def test_by_percent_the_others_go_there(cells):
    manager, leader, others = cells
    PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)

    VideoBlocksManager.seek_sync_percent(manager, leader, 0.25)

    for vb in others:
        vb.seek.to_percent.assert_called_once_with(0.25)
    assert not leader.method_calls


@pytest.mark.parametrize(
    ("mode", "sync", "arg"),
    [
        (SeekSyncMode.DISABLED, "seek_sync_timecode", 5200),
        (SeekSyncMode.DISABLED, "seek_sync_percent", 0.25),
        (SeekSyncMode.PERCENT, "seek_sync_timecode", 5200),
        (SeekSyncMode.TIMECODE, "seek_sync_percent", 0.25),
    ],
)
def test_none_go_where_seeks_are_not_synced_that_way(cells, mode, sync, arg):
    manager, leader, others = cells
    PlaylistSettings().set("playlist/seek_sync_mode", mode)

    getattr(VideoBlocksManager, sync)(manager, leader, arg)

    for vb in [leader, *others]:
        assert not vb.seek.to.called
        assert not vb.seek.to_percent.called
        assert not vb.sync.go_to.called
