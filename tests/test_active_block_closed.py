from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.player.managers.active_block import ActiveBlockManager
from tests.conftest import app_of, video_shown_alone


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def _manager(mocker, active):
    # it says a VideoBlock, which these stand-ins aren't
    mocker.patch.object(ActiveBlockManager, "active_block_change")
    manager = ActiveBlockManager(context=SimpleNamespace())
    manager._ctx.active_block = active
    manager._ctx.video_blocks = []
    manager._ctx.is_single_mode = False
    manager._app = app_of(
        single_mode={"video_shown_alone": lambda: video_shown_alone(manager._ctx)}
    )
    return manager


def test_a_video_closed_is_active_no_more(mocker):
    # a reload from the video's menu, a driver changed in Settings: its block
    # is to be deleted, and setting it inactive then fails
    closed = MagicMock()
    manager = _manager(mocker, closed)

    manager.forget_closed([MagicMock(), closed])

    assert manager._ctx.active_block is None
    manager.active_block_change.emit.assert_called_once_with(None)


def test_the_active_video_stays_when_others_close(mocker):
    block = MagicMock()
    manager = _manager(mocker, block)

    manager.forget_closed([MagicMock()])

    assert manager._ctx.active_block is block
    manager.active_block_change.emit.assert_not_called()


class TestOneVideoInSight:
    """With the pointer on no video, the keys reach the one video in sight."""

    def _manager(self, mocker, blocks, single_mode_video=None):
        manager = _manager(mocker, None)
        manager._ctx.video_blocks = blocks
        manager._ctx.is_single_mode = single_mode_video is not None
        manager._app.single_mode.video_shown_alone = lambda: video_shown_alone(
            manager._ctx, big=lambda: single_mode_video
        )
        return manager

    def test_the_only_one_open(self, mocker):
        only = MagicMock()
        manager = self._manager(mocker, [only])

        manager.update_active_reset()

        assert manager._ctx.active_block is only
        # not marked so: the pointer is not on it
        assert only.is_active is False

    def test_none_of_several(self, mocker):
        manager = self._manager(mocker, [MagicMock(), MagicMock()])

        manager.update_active_reset()

        assert manager._ctx.active_block is None

    def test_the_one_shown_big(self, mocker):
        big = MagicMock()
        manager = self._manager(mocker, [MagicMock(), big], single_mode_video=big)

        manager.update_active_reset()

        assert manager._ctx.active_block is big

    def test_its_overlay_stays_down_with_the_pointer_off_it(self, mocker):
        only = MagicMock()
        manager = self._manager(mocker, [only])
        mocker.patch.object(manager, "get_video_block_under_mouse", return_value=None)
        manager.cmd_active = MagicMock()

        manager.update_active_under_mouse()

        assert manager._ctx.active_block is only
        manager.cmd_active.assert_not_called()

    def test_the_one_left_when_the_active_one_closes(self, mocker):
        closed, left = MagicMock(), MagicMock()
        manager = self._manager(mocker, [left])
        manager._ctx.active_block = closed

        manager.forget_closed([closed])

        assert manager._ctx.active_block is left
        manager.active_block_change.emit.assert_called_once_with(left)

    def test_not_one_that_closed_too(self, mocker):
        closed = MagicMock()
        # still listed as it is told it closed
        manager = self._manager(mocker, [closed])
        manager._ctx.active_block = closed

        manager.forget_closed([closed])

        assert manager._ctx.active_block is None
