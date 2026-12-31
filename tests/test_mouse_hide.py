"""The pointer hidden over the videos once it rests, not over a window that
is over them."""

from types import SimpleNamespace

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QWidget

from gridplayer.player.managers.mouse_hide import MouseHideManager
from gridplayer.settings import Settings


@pytest.fixture
def manager():
    player = QWidget()
    block = SimpleNamespace(is_kept=False)
    block.overlay_control = SimpleNamespace(is_kept_by_pointer=lambda: block.is_kept)
    manager = MouseHideManager(
        context=SimpleNamespace(video_blocks=[block]), parent=player
    )
    manager.player = player
    manager.block = block

    yield manager

    while QApplication.overrideCursor() is not None:
        QApplication.restoreOverrideCursor()


def test_hidden_resting_over_the_videos(manager, mocker):
    mocker.patch.object(QApplication, "topLevelAt", return_value=manager.player)

    manager.hide_cursor()

    assert QApplication.overrideCursor().shape() == Qt.CursorShape.BlankCursor


def test_left_on_show_resting_on_controls_kept_up_for_it(manager, mocker):
    mocker.patch.object(QApplication, "topLevelAt", return_value=manager.player)
    manager.block.is_kept = True

    manager.hide_cursor()

    assert QApplication.overrideCursor() is None
    # looked at again later, should they go meanwhile
    assert manager.mouse_timer.isActive()


def test_left_on_show_resting_over_the_list_window(manager, mocker):
    mocker.patch.object(
        QApplication, "topLevelAt", return_value=QDialog(manager.player)
    )

    manager.hide_cursor()

    assert QApplication.overrideCursor() is None


def test_not_hidden_once_switched_off(manager, mocker):
    # by the timer started before it was
    mocker.patch.object(QApplication, "topLevelAt", return_value=manager.player)
    Settings().set("misc/mouse_hide", False)

    manager.hide_cursor()

    assert QApplication.overrideCursor() is None
