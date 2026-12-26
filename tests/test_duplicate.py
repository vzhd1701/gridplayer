"""Duplicate: the active video again in a new cell after its own, from where
it is, as it is, muted; on the same list, with its own bookmarks if each
cell keeps its own."""

from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QWidget

from gridplayer.models.bookmark import Bookmark
from gridplayer.models.media_list import ListItem, MediaList
from gridplayer.models.video import Video, VideoShift
from gridplayer.params.static import VideoInitialState
from gridplayer.player.managers.bookmarks import BookmarksRegistry
from gridplayer.player.managers.duplicate import DuplicateManager
from gridplayer.player.managers.lists import MediaListsRegistry
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from tests.conftest import app_of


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


class _Cells:
    """The cells open, as many as the grid let in."""

    def __init__(self):
        self.ids: list[UUID] = []

    def by_video_id(self, video_id):
        return object() if video_id in self.ids else None


class _Grid:
    """The grid's side: how much room, and the videos put after a cell."""

    def __init__(self, cells: _Cells):
        self.room: int | None = None
        self.is_turned_away = False
        self.added: list[tuple[Video, object]] = []
        self._cells = cells

    def free_capacity(self):
        return self.room

    def add_video_after(self, video, block):
        self.added.append((video, block))
        if not self.is_turned_away:
            self._cells.ids.append(video.id)


@pytest.fixture
def media(tmp_path) -> Path:
    path = tmp_path / "a.mp4"
    path.write_bytes(b"")
    return path


@pytest.fixture
def setup(media):
    cells = _Cells()
    grid = _Grid(cells)
    ctx = SimpleNamespace(
        video_blocks=cells,
        bookmarks=BookmarksRegistry(),
        lists=MediaListsRegistry(),
    )
    parent = QWidget()
    app = app_of(
        active_block={"block": None},
        grid={
            "free_capacity": grid.free_capacity,
            "add_video_after": grid.add_video_after,
        },
    )
    manager = DuplicateManager(context=ctx, app=app, parent=parent)
    warnings = []
    manager.warning.connect(warnings.append)

    def cell(**video_kwargs):
        video = Video(uri=media, **video_kwargs)
        block = SimpleNamespace(has_video=True, video_params=video, bookmarks=())
        cells.ids.append(video.id)
        app.active_block.block = block
        return block

    return SimpleNamespace(
        manager=manager, ctx=ctx, grid=grid, warnings=warnings, cell=cell, _p=parent
    )


def _copy(setup) -> Video:
    (video, _block), *_ = setup.grid.added
    return video


class TestTheCopy:
    def test_where_it_is_as_it_is_but_muted(self, setup):
        source = setup.cell(
            current_position=12_345,
            playback_state=VideoInitialState.PAUSED,
            scale=2.5,
            shift=VideoShift(10, -20),
            is_muted=False,
            rate=1.5,
            title="Take 2",
            loop_start=1000,
            loop_end=20_000,
        ).video_params

        setup.manager.cmd_duplicate_active()

        copy = _copy(setup)
        assert copy.id != source.id
        assert copy.is_muted
        assert copy.model_dump(exclude={"id", "is_muted"}) == source.model_dump(
            exclude={"id", "is_muted"}
        )

    def test_the_cell_copied_is_left_as_it_was(self, setup):
        source = setup.cell(
            is_muted=False, external_subtitles=[Path("a.srt")]
        ).video_params

        setup.manager.cmd_duplicate_active()

        copy = _copy(setup)
        assert not source.is_muted
        copy.external_subtitles.append(Path("b.srt"))
        assert source.external_subtitles == [Path("a.srt")]

    def test_goes_after_the_cell_copied(self, setup):
        block = setup.cell()

        setup.manager.cmd_duplicate_active()

        (_video, after), *_ = setup.grid.added
        assert after is block

    def test_plays_from_the_same_list_at_its_own_place(self, setup, media):
        media_list = setup.ctx.lists.add(MediaList(items=[ListItem(uri=media)] * 3))
        setup.cell(list_id=media_list.id, list_index=2)

        setup.manager.cmd_duplicate_active()

        copy = _copy(setup)
        assert copy.list_id == media_list.id
        assert copy.list_index == 2
        assert setup.ctx.lists.lists() == [media_list]


class TestBookmarks:
    def test_those_of_each_cell_come_along(self, setup, media):
        setup.ctx.bookmarks.set_shared(False, [])
        block = setup.cell()
        marks = (Bookmark(time_ms=5000),)
        setup.ctx.bookmarks.set(media, block.video_params.id, marks)
        block.bookmarks = marks

        setup.manager.cmd_duplicate_active()

        assert setup.ctx.bookmarks.get(media, _copy(setup).id) == marks
        assert setup.ctx.bookmarks.get(media, block.video_params.id) == marks

    def test_shared_ones_stay_the_files(self, setup, media):
        block = setup.cell()
        marks = (Bookmark(time_ms=5000),)
        setup.ctx.bookmarks.set(media, None, marks)
        block.bookmarks = marks

        setup.manager.cmd_duplicate_active()

        assert setup.ctx.bookmarks.get(media, _copy(setup).id) == marks
        assert len(setup.ctx.bookmarks.entries()) == 1

    def test_none_given_to_a_copy_the_grid_turned_away(self, setup, media):
        setup.ctx.bookmarks.set_shared(False, [])
        block = setup.cell()
        block.bookmarks = (Bookmark(time_ms=5000),)
        setup.grid.is_turned_away = True

        setup.manager.cmd_duplicate_active()

        assert setup.ctx.bookmarks.get(media, _copy(setup).id) == ()


class TestNotMade:
    def test_with_no_room_says_so(self, setup):
        setup.cell()
        setup.grid.room = 0

        setup.manager.cmd_duplicate_active()

        assert setup.grid.added == []
        assert setup.warnings == ["No room for a copy. Make the grid bigger."]

    def test_with_room_in_a_fixed_grid(self, setup):
        setup.cell()
        setup.grid.room = 1

        setup.manager.cmd_duplicate_active()

        assert len(setup.grid.added) == 1
        assert setup.warnings == []

    def test_nor_offered_while_its_list_is_read(self, setup):
        setup.cell(read_as_list=True)

        assert not setup.manager.is_active_duplicable()
        setup.manager.cmd_duplicate_active()
        assert setup.grid.added == []

    def test_nor_offered_with_no_cell(self, setup):
        assert not setup.manager.is_active_duplicable()
        setup.manager.cmd_duplicate_active()
        assert setup.grid.added == []
