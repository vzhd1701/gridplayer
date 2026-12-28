"""The window's title: a video shown alone named in front of the playlist's
file, or of the app, for window managers' rules to tell windows apart by
(Openbox's _OB_APP_TITLE, #82)."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from gridplayer.player.managers.playlist import PlaylistManager, window_title
from gridplayer.settings import Settings, _default_settings
from tests.support.managers import app_of, video_shown_alone


class FakeBlock:
    def __init__(self, title):
        self.title = title
        self.video_params = SimpleNamespace(uri_name=f"{title or 'clip'}.mp4")


def _ctx(blocks):
    return SimpleNamespace(video_blocks=list(blocks))


def _alone(blocks, big=None):
    return video_shown_alone(_ctx(blocks), big and (lambda: big))


@pytest.fixture(autouse=True)
def settings(mocker):
    """The settings at their defaults, but for what a test puts in."""

    values = dict(_default_settings)
    mocker.patch.object(Settings(), "get", side_effect=values.__getitem__)

    return values


@pytest.fixture
def window():
    widget = QWidget()
    # the title as Qt hands it to the system, [*] put in or left out
    widget.winId()

    yield widget

    sip.delete(widget)


def _shown(window):
    # "" the system is given as the app's name (QPlatformWindow's
    # formatWindowTitle)
    return window.windowHandle().title() or "GridPlayer"


def _manager(window, blocks, big=None, playlist=None, is_changed=False):
    manager = PlaylistManager.__new__(PlaylistManager)
    ctx = manager._ctx = _ctx(blocks)
    manager._app = app_of(
        single_mode={
            "video_shown_alone": lambda: video_shown_alone(ctx, big and (lambda: big))
        }
    )
    manager._window_title = ""
    manager._saved_playlist_path = playlist
    manager._is_playlist_changed = lambda: is_changed
    manager.parent = lambda: window
    return manager


class TestTheTitle:
    def test_with_no_video_alone_it_is_left_to_qt(self):
        assert window_title(None, None) == ""
        assert window_title(None, Path("list.gpls")) == ""

    def test_a_video_alone(self):
        assert window_title("Sunset", None) == "Sunset - GridPlayer"

    def test_a_video_alone_in_a_playlist(self):
        assert window_title("Sunset", Path("/a/list.gpls")) == "Sunset - list.gpls[*]"


class TestTheVideoShownAlone:
    def test_the_only_one(self):
        one = FakeBlock("one")

        assert _alone([one]) is one

    def test_none_of_several(self):
        assert _alone([FakeBlock("a"), FakeBlock("b")]) is None

    def test_none_of_none(self):
        assert _alone([]) is None

    def test_the_big_one_in_single_mode(self):
        a, b = FakeBlock("a"), FakeBlock("b")

        assert _alone([a, b], big=b) is b


class TestTheWindow:
    def test_one_video(self, window):
        _manager(window, [FakeBlock("Sunset")]).update_window_title()

        assert _shown(window) == "Sunset - GridPlayer"

    def test_one_video_with_no_title_yet_goes_by_its_file(self, window):
        _manager(window, [FakeBlock(None)]).update_window_title()

        assert _shown(window) == "clip.mp4 - GridPlayer"

    def test_several_videos(self, window):
        _manager(window, [FakeBlock("a"), FakeBlock("b")]).update_window_title()

        assert _shown(window) == "GridPlayer"

    def test_several_videos_in_a_playlist(self, window):
        playlist = Path("/a/list.gpls")

        _manager(
            window, [FakeBlock("a"), FakeBlock("b")], playlist=playlist
        ).update_window_title()

        assert _shown(window) == "list.gpls"

    def test_one_video_in_a_playlist_with_changes(self, window):
        manager = _manager(
            window,
            [FakeBlock("Sunset")],
            playlist=Path("/a/list.gpls"),
            is_changed=True,
        )

        manager.update_window_title()

        assert _shown(window) == "Sunset - list.gpls*"

    def test_the_title_follows_the_video(self, window):
        block = FakeBlock("Sunset")
        manager = _manager(window, [block])
        manager.update_window_title()

        block.title = "Sunrise"
        manager.update_window_title()

        assert _shown(window) == "Sunrise - GridPlayer"

    def test_and_goes_once_another_video_opens(self, window):
        manager = _manager(window, [FakeBlock("Sunset")])
        manager.update_window_title()

        manager._ctx.video_blocks.append(FakeBlock("b"))
        manager.update_window_title()

        assert _shown(window) == "GridPlayer"

    def test_a_videos_own_placeholder_is_shown_as_it_is(self, window):
        manager = _manager(
            window,
            [FakeBlock("odd [*] name")],
            playlist=Path("/a/l.gpls"),
            is_changed=True,
        )

        manager.update_window_title()

        assert _shown(window) == "odd [*] name - l.gpls*"


class TestTurnedOff:
    """Player > Show the video's name in the window title."""

    def test_the_title_is_left_as_it_was(self, window, settings):
        manager = _manager(window, [FakeBlock("Sunset")])

        settings["player/video_title_in_window"] = False
        manager.update_window_title()

        assert _shown(window) == "GridPlayer"

    def test_a_playlist_keeps_its_name(self, window, settings):
        manager = _manager(window, [FakeBlock("Sunset")], playlist=Path("/a/list.gpls"))

        settings["player/video_title_in_window"] = False
        manager.update_window_title()

        assert _shown(window) == "list.gpls"

    def test_and_back_on(self, window, settings):
        manager = _manager(window, [FakeBlock("Sunset")])
        settings["player/video_title_in_window"] = False
        manager.update_window_title()

        settings["player/video_title_in_window"] = True
        manager.update_window_title()

        assert _shown(window) == "Sunset - GridPlayer"


def test_a_big_video_closed_is_not_named():
    """Closed, it is Single Mode's big one until Single Mode hears of it."""

    gone = FakeBlock("gone")

    assert _alone([FakeBlock("a"), FakeBlock("b")], big=gone) is None


def test_a_playlists_own_placeholder_is_shown_as_it_is(window):
    manager = _manager(
        window, [FakeBlock("Clip")], playlist=Path("/a/show[*].gpls"), is_changed=True
    )

    manager.update_window_title()

    assert _shown(window) == "Clip - show[*].gpls*"


@pytest.mark.parametrize("playlist", [None, Path("/a/list.gpls")])
def test_the_system_is_told_only_of_a_change(window, playlist):
    """Qt hands the system the title again on every setWindowModified."""

    manager = _manager(window, [FakeBlock("Sunset")], playlist=playlist)
    manager.update_window_title()

    told = []
    window.setWindowTitle = lambda title: told.append(title)
    window.setWindowModified = lambda is_modified: told.append(is_modified)
    window.setWindowFilePath = lambda path: told.append(path)
    for _ in range(3):
        manager.update_window_title()

    assert told == []
