from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.grid_state import GridState
from gridplayer.params.static import NO_FILL_LIMIT, GridMode, StripMode, StripSide
from gridplayer.player.managers.grid import GridManager
from gridplayer.player.managers.single_mode import SingleModeManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.layout.boxes import Weights
from gridplayer.utils.layout.strip import strip_weights
from tests.conftest import app_of, tell_of_settings


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )


def _block(mocker, *, block_id, is_paused, is_stopped=False):
    vb = mocker.Mock()
    vb.id = block_id
    vb.video_id = block_id
    vb.video_params.is_paused = is_paused
    vb.is_meant_to_play = not is_paused
    vb.is_stopped = is_stopped
    return vb


def _manager(mocker, blocks, active, pause_background=True):
    ctx = SimpleNamespace(
        video_blocks=_Cells(blocks),
    )
    app = app_of(
        active_block={"block": active, "update_active_under_mouse": lambda: None},
        grid={
            "cell_count": lambda: len(blocks),
            "layout_order": lambda: [vb.video_id for vb in blocks],
        },
    )
    manager = SingleModeManager(context=ctx, app=app)
    PlaylistSettings().set("playlist/pause_background_videos", pause_background)
    tell_of_settings(manager)
    return manager


def test_single_mode_pauses_only_playing_background(mocker):
    active = _block(mocker, block_id="a", is_paused=False)
    playing = _block(mocker, block_id="b", is_paused=False)
    paused = _block(mocker, block_id="c", is_paused=True)
    stopped = _block(mocker, block_id="d", is_paused=True, is_stopped=True)
    manager = _manager(mocker, [active, playing, paused, stopped], active)

    manager.single_mode_on()

    playing.set_pause.assert_called_once_with(True)
    paused.set_pause.assert_not_called()
    stopped.set_pause.assert_not_called()
    stopped.stop_playback.assert_not_called()
    playing.hide.assert_called_once()
    paused.hide.assert_called_once()
    stopped.hide.assert_called_once()


def test_single_mode_off_resumes_only_paused_playing(mocker):
    active = _block(mocker, block_id="a", is_paused=False)
    playing = _block(mocker, block_id="b", is_paused=False)
    stopped = _block(mocker, block_id="d", is_paused=True, is_stopped=True)
    manager = _manager(mocker, [active, playing, stopped], active)
    manager.single_mode_on()
    playing.set_pause.reset_mock()

    manager.single_mode_off()

    playing.set_pause.assert_called_once_with(False)
    stopped.set_pause.assert_not_called()
    stopped.stop_playback.assert_not_called()


def test_single_mode_does_not_pause_when_setting_off(mocker):
    active = _block(mocker, block_id="a", is_paused=False)
    playing = _block(mocker, block_id="b", is_paused=False)
    manager = _manager(mocker, [active, playing], active, pause_background=False)

    manager.single_mode_on()

    playing.set_pause.assert_not_called()
    playing.hide.assert_called_once()


def test_single_mode_goes_on_in_the_cells_of_a_reload(mocker):
    old = [_block(mocker, block_id=i, is_paused=False) for i in "abc"]
    manager = _manager(mocker, old, old[1])
    manager._app.active_block.update_active_under_mouse = mocker.Mock()
    manager.single_mode_on()

    # paused in the background, and opened again so
    new = [_block(mocker, block_id=f"{i}2", is_paused=i != "b") for i in "abc"]
    manager._ctx.video_blocks = _Cells(new)
    manager.take_new_cells(dict(zip(old, new, strict=True)))

    assert manager.is_on
    assert manager.single_mode_video() is new[1]
    new[1].show.assert_called_once()
    new[0].show.assert_not_called()

    # and plays them once left, as before the reload
    manager.single_mode_off()

    new[0].set_pause.assert_called_once_with(False)
    new[2].set_pause.assert_called_once_with(False)
    new[1].set_pause.assert_not_called()


