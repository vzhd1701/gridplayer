"""Auto Reload for all videos: what its window is answered with."""

from unittest.mock import MagicMock

import pytest

from gridplayer.player.managers.video_blocks import VideoBlocksManager
from tests.support.blocks import stand_in_dialogs


def _answered(minutes):
    manager = MagicMock()
    manager._ctx.dialogs = stand_in_dialogs(ask_auto_reload=minutes)

    VideoBlocksManager.cmd_set_auto_reload_timer(manager)

    return manager


def test_cancel_leaves_every_video_s_timer():
    """Taken for "Disabled", what the window starts at, it turned them off."""

    _answered(None)._to_each.assert_not_called()


@pytest.mark.parametrize("minutes", [0, 7])
def test_the_minutes_chosen_are_every_video_s(minutes):
    _answered(minutes)._to_each.assert_called_once_with(
        "stream.set_reload_timer", minutes
    )
