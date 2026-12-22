"""Auto Reload for all videos: what its window is answered with."""

from unittest.mock import MagicMock, patch

import pytest

from gridplayer.player.managers.video_blocks import VideoBlocksManager


@pytest.fixture
def manager():
    manager = MagicMock()
    manager.parent = lambda: None
    return manager


def _answer(manager, accepted, minutes=0):
    where = "gridplayer.player.managers.video_blocks.QCustomSpinboxInput"

    def answered(dialog):
        dialog.spinbox.setValue(minutes)
        return accepted

    with patch(f"{where}.exec", answered):
        VideoBlocksManager.cmd_set_auto_reload_timer(manager)


def test_cancel_leaves_every_video_s_timer(manager):
    """Taken for "Disabled", what the window starts at, it turned them off."""

    _answer(manager, accepted=False)

    manager._to_each.assert_not_called()


@pytest.mark.parametrize("minutes", [0, 7])
def test_the_minutes_chosen_are_every_video_s(manager, minutes):
    _answer(manager, accepted=True, minutes=minutes)

    manager._to_each.assert_called_once_with("stream.set_reload_timer", minutes)