class _Cell(QWidget):
    """A video as the grid sees one, noting every size it is given."""

    picture_shape = None

    def __init__(self, video_id, parent):
        super().__init__(parent)
        self.id = video_id
        self.video_id = video_id
        self.sizes = []
        # its overlay's buttons that size its cell, none here
        self.cell_size = SimpleNamespace(
            set_sizable=lambda *_args: None, forget_steps=lambda: None
        )
        # the fill limits it was given, shown big and not
        self.fill_limits = []
        self.view = SimpleNamespace(set_fill_limit=self.fill_limits.append)

    def resizeEvent(self, event):
        self.sizes.append((event.size().width(), event.size().height()))

    @property
    def is_meant_to_play(self):
        return not self.video_params.is_paused


class _Cells:
    def __init__(self, cells):
        self._cells = cells

    @property
    def video_ids(self):
        return [c.video_id for c in self._cells]

    def __bool__(self):
        return bool(self._cells)

    def __iter__(self):
        return iter(self._cells)

    def __len__(self):
        return len(self._cells)

    def by_video_id(self, video_id):
        return next((c for c in self._cells if c.video_id == video_id), None)

    def blocks_for_ids(self, video_ids):
        return [self.by_video_id(i) for i in video_ids if self.by_video_id(i)]


@pytest.mark.parametrize(
    "grid_state",
    [
        GridState(mode=GridMode.AUTO_ROWS, is_fit=True, size=0),
        GridState(mode=GridMode.FIXED, rows=3, cols=3, preallocate=True),
    ],
    ids=["auto", "fixed_with_empty_cells"],
)
@pytest.mark.parametrize("single", [0, 4])
def test_leaving_single_mode_resizes_only_the_single_video_once(grid_state, single):
    """No video is laid out in a grid it is not going to end up in.

    A hardware video holds back a resize that comes right after another,
    so one shown at an in-between size stays drawn at that size for a while.
    """
    window, cells, _ctx, _grid, single_mode = _grid_and_single_mode(
        single, grid_state, is_pause_background=False
    )
    in_grid = [c.geometry() for c in cells]

    single_mode.single_mode_on()
    QApplication.processEvents()
    assert cells[single].size() == window.size()
    for cell in cells:
        cell.sizes.clear()

    single_mode.single_mode_off()

    assert [c.geometry() for c in cells] == in_grid
    assert all(c.isVisible() for c in cells)
    expected = in_grid[single].size()
    assert cells[single].sizes == [(expected.width(), expected.height())]
    assert [c.sizes for n, c in enumerate(cells) if n != single] == [[]] * 5

    window.close()


def _grid_and_single_mode(single, grid_state, *, is_pause_background):
    # six videos in a wide window
    window = QWidget()
    window.resize(1200, 700)
    cells = [_Cell(f"v{n}", window) for n in range(6)]
    ctx = SimpleNamespace(
        video_blocks=_Cells(cells),
    )
    app = app_of(
        active_block={
            "block": cells[single],
            "update_active_under_mouse": lambda: None,
        },
        video_blocks={"remove_videos": lambda _video_ids: None},
        playlist={"is_shuffle_on_load": lambda: False},
    )
    grid = app.grid = GridManager(context=ctx, app=app, parent=window)
    single_mode = app.single_mode = SingleModeManager(context=ctx, app=app)
    PlaylistSettings().set("playlist/pause_background_videos", is_pause_background)
    tell_of_settings(single_mode)
    grid.layout_changed.connect(grid.reload_video_grid)
    single_mode.mode_changed.connect(grid.on_single_mode_changed)

    grid.set_grid_state(grid_state)
    window.show()
    QApplication.processEvents()
    return window, cells, ctx, grid, single_mode


def _strip_grid(single=0, mode=StripMode.SWAP):
    # six videos in a wide window, the strip on
    PlaylistSettings().set("playlist/single_mode_strip", mode)
    return _grid_and_single_mode(
        single, GridState(mode=GridMode.AUTO_ROWS, size=0), is_pause_background=True
    )


