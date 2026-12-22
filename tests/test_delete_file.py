"""Delete File: the active video's file to the Recycle Bin or the Trash, and
every cell that had it open on to its next video, or closed with none."""

import dataclasses
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.video import Video
from gridplayer.params.static import (
    DeleteMode,
    OverlayShow,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.player.managers import delete_file
from gridplayer.player.managers.bookmarks import BookmarksRegistry
from gridplayer.player.managers.delete_file import DeleteFileManager
from gridplayer.player.managers.lists import MediaListsRegistry
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.bookmarks import file_key
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from tests.conftest import app_of


class _Frame(VideoFrameDummy):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._fake_media_track = dataclasses.replace(
            self._fake_media_track, length=60000
        )


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings
    PlaylistSettings().clear()


@pytest.fixture
def app():
    return app_of(active_block={"block": None})


@pytest.fixture
def context():
    ctx = MagicMock()
    ctx.overlay = OverlayRules(show=OverlayShow.ALWAYS, timeout_s=1, is_border=False)
    ctx.is_drag_ui = False
    ctx.is_overlay_suppressed = False
    ctx.synced_view = None
    ctx.lists = MediaListsRegistry()
    ctx.bookmarks = BookmarksRegistry()
    ctx.video_blocks = []

    return ctx


@pytest.fixture
def make_cell(context, app):
    made = []

    def _make(uri: Path, **video_kwargs):
        parent = QWidget()

        block = VideoBlock(video_driver=_Frame, context=context, parent=parent)

        video_kwargs.setdefault("end_action", VideoEndAction.NEXT_FILE)

        block.set_video(
            Video(uri=uri, playback_state=VideoInitialState.PAUSED, **video_kwargs)
        )

        context.video_blocks.append(block)
        app.active_block.block = block
        made.append((block, parent))

        return block

    yield _make

    for block, _parent in made:
        block.cleanup()
        block.url_resolver.cleanup()


@pytest.fixture
def trash(mocker):
    """The Trash taking whatever it is given, as a local drive's does."""

    def _move(path, done):
        path.unlink()
        done(True)

    return mocker.patch.object(delete_file, "move_to_trash", side_effect=_move)


@pytest.fixture
def asked(mocker):
    """What is asked, each answered yes."""

    return mocker.patch.object(
        delete_file.QCustomMessageBox, "confirm", return_value=True
    )


@pytest.fixture
def manager(context, app):
    return DeleteFileManager(context=context, app=app)


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "videos"
    root.mkdir()

    for name in ("a.mp4", "b.mp4", "c.mp4"):
        (root / name).touch()

    return root


def _uri(block):
    return block.video_params.uri


def _wait_until(condition, timeout=5.0):
    deadline = time.monotonic() + timeout

    while not condition():
        assert time.monotonic() < deadline, "timed out"
        QApplication.processEvents()
        time.sleep(0.005)


def _closes(block, mocker):
    close = mocker.patch.object(block, "close")

    QApplication.processEvents()

    return close


class TestInAFolder:
    def test_moved_to_the_trash(self, make_cell, manager, folder, trash, asked):
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        trash.assert_called_once()
        assert trash.call_args.args[0] == folder / "b.mp4"
        assert not (folder / "b.mp4").exists()

    def test_the_next_file_in_its_place(self, make_cell, manager, folder, trash, asked):
        cell = make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert _uri(cell) == folder / "c.mp4"

    def test_the_last_one_goes_round(self, make_cell, manager, folder, trash, asked):
        cell = make_cell(folder / "c.mp4")

        manager.cmd_delete_active_file()

        assert _uri(cell) == folder / "a.mp4"

    def test_random_where_it_plays_them_so(
        self, make_cell, manager, folder, trash, asked
    ):
        cell = make_cell(folder / "b.mp4", end_action=VideoEndAction.SHUFFLE_FILE)

        manager.cmd_delete_active_file()

        assert _uri(cell) in {folder / "a.mp4", folder / "c.mp4"}

    def test_the_only_one_closes_the_cell(
        self, make_cell, manager, tmp_path, trash, asked, mocker
    ):
        (tmp_path / "alone").mkdir()
        alone = tmp_path / "alone" / "a.mp4"
        alone.touch()
        cell = make_cell(alone)

        manager.cmd_delete_active_file()

        _closes(cell, mocker).assert_called_once_with(can_reopen=False)

    def test_let_go_of_before_it_is_moved(
        self, make_cell, manager, folder, asked, mocker
    ):
        cell = make_cell(folder / "b.mp4")
        released = []

        def _move(path, done):
            released.append(cell.video_driver is None)
            path.unlink()
            done(True)

        mocker.patch.object(delete_file, "move_to_trash", side_effect=_move)

        manager.cmd_delete_active_file()

        assert released == [True]

    def test_every_cell_with_it_goes_on(self, make_cell, manager, folder, trash, asked):
        other = make_cell(folder / "b.mp4")
        cell = make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert _uri(cell) == _uri(other) == folder / "c.mp4"

    def test_a_cell_with_another_file_stays(
        self, make_cell, manager, folder, trash, asked
    ):
        other = make_cell(folder / "a.mp4")
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert _uri(other) == folder / "a.mp4"

    def test_a_strm_file_itself(self, make_cell, manager, folder, trash, asked):
        strm = folder / "Film.strm"
        strm.write_text(str(folder / "a.mp4"), encoding="utf-8")
        cell = make_cell(strm)

        # read on the resolver's thread, which has it open meanwhile
        _wait_until(lambda: cell.played_uri == folder / "a.mp4")

        manager.cmd_delete_active_file()

        trash.assert_called_once()
        assert trash.call_args.args[0] == strm
        assert (folder / "a.mp4").exists()

    def test_a_strm_cell_playing_it_lets_go_too(
        self, make_cell, manager, folder, asked, mocker
    ):
        strm = folder / "Film.strm"
        strm.write_text(str(folder / "b.mp4"), encoding="utf-8")
        by_strm = make_cell(strm)
        _wait_until(lambda: by_strm.played_uri == folder / "b.mp4")
        make_cell(folder / "b.mp4")
        released = []

        def _move(path, done):
            released.append(by_strm.video_driver is None)
            path.unlink()
            done(True)

        mocker.patch.object(delete_file, "move_to_trash", side_effect=_move)

        manager.cmd_delete_active_file()

        assert released == [True]
        # the .strm file itself stays, and the cell goes on from it
        assert strm.exists()
        assert _uri(by_strm) != strm


class TestAsked:
    def test_asked_first(self, make_cell, manager, folder, trash, asked):
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert "b.mp4" in asked.call_args.args[2]

    def test_said_no_to_nothing_is_deleted(
        self, make_cell, manager, folder, trash, asked
    ):
        cell = make_cell(folder / "b.mp4")
        asked.return_value = False

        manager.cmd_delete_active_file()

        trash.assert_not_called()
        assert _uri(cell) == folder / "b.mp4"
        assert cell.video_driver is not None

    def test_not_asked_where_set_so(self, make_cell, manager, folder, trash, asked):
        Settings().set("player/ask_before_delete", False)
        cell = make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        asked.assert_not_called()
        assert _uri(cell) == folder / "c.mp4"

    def test_asked_to_the_trash_as_a_question(
        self, make_cell, manager, folder, trash, asked
    ):
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert not asked.call_args.kwargs.get("is_destructive", False)
        assert asked.call_args.kwargs["info"] == delete_file._goes_to_trash_txt()

    def test_a_file_not_there_is_left_as_it_is(
        self, make_cell, manager, context, folder, trash, asked, mocker
    ):
        # gone, or on a drive unplugged: no telling which
        media_list = context.lists.add(
            MediaList.read_from("L", (ListItem(uri=folder / "b.mp4"),), None)
        )
        cell = make_cell(folder / "b.mp4", list_id=media_list.id, list_index=0)
        (folder / "b.mp4").unlink()
        critical = mocker.patch.object(delete_file.QCustomMessageBox, "critical")

        manager.cmd_delete_active_file()

        assert critical.call_args.kwargs["info"] == "The file isn't there."
        asked.assert_not_called()
        trash.assert_not_called()
        assert _uri(cell) == folder / "b.mp4"
        assert len(context.lists.get(media_list.id).items) == 1

    @pytest.mark.parametrize("name", ["list.m3u", "films"])
    def test_a_list_or_folder_read_is_not_deleted(
        self, make_cell, manager, folder, trash, asked, name
    ):
        (folder / "list.m3u").write_text(str(folder / "a.mp4"), encoding="utf-8")
        (folder / "films").mkdir()
        cell = make_cell(folder / "b.mp4")
        cell.video_params.uri = folder / name

        assert not manager.is_active_deletable()

        manager.cmd_delete_active_file()

        asked.assert_not_called()
        trash.assert_not_called()

    def test_one_waiting_to_be_read_as_a_list_is_not_deleted(
        self, make_cell, manager, folder, trash, asked
    ):
        cell = make_cell(folder / "b.mp4")
        cell.video_params.read_as_list = True

        assert not manager.is_active_deletable()

    def test_a_link_is_not_deleted(self, app, manager, trash, asked):
        app.active_block.block = MagicMock(
            video_params=Video(uri="https://example.com/a.mp4"), is_local_file=False
        )

        manager.cmd_delete_active_file()

        asked.assert_not_called()
        trash.assert_not_called()


class TestPermanently:
    @pytest.fixture(autouse=True)
    def _permanent(self):
        Settings().set("player/delete_mode", DeleteMode.PERMANENT)

    def test_deleted_not_moved(self, make_cell, manager, folder, trash, asked):
        cell = make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        trash.assert_not_called()
        assert not (folder / "b.mp4").exists()
        assert _uri(cell) == folder / "c.mp4"

    def test_asked_once_with_cancel_first(
        self, make_cell, manager, folder, trash, asked
    ):
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        asked.assert_called_once()
        assert asked.call_args.args[2] == "Delete b.mp4 permanently?"
        assert asked.call_args.args[3] == "Delete Permanently"
        assert asked.call_args.kwargs["is_destructive"]
        assert asked.call_args.kwargs["info"] == "This can't be undone."

    def test_not_asked_where_set_so(self, make_cell, manager, folder, trash, asked):
        Settings().set("player/ask_before_delete", False)
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        asked.assert_not_called()
        assert not (folder / "b.mp4").exists()


class TestPortalAnswersLater:
    @pytest.fixture
    def waiting(self, mocker):
        """The Trash portal not answered yet: its answer given by the test."""

        answers = []
        mocker.patch.object(
            delete_file,
            "move_to_trash",
            side_effect=lambda path, done: answers.append((path, done)),
        )
        return answers

    def test_nothing_else_deleted_meanwhile(
        self, make_cell, manager, folder, waiting, asked
    ):
        make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert not manager.is_active_deletable()
        manager.cmd_delete_active_file()
        assert len(waiting) == 1

    def test_goes_on_once_moved(self, make_cell, manager, folder, waiting, asked):
        cell = make_cell(folder / "b.mp4")
        manager.cmd_delete_active_file()
        path, done = waiting[0]

        path.unlink()
        done(True)

        assert _uri(cell) == folder / "c.mp4"
        assert manager.is_active_deletable()

    def test_a_cell_closed_meanwhile_is_passed_over(
        self, make_cell, manager, folder, waiting, asked, mocker
    ):
        cell = make_cell(folder / "b.mp4")
        mocker.patch.object(
            delete_file.DeleteFileManager, "_is_permanent_confirmed", return_value=False
        )
        manager.cmd_delete_active_file()
        _path, done = waiting[0]
        # closed while the portal took its time
        mocker.patch.object(delete_file, "sip", isdeleted=lambda one: one is cell)
        reload = mocker.patch.object(cell, "reload")

        done(False)

        reload.assert_not_called()
        assert (folder / "b.mp4").exists()


class TestNoTrash:
    @pytest.fixture
    def no_trash(self, mocker):
        return mocker.patch.object(
            delete_file, "move_to_trash", side_effect=lambda path, done: done(False)
        )

    def test_deleted_for_good_if_said_so(
        self, make_cell, manager, folder, no_trash, asked
    ):
        cell = make_cell(folder / "b.mp4")

        manager.cmd_delete_active_file()

        assert asked.call_count == 2
        assert asked.call_args.kwargs["is_destructive"]
        assert not (folder / "b.mp4").exists()
        assert _uri(cell) == folder / "c.mp4"

    def test_kept_and_played_again_if_not(
        self, make_cell, manager, folder, no_trash, asked
    ):
        cell = make_cell(folder / "b.mp4")
        asked.side_effect = [True, False]

        manager.cmd_delete_active_file()

        assert (folder / "b.mp4").exists()
        assert _uri(cell) == folder / "b.mp4"
        assert cell.video_driver is not None

    def test_one_that_cant_be_deleted_says_why(
        self, make_cell, manager, folder, no_trash, asked, mocker
    ):
        cell = make_cell(folder / "b.mp4")
        mocker.patch.object(
            Path, "unlink", side_effect=PermissionError(13, "Access is denied")
        )
        critical = mocker.patch.object(delete_file.QCustomMessageBox, "critical")

        manager.cmd_delete_active_file()

        assert critical.call_args.kwargs["info"] == "Access is denied"
        assert _uri(cell) == folder / "b.mp4"
        assert cell.video_driver is not None


class TestOnAList:
    @pytest.fixture
    def on_list(self, context, folder):
        media_list = context.lists.add(
            MediaList.read_from(
                "Films",
                tuple(
                    ListItem(uri=folder / name) for name in ("a.mp4", "b.mp4", "c.mp4")
                ),
                None,
            )
        )

        return media_list.id

    def _cell(self, make_cell, folder, list_id, index):
        names = ("a.mp4", "b.mp4", "c.mp4")

        return make_cell(folder / names[index], list_id=list_id, list_index=index)

    def test_taken_off_the_list(
        self, make_cell, manager, context, folder, on_list, trash, asked
    ):
        self._cell(make_cell, folder, on_list, 1)

        manager.cmd_delete_active_file()

        assert [item.uri for item in context.lists.get(on_list).items] == [
            folder / "a.mp4",
            folder / "c.mp4",
        ]

    def test_the_next_item_in_its_place(
        self, make_cell, manager, folder, on_list, trash, asked
    ):
        cell = self._cell(make_cell, folder, on_list, 1)

        manager.cmd_delete_active_file()

        assert _uri(cell) == folder / "c.mp4"
        assert cell.video_params.list_index == 1

    def test_the_last_item_closes_the_cell(
        self, make_cell, manager, context, tmp_path, trash, asked, mocker
    ):
        alone = tmp_path / "a.mp4"
        alone.touch()
        media_list = context.lists.add(
            MediaList.read_from("One", (ListItem(uri=alone),), None)
        )
        cell = make_cell(alone, list_id=media_list.id, list_index=0)

        manager.cmd_delete_active_file()

        _closes(cell, mocker).assert_called_once_with(can_reopen=False)

    def test_taken_off_every_list(
        self, make_cell, manager, context, folder, on_list, trash, asked
    ):
        other = context.lists.add(
            MediaList.read_from("Other", (ListItem(uri=folder / "b.mp4"),), None)
        )
        self._cell(make_cell, folder, on_list, 1)

        manager.cmd_delete_active_file()

        assert context.lists.get(other.id).items == ()


class TestGoingOnLater:
    def test_another_step_meanwhile_closes_nothing(self, make_cell, folder, mocker):
        cell = make_cell(folder / "b.mp4")

        cell.navigation.go_on_from_deleted()
        cell.navigation.cancel_steps()
        cell.navigation.switch_video(None)

        close = _closes(cell, mocker)

        close.assert_not_called()

    def test_another_video_put_in_meanwhile_closes_nothing(
        self, make_cell, folder, mocker
    ):
        # as a step still waiting on a folder scan, dropped when a file is
        # dropped on the cell
        cell = make_cell(folder / "b.mp4")
        cell.navigation._deleted_key = file_key(folder / "b.mp4")

        cell.set_video(Video(uri=folder / "a.mp4"))
        cell.navigation.switch_video(None)

        _closes(cell, mocker).assert_not_called()

    def test_a_cell_gone_before_it_closes_is_let_be(self, context, folder):
        parent = QWidget()
        block = VideoBlock(video_driver=_Frame, context=context, parent=parent)
        block.set_video(Video(uri=folder / "b.mp4"))
        block.navigation._deleted_key = file_key(folder / "b.mp4")

        block.navigation.switch_video(None)
        block.cleanup()
        sip.delete(parent)

        # the close waiting for the next turn finds it gone
        QApplication.processEvents()

        assert sip.isdeleted(block)
