"""A cell that plays one video made to play a list, asked about first; and
an item of a list opened in a new cell."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs.make_list import MakeFrom, MakeListChoice, MakeListDialog
from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.params.static import VideoEndAction
from gridplayer.player.managers import lists as lists_module
from gridplayer.player.managers.lists import ListsManager
from gridplayer.playlist_settings import PlaylistSettings
from tests.support.blocks import StandInCell
from tests.support.files import touch
from tests.support.managers import app_of
from tests.support.qt import wait_until


class TestTheQuestion:
    def test_a_file_offers_its_folder(self, tmp_path):
        dialog = MakeListDialog(tmp_path, is_recursive=False)

        assert not dialog._folder_choice.isHidden()
        assert dialog.choice() == MakeListChoice(MakeFrom.FOLDER, False)

    def test_its_subfolders_as_the_cell_has_them(self, tmp_path):
        dialog = MakeListDialog(tmp_path, is_recursive=True)

        assert dialog.choice() == MakeListChoice(MakeFrom.FOLDER, True)

    def test_subfolders_only_for_the_folder(self, tmp_path):
        dialog = MakeListDialog(tmp_path, is_recursive=True)

        dialog._video_choice.setChecked(True)

        assert not dialog._recursive_box.isEnabled()
        assert dialog.choice() == MakeListChoice(MakeFrom.VIDEO)

    def test_a_link_has_just_itself(self):
        dialog = MakeListDialog(None, is_recursive=False)

        assert dialog._folder_choice.isHidden()
        assert dialog.choice() == MakeListChoice(MakeFrom.VIDEO)


class _Cell(StandInCell):
    def __init__(self, uri, title=None):
        self.video_params = SimpleNamespace(
            id=uuid4(),
            uri=uri,
            title=title,
            uri_name=uri.name if isinstance(uri, Path) else uri,
            is_dir_recursive=False,
            list_id=None,
            http_headers=None,
        )
        self.media_list = None
        self.is_closing = False
        self.taken = []
        # the cell's navigation part, done by the fake itself
        self.navigation = self

    def take_list(self, list_id, index):
        self.taken.append((list_id, index))
        self.video_params.list_id = list_id


@pytest.fixture
def manager(mocker):
    parent = QWidget()
    ctx = SimpleNamespace(video_blocks=MagicMock())

    app = app_of(
        active_block={"block": None},
        grid={"add_videos_to_layout": MagicMock(), "layout_order": list},
    )
    manager = ListsManager(context=ctx, app=app, parent=parent)
    manager.windows = []
    mocker.patch.object(
        manager,
        "open_list_window",
        side_effect=lambda list_id, block=None, parent=None: manager.windows.append(
            (list_id, block)
        ),
    )

    yield manager

    parent.deleteLater()


def _answer(mocker, answer):
    return mocker.patch.object(lists_module.MakeListDialog, "ask", return_value=answer)


class TestMakingAList:
    def test_of_just_the_video(self, manager, mocker, tmp_path):
        (video,) = touch(tmp_path, "a.mp4")
        cell = _Cell(video, title="Mine")
        manager._app.active_block.block = cell
        _answer(mocker, MakeListChoice(MakeFrom.VIDEO))

        manager.cmd_manage_list()

        (media_list,) = manager._ctx.lists.lists()
        assert [(item.uri, item.title) for item in media_list.items] == [
            (video, "Mine")
        ]
        assert cell.taken == [(media_list.id, 0)]
        assert manager.windows == [(media_list.id, cell)]

    def test_not_of_the_video_that_came_after(self, manager, mocker, tmp_path):
        (video,) = touch(tmp_path, "a.mp4")
        cell = _Cell(video)
        cell.is_gone_on = True
        manager._app.active_block.block = cell
        _answer(mocker, MakeListChoice(MakeFrom.VIDEO))

        manager.cmd_manage_list()

        assert cell.taken == []
        assert manager.windows == []

    def test_of_its_folder_from_where_it_is(self, manager, mocker, tmp_path):
        first, second, _under = touch(tmp_path, "a.mp4", "b.mp4", "sub/c.mp4")
        cell = _Cell(second)
        manager._app.active_block.block = cell
        _answer(mocker, MakeListChoice(MakeFrom.FOLDER, False))

        manager.cmd_manage_list()

        wait_until(lambda: cell.taken)
        (media_list,) = manager._ctx.lists.lists()
        assert [item.uri for item in media_list.items] == [first, second]
        assert media_list.source.location == tmp_path
        assert not media_list.source.is_recursive
        assert cell.taken == [(media_list.id, 1)]

    def test_what_is_on_it_told_as_added(self, manager, mocker, tmp_path):
        touch(tmp_path, "a.mp4", "b.mp4")
        (second,) = touch(tmp_path, "c.mp4")
        cell = _Cell(second)
        manager._app.active_block.block = cell
        _answer(mocker, MakeListChoice(MakeFrom.FOLDER, False))
        told = []
        manager._ctx.lists.items_added.connect(lambda *args: told.append(args))

        manager.cmd_manage_list()

        wait_until(lambda: told)
        (media_list,) = manager._ctx.lists.lists()
        assert told == [(media_list.id, [item.key for item in media_list.items])]

    def test_of_its_folder_and_under_it(self, manager, mocker, tmp_path):
        touch(tmp_path, "a.mp4", "sub/c.mp4")
        cell = _Cell(tmp_path / "a.mp4")
        manager._app.active_block.block = cell
        _answer(mocker, MakeListChoice(MakeFrom.FOLDER, True))

        manager.cmd_manage_list()

        wait_until(lambda: cell.taken)
        (media_list,) = manager._ctx.lists.lists()
        assert len(media_list.items) == 2

    def test_not_when_the_viewer_thinks_better_of_it(self, manager, mocker, tmp_path):
        cell = _Cell(tmp_path / "a.mp4")
        manager._app.active_block.block = cell
        _answer(mocker, None)

        manager.cmd_manage_list()

        assert manager._ctx.lists.lists() == []
        assert manager.windows == []

    def test_not_while_its_list_is_read(self, manager, mocker, tmp_path):
        cell = _Cell(tmp_path / "a.mp4")
        manager._registry.wait_for_list(cell.video_params.id)
        ask = _answer(mocker, MakeListChoice(MakeFrom.VIDEO))

        manager.make_list_for(cell)

        ask.assert_not_called()
        assert manager._ctx.lists.lists() == []

    def test_a_cell_with_a_list_is_not_asked(self, manager, mocker, tmp_path):
        cell = _Cell(tmp_path / "a.mp4")
        cell.media_list = MediaList()
        cell.video_params.list_id = cell.media_list.id
        manager._app.active_block.block = cell
        ask = _answer(mocker, None)

        manager.cmd_manage_list()

        ask.assert_not_called()
        assert manager.windows == [(cell.media_list.id, cell)]


class TestOpeningAnItemInANewCell:
    def test_goes_along_the_list_from_there(self, manager):
        media_list = manager._ctx.lists.add(
            MediaList(items=(ListItem(uri="http://a"), ListItem(uri="http://b")))
        )

        manager.open_list_in_new_cell(media_list.id, 1)

        ((video,),), _ = manager._app.grid.add_videos_to_layout.call_args
        assert (video.uri, video.list_id, video.list_index) == (
            "http://b",
            media_list.id,
            1,
        )
        assert video.end_action == VideoEndAction.NEXT_FILE


class TestLookedUpAsAdded:
    @pytest.fixture
    def looked_up(self, manager, mocker):
        return mocker.patch.object(manager._lookups, "look_up")

    def _added(self, manager):
        a, b, c = (ListItem(uri=Path(f"D:/{n}.mp4")) for n in "abc")
        media_list = manager._ctx.lists.add(MediaList(items=(a, b, c)))

        manager._ctx.lists.tell_added(media_list.id, [c.key, a.key])

        return media_list, [a, c]

    def test_where_the_playlist_says_to(self, manager, looked_up):
        PlaylistSettings().set("playlist/list_get_info", True)

        media_list, added = self._added(manager)

        looked_up.assert_called_once_with(media_list.id, added, is_missing_only=True)

    def test_nothing_is_looked_up_by_default(self, manager, looked_up):
        self._added(manager)

        looked_up.assert_not_called()

    def test_lookups_stopped_as_the_player_closes(self, manager, mocker):
        shutdown = mocker.patch.object(manager._lookups, "shutdown")

        manager.stop()

        shutdown.assert_called_once()

    def test_the_window_told_of_them(self, manager):
        assert manager._reading().lookups is manager._lookups


class TestTheListWindowGoneAsItIsAskedAbout:
    """Its cell closes at the end of its list, and it with the cell, while
    "Keep your changes?" is over it."""

    @pytest.mark.parametrize("answer", [True, False, None])
    def test_left_alone(self, manager, mocker, answer):
        window = MagicMock(is_edited=True)
        manager._window = window

        def ask(_dialog):
            manager._window = None
            return answer

        mocker.patch.object(manager, "_ask_keep_changes", side_effect=ask)

        assert manager._let_go_of_window()

        for method in ("saveGeometry", "accept", "reject", "raise_", "show"):
            getattr(window, method).assert_not_called()