def test_the_strip_shows_the_others_small_beside_the_big_one():
    window, cells, _ctx, _grid, single_mode = _strip_grid(single=2)

    single_mode.single_mode_on()
    QApplication.processEvents()

    assert all(c.isVisible() for c in cells)
    big = cells[2].geometry()
    assert big.left() == 0
    assert big.height() == window.height()
    for cell in cells[:2] + cells[3:]:
        assert cell.geometry().left() >= big.right()
        assert cell.width() < big.width() / 2
    window.close()


def test_show_big_on_one_of_the_strip_shows_it_big():
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    single_mode.single_mode_on()

    single_mode._app.active_block.block = cells[3]
    assert single_mode.is_active_in_strip()
    single_mode.show_big()
    QApplication.processEvents()

    assert single_mode.is_on
    assert single_mode.single_mode_video() is cells[3]
    assert cells[3].geometry().left() == 0
    assert cells[0].geometry().left() > 0
    window.close()


def test_only_the_big_one_is_cropped_as_far_as_the_playlist_allows():
    window, cells, _ctx, _grid, single_mode = _strip_grid()

    single_mode.single_mode_on()

    assert cells[0].fill_limits == [20]
    assert all(not cell.fill_limits for cell in cells[1:])

    single_mode._app.active_block.block = cells[3]
    single_mode.show_big()

    assert cells[0].fill_limits == [20, NO_FILL_LIMIT]
    assert cells[3].fill_limits == [20]

    PlaylistSettings().set("playlist/single_mode_crop", 50)

    assert cells[3].fill_limits == [20, 50]

    single_mode.single_mode_off()

    assert cells[3].fill_limits == [20, 50, NO_FILL_LIMIT]
    assert all(not cell.fill_limits for cell in cells[1:3] + cells[4:])
    window.close()


def test_the_menu_picks_how_much_the_big_one_may_be_cut(mocker):
    first = _block(mocker, block_id="a", is_paused=False)
    second = _block(mocker, block_id="b", is_paused=False)
    manager = _manager(mocker, [first, second], first)
    manager.single_mode_on()

    assert manager.asks["is_crop"](20)

    manager.does["set_crop"](NO_FILL_LIMIT)

    assert manager.asks["is_crop"](NO_FILL_LIMIT)
    assert PlaylistSettings().get("playlist/single_mode_crop") == NO_FILL_LIMIT
    first.view.set_fill_limit.assert_called_with(NO_FILL_LIMIT)
    second.view.set_fill_limit.assert_not_called()


def test_the_next_video_big_with_no_strip_takes_the_crop(mocker):
    first = _block(mocker, block_id="a", is_paused=False)
    second = _block(mocker, block_id="b", is_paused=False)
    manager = _manager(mocker, [first, second], first)
    manager.single_mode_on()

    manager.next_single_video()

    first.view.set_fill_limit.assert_has_calls(
        [mocker.call(20), mocker.call(NO_FILL_LIMIT)]
    )
    second.view.set_fill_limit.assert_called_once_with(20)


def test_single_mode_is_left_from_one_of_the_strip_too():
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    single_mode.single_mode_on()

    single_mode._app.active_block.block = cells[3]
    single_mode.toggle_single_video()

    assert not single_mode.is_on
    window.close()


def test_show_big_shows_one_of_the_strip_big_and_nothing_else():
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    single_mode.single_mode_on()

    # on the big one, nothing
    single_mode._app.active_block.block = cells[0]
    assert not single_mode.is_active_in_strip()
    single_mode.show_big()
    assert single_mode.single_mode_video() is cells[0]

    single_mode._app.active_block.block = cells[4]
    single_mode.show_big()
    QApplication.processEvents()
    assert single_mode.is_on
    assert single_mode.single_mode_video() is cells[4]
    assert cells[4].geometry().left() == 0

    # out of Single Mode, nothing
    single_mode.single_mode_off()
    single_mode._app.active_block.block = cells[2]
    single_mode.show_big()
    assert not single_mode.is_on
    window.close()


