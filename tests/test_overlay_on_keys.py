"""A key that acts on the active video shows its overlay (#183)."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtWidgets import QApplication

from gridplayer.params.actions import ACTIONS
from gridplayer.player.managers.actions import ActionsManager, acts_on_active
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.playlist_settings import PlaylistSettings
from tests.support.managers import app_of


@pytest.fixture
def manager(monkeypatch):
    # the player's window in front
    monkeypatch.setattr(QApplication, "activeWindow", lambda: object())

    manager = Mock()
    manager._invoking = False
    manager._ctx = SimpleNamespace()
    manager._app = app_of(active_block={"block": object(), "cmd_active": Mock()})
    return manager


def _run(manager, *, is_on_active):
    command = Mock()
    action = SimpleNamespace(is_enabled=True)

    ActionsManager._run_action(manager, action, command, is_on_active=is_on_active)

    command.assert_called_once_with()


def test_a_key_on_the_active_video_shows_its_overlay(manager):
    _run(manager, is_on_active=True)

    manager._app.active_block.cmd_active.assert_called_once_with("overlay_control.show")


def test_it_is_told_by_the_command_the_active_block_manager_gives():
    """Named otherwise there, the overlay would stop coming up, with no
    error."""

    does = ActiveBlockManager.does.fget(Mock())

    assert f"{ActiveBlockManager.name}.do" == "active_block.do"
    assert "do" in does
    assert acts_on_active(ACTIONS["playback.play_pause"]["func"])
    assert not acts_on_active(ACTIONS["audio.mute.all"]["func"])
    assert not acts_on_active(ACTIONS["grid.undo"]["func"])


def test_a_key_on_all_videos_leaves_the_overlays_alone(manager):
    _run(manager, is_on_active=False)

    manager._app.active_block.cmd_active.assert_not_called()


def test_not_when_turned_off(manager):
    PlaylistSettings().set("playlist/overlay_on_keys", False)

    _run(manager, is_on_active=True)

    manager._app.active_block.cmd_active.assert_not_called()


def test_not_with_another_app_in_front(manager, monkeypatch):
    # a media key from the system, the window behind another, minimized or
    # in the tray
    monkeypatch.setattr(QApplication, "activeWindow", lambda: None)

    _run(manager, is_on_active=True)

    manager._app.active_block.cmd_active.assert_not_called()


def test_a_disabled_action_shows_nothing(manager):
    command = Mock()

    ActionsManager._run_action(
        manager, SimpleNamespace(is_enabled=False), command, is_on_active=True
    )

    command.assert_not_called()
    manager._app.active_block.cmd_active.assert_not_called()


def test_not_on_another_video_left_once_the_key_closed_its_own(manager):
    other = object()

    def close():
        manager._app.active_block.block = other

    ActionsManager._run_action(
        manager, SimpleNamespace(is_enabled=True), close, is_on_active=True
    )

    manager._app.active_block.cmd_active.assert_not_called()
