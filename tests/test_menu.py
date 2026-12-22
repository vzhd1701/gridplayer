from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication, QMenu

from gridplayer.params.menu import SECTIONS
from gridplayer.params.static import GridMode, SeekSyncMode
from gridplayer.player.managers.menu import MenuManager
from tests.conftest import app_of


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def _submenu_names(items):
    return [item[0] for item in items if isinstance(item, tuple)]


def test_empty_window_menu_has_playlist_session_settings():
    manager = MenuManager(
        context=SimpleNamespace(video_blocks=[]),
        app=app_of(active_block={"block": None}),
        parent=None,
    )
    names = _submenu_names(manager._menu_sections())
    assert names == ["Sync", "Grid", "Playlist Settings", "Add", "Recently Closed"]
    assert "[ALL]" not in names
    assert "Snapshots" not in names


def test_videos_menu_puts_all_videos_above_playlist():
    manager = MenuManager(
        context=SimpleNamespace(video_blocks=[object()]),
        app=app_of(active_block={"block": None}),
        parent=None,
    )
    names = _submenu_names(manager._menu_sections())
    assert names == [
        "[ALL]",
        "Snapshots",
        "Sync",
        "Grid",
        "Playlist Settings",
        "Add",
        "Recently Closed",
    ]


def test_playlist_section_is_not_duplicated_in_video_all():
    video_all_names = _submenu_names(SECTIONS["video_all"])
    playlist_names = _submenu_names(SECTIONS["playlist"])
    assert video_all_names == ["[ALL]", "Snapshots"]
    assert playlist_names == ["Sync", "Grid", "Playlist Settings"]
    assert not set(video_all_names) & set(playlist_names)


@pytest.mark.parametrize("is_any_closed", [False, True])
def test_recently_closed_is_grayed_out_with_nothing_closed(is_any_closed):
    commands = SimpleNamespace(
        resolve=lambda name: {"closed_videos.has_any": lambda: is_any_closed}[name]
    )
    manager = MenuManager(
        context=SimpleNamespace(video_blocks=[], commands=commands),
        app=app_of(active_block={"block": None}),
        parent=None,
    )
    menu = QMenu()

    manager._add_submenu(("Recently Closed",), menu)

    assert menu.actions()[-1].isEnabled() == is_any_closed


@pytest.mark.parametrize("is_fixed", [False, True])
def test_fixed_grid_is_ticked_as_the_grid_mode_it_is(is_fixed):
    commands = SimpleNamespace(
        resolve=lambda command: {("grid.is_mode", GridMode.FIXED): lambda: is_fixed}[
            command
        ]
    )
    manager = MenuManager(
        context=SimpleNamespace(video_blocks=[], commands=commands),
        app=app_of(active_block={"block": None}),
        parent=None,
    )
    menu = QMenu()

    manager._add_submenu(("Fixed Grid",), menu)

    fixed = menu.actions()[-1]
    assert fixed.isCheckable()
    assert fixed.isChecked() == is_fixed
    assert not fixed.icon().isNull()


@pytest.mark.parametrize(
    ("mode", "is_enabled"),
    [
        (SeekSyncMode.DISABLED, False),
        (SeekSyncMode.PERCENT, False),
        (SeekSyncMode.TIMECODE, True),
    ],
)
def test_sync_offset_grayed_out_unless_seeks_go_by_the_time(mode, is_enabled):
    commands = SimpleNamespace(
        resolve=lambda command: {
            ("video_blocks.is_seek_sync", SeekSyncMode.TIMECODE): lambda: (
                mode == SeekSyncMode.TIMECODE
            )
        }[command]
    )
    manager = MenuManager(
        context=SimpleNamespace(video_blocks=[], commands=commands),
        app=app_of(active_block={"block": None}),
        parent=None,
    )
    menu = QMenu()

    manager._add_submenu(("Offset",), menu)

    assert menu.actions()[-1].isEnabled() == is_enabled