def test_next_video_takes_the_big_place_and_the_strip_keeps_playing(mocker):
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    for cell in cells:
        cell.video_params = SimpleNamespace(is_paused=False)
        cell.set_pause = mocker.Mock()

    single_mode.single_mode_on()
    single_mode.next_single_video()
    QApplication.processEvents()

    assert single_mode.single_mode_video() is cells[1]
    assert cells[1].geometry().left() == 0
    # pause background videos is on, but none is out of sight
    for cell in cells:
        cell.set_pause.assert_not_called()

    # the strip off: the others out of sight, paused
    single_mode.choose_strip(StripMode.OFF)
    QApplication.processEvents()
    assert [c.isVisible() for c in cells] == [False, True, False, False, False, False]
    cells[0].set_pause.assert_called_once_with(True)
    window.close()


def test_with_mixed_shapes_the_strip_stays_as_it_is_through_a_swap():
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    for cell, shape in zip(cells, (16 / 9, 9 / 16, 4 / 3, 9 / 16, 21 / 9, 1.0)):
        cell.picture_shape = shape
    single_mode.single_mode_on()
    QApplication.processEvents()
    before = {cell.video_id: cell.geometry() for cell in cells}

    # one of the strip shown big
    single_mode._app.active_block.block = cells[3]
    single_mode.show_big()
    QApplication.processEvents()

    after = {cell.video_id: cell.geometry() for cell in cells}
    # the two trade places, the rest of the strip where it was
    assert after["v3"] == before["v0"]
    assert after["v0"] == before["v3"]
    for video_id in ("v1", "v2", "v4", "v5"):
        assert after[video_id] == before[video_id]

    # and back by Next Video in the grid's order: v4 from its own tile
    single_mode.next_single_video()
    QApplication.processEvents()
    again = {cell.video_id: cell.geometry() for cell in cells}
    assert again["v4"] == before["v0"]
    assert again["v3"] == before["v4"]
    window.close()


def _tiles(cells, grid):
    # where each video is, and the big one's place held
    held = grid._held_place
    return {cell.video_id: cell.geometry() for cell in cells}, (
        held.geometry() if held.isVisible() else None,
        held.video_block,
    )


def test_the_fixed_strip_keeps_every_video_in_its_place():
    window, cells, _ctx, grid, single_mode = _strip_grid(mode=StripMode.FIXED)
    single_mode.single_mode_on()
    QApplication.processEvents()
    before, (held, held_video) = _tiles(cells, grid)

    # the big one's place held in the strip, first in the grid's order
    big = before["v0"]
    assert big.left() == 0
    assert held_video is cells[0]
    assert held.left() > big.right()
    strip = [held] + [before[f"v{n}"] for n in range(1, 6)]
    assert len({(r.left(), r.top()) for r in strip}) == 6
    assert all(r.width() == held.width() for r in strip)
    # pointing at it is pointing at the big one
    centre = window.mapToGlobal(held.center())
    assert grid.strip_held_video_at(centre) is cells[0]

    # one of the strip shown big: only the big one and the held place move
    single_mode._app.active_block.block = cells[3]
    single_mode.show_big()
    QApplication.processEvents()
    after, (held_after, held_video) = _tiles(cells, grid)

    assert after["v3"] == big
    assert held_video is cells[3]
    assert held_after == before["v3"]
    assert after["v0"] == held
    for video_id in ("v1", "v2", "v4", "v5"):
        assert after[video_id] == before[video_id]

    # Next Video walks the strip in its order
    single_mode.next_single_video()
    QApplication.processEvents()
    again, (held_again, held_video) = _tiles(cells, grid)
    assert held_video is cells[4]
    assert held_again == before["v4"]
    assert again["v3"] == before["v3"]
    window.close()


