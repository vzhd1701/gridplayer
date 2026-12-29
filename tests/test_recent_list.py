"""The recent videos and playlists: what is kept, and the menus of them."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gridplayer.models.video import Video
from gridplayer.player.managers.recent_list import RecentListManager, elide_uri
from tests.support.managers import app_of
from tests.support.menus import titles_of

A, B, C = (f"http://example.com/{name}.mp4" for name in "abc")


@pytest.fixture
def manager(settings):
    settings.set("player/recent_list_enabled", True)

    app = app_of(add_videos={"add_media": Mock()})
    manager = RecentListManager(context=SimpleNamespace(), app=app)
    manager.errors, manager.opened = [], []
    manager.error.connect(manager.errors.append)
    manager.playlist_opened.connect(manager.opened.append)

    return manager


def test_the_last_added_come_first_each_once(manager):
    manager.add_recent_uris([A, B])
    manager.add_recent_videos([Video(uri=C), Video(uri=A)])

    menu = manager.menu_generator_recent_videos()

    assert titles_of(menu) == [C, A, B, "---", "Clear List"]
    assert menu[0]["func"] == ("recent_list.add_video", C)
    assert menu[-1]["func"] == "recent_list.clear_videos"


def test_no_more_kept_than_the_setting_says(manager, settings):
    settings.set("player/recent_list_max_size", 2)

    manager.add_recent_uris([A, B, C])

    assert list(settings.get("recent_list_videos")) == [A, B]


def test_fewer_shown_once_the_setting_is_lowered(manager, settings):
    # a short path: one of over 100 characters is shown by its name alone
    folder = Path("/lists")
    manager.add_recent_uris([A, B, C])
    for name in "abc":
        manager.add_recent_playlist(folder / name)

    settings.set("player/recent_list_max_size", 1)

    assert titles_of(manager.menu_generator_recent_videos()) == [A, "---", "Clear List"]
    assert titles_of(manager.menu_generator_recent_playlists()) == [
        str(folder / "c"),
        "---",
        "Clear List",
    ]
    assert len(settings.get("recent_list_videos")) == 1
    assert len(settings.get("recent_list_playlists")) == 1


def test_nothing_kept_while_it_is_off(manager, settings, tmp_path):
    settings.set("player/recent_list_enabled", False)

    manager.add_recent_uris([A])
    manager.add_recent_playlist(tmp_path / "a.gpls")

    assert not manager.is_any_recent_videos()
    assert not manager.is_any_recent_playlists()
    assert manager.menu_generator_recent_videos() == []
    assert manager.menu_generator_recent_playlists() == []


@pytest.mark.parametrize("is_enabled", [True, False])
def test_turned_off_it_is_emptied(manager, settings, tmp_path, is_enabled):
    manager.add_recent_uris([A])
    manager.add_recent_playlist(tmp_path / "a.gpls")
    settings.set("player/recent_list_enabled", is_enabled)

    manager.clear_once_off()

    assert manager.is_any_recent_videos() is is_enabled
    assert manager.is_any_recent_playlists() is is_enabled


def test_each_cleared_leaves_the_other(manager, tmp_path):
    manager.add_recent_uris([A])
    manager.add_recent_playlist(tmp_path / "a.gpls")

    manager.cmd_clear_recent_videos()

    assert not manager.is_any_recent_videos()
    assert manager.is_any_recent_playlists()

    manager.cmd_clear_recent_playlists()

    assert not manager.is_any_recent_playlists()


def test_a_file_gone_is_said_and_not_added(manager, tmp_path):
    gone = tmp_path / "gone.mp4"

    manager.cmd_add_video(gone)

    assert len(manager.errors) == 1
    assert str(gone) in manager.errors[0]
    manager._app.add_videos.add_media.assert_not_called()


def test_a_file_there_is_added(manager, tmp_path):
    there = tmp_path / "there.mp4"
    there.touch()

    manager.cmd_add_video(there)

    assert manager.errors == []
    manager._app.add_videos.add_media.assert_called_once_with([there])


def test_a_playlist_is_opened(manager, tmp_path):
    manager.add_recent_playlist(tmp_path / "a.gpls")

    (item, *_) = manager.menu_generator_recent_playlists()
    name, path = item["func"]
    manager.does[name.removeprefix("recent_list.")](path)

    assert manager.opened == [tmp_path / "a.gpls"]


def test_a_long_path_is_its_name():
    path = Path("folder" * 20) / "a.mp4"

    assert elide_uri(path) == "a.mp4"
    assert elide_uri(Path("a.mp4")) == "a.mp4"


@pytest.mark.parametrize("uri", ["http://h/" + "x" * 200, Path("x" * 209)])
def test_one_long_all_the_same_loses_its_middle(uri):
    text = elide_uri(uri, 20)

    assert text == str(uri)[:10] + "..." + str(uri)[-10:]