def test_the_strip_mode_menu_switches_between_the_strips_and_off():
    window, cells, _ctx, grid, single_mode = _strip_grid()
    PlaylistSettings().set("playlist/pause_background_videos", False)
    single_mode.single_mode_on()
    QApplication.processEvents()
    assert not grid._held_place.isVisible()

    single_mode.choose_strip(StripMode.FIXED)
    QApplication.processEvents()
    assert single_mode.strip_mode() == StripMode.FIXED
    assert grid._held_place.isVisible()
    assert all(c.isVisible() for c in cells)

    single_mode.choose_strip(StripMode.SWAP)
    QApplication.processEvents()
    assert single_mode.strip_mode() == StripMode.SWAP
    assert not grid._held_place.isVisible()

    # the one that is on, picked again: still on
    single_mode.choose_strip(StripMode.SWAP)
    QApplication.processEvents()
    assert single_mode.strip_mode() == StripMode.SWAP

    single_mode.choose_strip(StripMode.OFF)
    QApplication.processEvents()
    assert single_mode.strip_mode() == StripMode.OFF
    assert [c.isVisible() for c in cells] == [True] + [False] * 5

    single_mode.choose_strip(StripMode.FIXED)
    single_mode.single_mode_off()
    QApplication.processEvents()
    assert not grid._held_place.isVisible()
    assert all(c.isVisible() for c in cells)
    window.close()


def test_the_strip_set_in_the_playlist_window_shows_and_hides_the_others():
    window, cells, _ctx, _grid, single_mode = _strip_grid(mode=StripMode.OFF)
    PlaylistSettings().set("playlist/pause_background_videos", False)
    own = PlaylistSettings().as_dict()
    single_mode.single_mode_on()
    assert [cell.isVisible() for cell in cells] == [True] + [False] * 5

    PlaylistSettings().replace({**own, "playlist/single_mode_strip": StripMode.SWAP})
    assert all(cell.isVisible() for cell in cells)

    PlaylistSettings().replace({**own, "playlist/single_mode_strip": StripMode.OFF})
    assert [cell.isVisible() for cell in cells] == [True] + [False] * 5

    window.close()


def test_the_strip_side_menu_moves_the_strip():
    window, cells, _ctx, _grid, single_mode = _strip_grid()
    single_mode.single_mode_on()
    QApplication.processEvents()
    assert cells[0].geometry().left() == 0

    single_mode.choose_strip_side(StripSide.LEFT)
    QApplication.processEvents()
    assert cells[0].geometry().right() == window.width() - 1
    for cell in cells[1:]:
        assert cell.geometry().right() < cells[0].geometry().left()

    single_mode.choose_strip_side(StripSide.TOP)
    QApplication.processEvents()
    assert cells[0].geometry().bottom() == window.height() - 1
    for cell in cells[1:]:
        assert cell.geometry().bottom() < cells[0].geometry().top()
    window.close()


def test_with_no_video_under_the_pointer_single_mode_is_left():
    # a gap at the end of the strip
    window, _cells, _ctx, _grid, single_mode = _strip_grid()
    single_mode.single_mode_on()
    single_mode._app.active_block.block = None

    single_mode.toggle_single_video()

    assert not single_mode.is_on
    window.close()


def test_a_closed_big_video_is_not_laid_out():
    window, cells, ctx, _grid, single_mode = _strip_grid(mode=StripMode.FIXED)
    single_mode.single_mode_on()
    assert single_mode.strip_videos() is not None

    ctx.video_blocks._cells.remove(cells[0])
    assert single_mode.strip_videos() is None
    window.close()


def test_undo_goes_past_a_step_that_changes_nothing_in_sight():
    window, _cells, _ctx, grid, single_mode = _strip_grid()
    grid.set_grid_state(GridState(mode=GridMode.FIXED, rows=2, cols=3))
    QApplication.processEvents()

    # the grid's lines moved, then the strip's edge in Single Mode
    grid.begin_grid_change()
    grid.set_grid_weights(Weights(cols=(2, 1, 1)))
    grid.end_grid_change()
    single_mode.single_mode_on()
    grid.begin_grid_change()
    grid.set_grid_weights(strip_weights(0.3))
    grid.end_grid_change()
    single_mode.single_mode_off()
    QApplication.processEvents()

    # back in the grid, one undo takes the grid's lines back
    grid.cmd_undo_grid()
    assert grid.grid_state().col_weights == []
    assert grid.grid_state().strip_share is None
    window.close()
