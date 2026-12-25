import contextlib
import inspect
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.grid_state import GridCell, GridState
from gridplayer.params.static import GridMode, TileOverlap, TilePull, TileResize
from gridplayer.player.managers import fixed_grid as fixed_module
from gridplayer.player.managers import flow_grid as flow_module
from gridplayer.player.managers import grid_history as history_module
from gridplayer.player.managers import grid_kind as kind_module
from gridplayer.player.managers import tile_arranger as arranger_module
from gridplayer.player.managers import tiled_grid as tiled_module
from gridplayer.player.managers.grid import GridManager
from gridplayer.player.managers.tiles import TilesManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings, _default_settings
from gridplayer.utils.drop_zone import DropZone
from gridplayer.utils.layout import Box, GridLayout
from gridplayer.utils.layout.arrange import ArrangeCache
from gridplayer.utils.layout.free_tiles import Rect
from tests.conftest import app_closing_quietly
from tests.test_block_parts import private_names_of_others


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _settings_get(mocker):
    """Answer with the shipped defaults, never with this machine's settings."""

    mocker.patch.object(Settings(), "get", side_effect=_default_settings.__getitem__)


class _Blocks:
    """Videos by id, of these shapes; None for one not known yet."""

    def __init__(self, shapes):
        self.blocks = {
            video_id: SimpleNamespace(
                video_id=video_id,
                picture_shape=shape,
                has_native_surface=lambda: False,
            )
            for video_id, shape in shapes.items()
        }

    @property
    def video_ids(self):
        return list(self.blocks)

    def __bool__(self):
        return bool(self.blocks)

    def __iter__(self):
        return iter(self.blocks.values())

    def by_video_id(self, video_id):
        return self.blocks.get(video_id)

    def blocks_for_ids(self, video_ids):
        return [self.blocks[i] for i in video_ids if i in self.blocks]


def _manager(shapes) -> GridManager:
    # an area of 1000 by 500, as the grid has no place of its own yet
    parent = QWidget()
    parent.resize(1000, 500)
    ctx = SimpleNamespace(
        video_blocks=_Blocks(shapes),
    )
    manager = GridManager(context=ctx, app=app_closing_quietly(), parent=parent)
    manager._keep_parent = parent
    manager._app.video_blocks.add_videos = lambda videos: videos
    manager._app.grid = manager
    manager._app.tiles = TilesManager(context=ctx, app=manager._app, parent=parent)
    return manager


def _question(mocker, is_arranged=False, is_ticked=False):
    """The question to arrange all tiles, answered so: Arrange or Cancel,
    and Don't ask again ticked or not."""

    return mocker.patch(
        "gridplayer.player.managers.grid.QCustomMessageBox.confirm_with_check",
        return_value=(is_arranged, is_ticked),
    )


def _rects(manager) -> dict[str, Rect]:
    return manager.tiles.rects(1000, 500)


def _free(manager, **rects):
    """Free Tiles with these tiles, in the area's pixels."""

    manager._mode = GridMode.FREE
    manager.tiles.page_shape = 2.0
    manager.tiles.page_height = 500
    manager.tiles.is_as_placed = True
    for video_id, rect in rects.items():
        manager.tiles.set_rect(video_id, Rect(*rect), 1000, 500)


def _arranged_when_due(manager):
    """Arranged once the shapes stop coming (see ARRANGE_DELAY)."""

    assert manager._tiled.arranger._arrange_timer.isActive()
    manager._tiled.arranger._arrange_timer.stop()
    manager._tiled.arranger._arrange_due()


def _covered(rects) -> float:
    return sum(r.width * r.height for r in rects.values())


def _same_rects(found, expected) -> bool:
    return found.keys() == expected.keys() and all(
        found[video_id] == pytest.approx(rect) for video_id, rect in expected.items()
    )


def _overlapping(rects) -> bool:
    found = list(rects.values())
    return any(a.overlaps(b) for i, a in enumerate(found) for b in found[i + 1 :])


def test_free_tiles_keep_each_video_where_its_cell_was():
    manager = _manager({"A": 16 / 9, "B": 16 / 9, "C": 16 / 9})
    manager._flow.layout.ids = ["A", "B", "C"]
    manager._flow.layout.fit_to(1000, 500, {})
    cells = dict(manager._flow.layout.boxes())

    manager.cmd_set_grid_mode(GridMode.FREE)

    assert manager._mode is GridMode.FREE
    assert manager.tiles.tiles == cells
    assert manager.tiles.page_shape == 2.0
    # undone, the grid as it was
    manager.cmd_undo_grid()
    assert manager._mode is GridMode.AUTO_ROWS
    assert not manager.tiles.tiles


def test_free_tiles_from_a_fixed_grid_keep_its_empty_cells_as_room():
    manager = _manager({"A": 16 / 9, "B": 16 / 9})
    manager._mode = GridMode.FIXED
    manager.fixed.layout = GridLayout(
        max_rows=2,
        max_cols=2,
        cells=[
            GridCell(video_id="A", row=0, col=0),
            GridCell(video_id="B", row=1, col=1),
        ],
    )

    manager.cmd_set_grid_mode(GridMode.FREE)

    assert manager.tiles.tiles == {
        "A": Box(0, 0, 0.5, 0.5),
        "B": Box(0.5, 0.5, 1, 1),
    }
    assert manager.fixed.layout.cells == []


def test_leaving_free_tiles_the_videos_go_in_the_order_the_tiles_are_read():
    manager = _manager({"A": 16 / 9, "B": 16 / 9})
    _free(manager, A=(600, 0, 1000, 250), B=(0, 0, 400, 250))

    manager.cmd_set_grid_mode(GridMode.AUTO_ROWS)

    assert manager._flow.layout.ids == ["B", "A"]
    assert not manager.tiles.tiles


def test_free_tiles_are_kept_in_the_grid_state(mocker):
    manager = _manager({"A": 16 / 9})
    _free(manager, A=(100, 50, 500, 275))

    state = manager.grid_state()
    loaded = _manager({"A": 16 / 9})
    mocker.patch.object(loaded, "_render_video_grid")
    loaded.set_grid_state(GridState.model_validate(state.model_dump(mode="json")))

    assert loaded._mode is GridMode.FREE
    assert loaded.tiles.tiles == manager.tiles.tiles
    assert loaded.tiles.page_shape == 2.0


def test_a_video_added_to_free_tiles_goes_where_there_is_room():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 500, 250))

    manager._reconcile_layout()

    _approx(_rects(manager)["B"], (500, 0, 1000, 250))
    assert _rects(manager)["A"] == Rect(0, 0, 500, 250)


def test_videos_with_no_room_on_the_page_have_all_tiles_arranged_anew():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(500, 0, 1000, 500))

    manager._reconcile_layout()

    rects = _rects(manager)
    assert set(rects) == {"A", "B", "C"}
    assert not _overlapping(rects)
    # as Arrange Tiles does: as much of the page as the crop limit lets them
    # fill, three of this shape cut a fifth
    assert _covered(rects) == pytest.approx(1000 * 500 / (1 - 0.2) * 2 / 3)
    for rect in rects.values():
        assert rect.width / rect.height == pytest.approx(2.0 / (1 - 0.2))


def test_videos_with_no_room_are_arranged_with_the_crop_limit():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(500, 0, 1000, 500))
    manager._tiled.crop = 0
    manager.tiles.tiles = {}
    _free(manager, A=(0, 0, 500, 500), B=(500, 0, 1000, 500))

    manager._reconcile_layout()

    for rect in _rects(manager).values():
        assert rect.width / rect.height == pytest.approx(2.0)


def test_adding_with_no_room_asks_first_and_cancelled_adds_nothing(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == []
    question.assert_called_once()


def test_adding_to_tiles_as_arrange_left_them_does_not_ask(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    manager._app.tiles.arrange()
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    question.assert_not_called()


def test_adding_with_asking_turned_off_arranges_without_asking(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    PlaylistSettings().set("playlist/tile_ask_arrange", False)
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    question.assert_not_called()


@pytest.mark.parametrize("is_overridden", [False, True])
def test_dont_ask_again_ticked_as_they_are_arranged(mocker, is_overridden):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    if is_overridden:
        PlaylistSettings().set("playlist/tile_ask_arrange", True)
    saved = mocker.patch.object(Settings(), "set")
    _question(mocker, is_arranged=True, is_ticked=True)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    # for those after it, and for this playlist, whatever it said
    saved.assert_called_once_with("playlist/tile_ask_arrange", False)
    if is_overridden:
        assert PlaylistSettings().get("playlist/tile_ask_arrange") is False
    else:
        assert not PlaylistSettings().is_overridden("playlist/tile_ask_arrange")


def test_dont_ask_again_ticked_and_cancelled_is_forgotten(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    saved = mocker.patch.object(Settings(), "set")
    _question(mocker, is_ticked=True)

    assert manager.add_videos_to_layout(["new.mp4"]) == []
    saved.assert_not_called()


def test_asking_switched_in_the_menu_for_this_playlist(mocker):
    manager = _manager({"A": 2.0})
    saved = mocker.patch.object(Settings(), "set")

    assert manager._app.tiles.is_ask_arrange()
    manager._app.tiles.toggle_ask_arrange()

    assert not manager._app.tiles.is_ask_arrange()
    assert PlaylistSettings().is_overridden("playlist/tile_ask_arrange")
    saved.assert_not_called()


def test_adding_to_arranged_tiles_asks_where_a_locked_one_would_move(mocker):
    # locked, filling the window: arranged anew, it would be moved
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    manager._app.tiles.arrange()
    manager.tiles.locked.add("A")
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == []
    question.assert_called_once()


def test_adding_in_mosaic_does_not_ask_where_a_locked_one_gives_room(mocker):
    # locked, filling the window: in Mosaic it gives a little, as it would
    # arranged, which leaves room beside it
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    manager._mode = GridMode.MOSAIC
    manager.tiles.locked.add("A")
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    question.assert_not_called()


def test_adding_to_arranged_tiles_with_room_around_a_locked_one_does_not_ask(
    mocker,
):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(500, 0, 1000, 500))
    manager._app.tiles.arrange()
    manager.tiles.locked.add("A")
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    question.assert_not_called()


def test_adding_in_mosaic_does_not_ask(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    manager._mode = GridMode.MOSAIC
    question = _question(mocker)

    assert manager.add_videos_to_layout(["new.mp4"]) == ["new.mp4"]
    question.assert_not_called()


def test_arranged_without_cropping_tiles_are_laid_out_as_fit_shapes():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 200, 100), B=(700, 300, 900, 400))
    before = dict(manager.tiles.tiles)
    manager._tiled.crop = 0

    manager._app.tiles.arrange()

    rects = _rects(manager)
    # side by side, filling the width
    assert rects["A"].width + rects["B"].width == pytest.approx(1000)
    assert not _overlapping(rects)

    manager.cmd_undo_grid()
    assert manager.tiles.tiles == before


@pytest.mark.parametrize(
    "rects",
    [
        # a tall one beside two wide ones: in columns, read row by row in
        # another order than they went down them
        {"A": (0, 0, 150, 90), "B": (500, 0, 650, 90), "C": (100, 300, 250, 390)},
        {"A": (600, 350, 750, 440), "B": (50, 200, 200, 290), "C": (400, 20, 550, 110)},
        {
            "A": (0, 0, 150, 90),
            "B": (200, 200, 350, 290),
            "C": (400, 0, 550, 90),
            "D": (600, 300, 750, 390),
        },
    ],
)
@pytest.mark.parametrize("crop", [0, 20, 50])
def test_tiles_arranged_again_stay_where_they_are(rects, crop):
    shapes = {"A": 16 / 9, "B": 3 / 4, "C": 16 / 9, "D": 1.0}
    manager = _manager({i: shapes[i] for i in rects})
    _free(manager, **rects)
    manager._tiled.crop = crop

    manager._app.tiles.arrange()
    arranged = _rects(manager)
    manager._app.tiles.arrange()

    assert _rects(manager) == arranged


def test_arranged_tiles_fill_the_page_and_can_be_undone():
    shapes = {"A": 16 / 9, "B": 3 / 4, "C": 16 / 9}
    manager = _manager(shapes)
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90), C=(100, 300, 250, 390))

    manager._tiled.crop = 0
    manager._app.tiles.arrange()
    exact = _rects(manager)
    manager._tiled.crop = 50
    manager._app.tiles.arrange()
    filled = _rects(manager)

    # their videos' shapes, with room left around them
    for video_id, rect in exact.items():
        assert rect.width / rect.height == pytest.approx(shapes[video_id])
    assert _covered(exact) < 1000 * 500 * 0.9
    # stretched over it, each the same share off its picture's shape
    assert _covered(filled) == pytest.approx(1000 * 500)
    assert not _overlapping(filled)
    stretch = {i: (r.width / r.height) / shapes[i] for i, r in filled.items()}
    assert len({round(s, 3) for s in stretch.values()}) == 1

    manager.cmd_undo_grid()
    assert _rects(manager) == exact


def test_tiles_arranged_fill_the_page_again_once_shapes_are_known():
    manager = _manager({"A": 16 / 9, "B": None})
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90))
    manager._app.tiles.arrange()

    manager._ctx.video_blocks.by_video_id("B").picture_shape = 9 / 16
    manager.fit_to_shapes()
    _arranged_when_due(manager)

    assert _covered(_rects(manager)) == pytest.approx(1000 * 500)


def test_tiles_arranged_before_the_shapes_were_known_are_arranged_again():
    manager = _manager({"A": None, "B": None})
    manager._mode = GridMode.FREE

    manager._reconcile_layout()
    for block in manager._ctx.video_blocks:
        block.picture_shape = 1.0
    manager.fit_to_shapes()
    _arranged_when_due(manager)

    rects = _rects(manager)
    assert all(r.width == pytest.approx(r.height) for r in rects.values())


def test_a_tile_moved_by_hand_is_only_made_its_videos_shape():
    manager = _manager({"A": None, "B": None})
    manager._mode = GridMode.FREE
    manager._reconcile_layout()
    manager.set_free_tiles({"B": Rect(600, 100, 1000, 400)}, 1000, 500)

    manager._ctx.video_blocks.by_video_id("B").picture_shape = 1.0
    manager.fit_to_shapes()

    _approx(_rects(manager)["B"], (650, 100, 950, 400))


def test_a_video_reopened_goes_back_to_its_tile_if_it_is_free():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    place = manager.place_of("B")
    manager.tiles.remove("B")

    manager._kind.put_back("B", place)

    _approx(_rects(manager)["B"], (500, 0, 900, 200))


def test_a_video_reopened_goes_back_beside_the_others_wherever_they_are(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    place = manager.place_of("B")
    manager.tiles.remove("B")
    # the page made the shape of another window since: A fitted to it
    manager.tiles.fill(500, 500)

    manager._kind.put_back("B", place)

    # beside A as it was, the two fitted to the window together, as they
    # would have been had B stayed
    rects = _rects(manager)
    _approx(rects["A"], (0, 138.9, 444.4, 361.1))
    _approx(rects["B"], (555.6, 138.9, 1000, 361.1))


def test_tiles_kept_kept_where_they_are_when_one_is_closed_and_reopened():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    manager.tiles.resize = TileResize.KEEP
    # resized since they were placed: in the middle
    manager._tiled.cells_in(1000, 500 + 1)
    manager._tiled.cells_in(1000, 500)
    before = _shown(manager, 1000, 500)
    place = manager.place_of("B")

    del manager._ctx.video_blocks.blocks["B"]
    manager._reconcile_layout()

    # A where it was shown, not fitted alone to the middle
    _approx(_shown(manager, 1000, 500)["A"], before["A"])

    manager._kind.put_back("B", place)
    shown = _shown(manager, 1000, 500)
    for video_id, rect in before.items():
        _approx(shown[video_id], rect)


def test_a_video_closed_leaves_the_others_where_they_are_shown():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    # resized since they were placed: scaled to fit
    manager._tiled.cells_in(1000, 500 + 1)
    manager._tiled.cells_in(1000, 500)
    before = _shown(manager, 1000, 500)

    del manager._ctx.video_blocks.blocks["B"]
    manager._reconcile_layout()

    # not made to fill the window alone
    _approx(_shown(manager, 1000, 500)["A"], before["A"])


def test_a_video_reopened_over_another_goes_back_as_deep(mocker):
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(300, 100, 700, 300), C=(600, 200, 1000, 400))
    PlaylistSettings().set("playlist/tile_overlap", TileOverlap.ON)
    place = manager.place_of("B")
    manager.tiles.remove("B")

    manager._kind.put_back("B", place)

    _approx(_rects(manager)["B"], (300, 100, 700, 300))
    assert list(manager.tiles.tiles) == ["A", "B", "C"]


def test_the_page_is_where_the_tiles_are_moved_on(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 400, 200))
    manager.tiles.resize = TileResize.KEEP
    mocker.patch.object(manager, "grid_area", return_value=_area(0, 0, 1000, 700))

    page = manager.free_page()

    # all of the area, the tiles where they are shown: as big, in the
    # middle
    assert page.rect == _area(0, 0, 1000, 700)
    _approx(page.tiles.rects(1000, 700)["A"], (300, 250, 700, 450))
    # the layout's own shape kept, until a tile is moved
    assert manager.tiles.page_shape == 2.0

    manager._app.single_mode.is_on = True
    assert manager.free_page() is None


def test_a_tile_moved_makes_the_page_the_areas_shape(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    manager.tiles.resize = TileResize.KEEP
    mocker.patch.object(manager, "grid_area", return_value=_area(0, 0, 1000, 700))

    # moved into the room below the layout's own page
    manager.set_free_tiles({"A": Rect(0, 500, 400, 700)}, 1000, 700)

    assert manager.tiles.page_shape == pytest.approx(1000 / 700)
    rects = manager.tiles.rects(1000, 700)
    _approx(rects["A"], (0, 500, 400, 700))
    # the other where it was shown, in the middle with A as it was
    _approx(rects["B"], (550, 250, 950, 450))


def test_a_video_added_goes_to_the_room_beside_the_page(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    manager._keep_parent.resize(1000, 1000)
    _free(manager, A=(0, 0, 1000, 500))

    manager._reconcile_layout()

    rects = manager.tiles.rects(1000, 1000)
    # A where it was shown, in the middle; B in the room above or below
    _approx(rects["A"], (0, 250, 1000, 750))
    assert not _overlapping(rects)


def _area(x, y, width, height):
    from PyQt6.QtCore import QRect

    return QRect(x, y, width, height)


def _approx(rect, expected):
    assert rect == pytest.approx(expected, abs=0.6)


def test_tiles_keep_their_order_in_the_grid_state(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(300, 100, 700, 300))
    manager.tiles.stack("A", is_front=True)

    state = GridState.model_validate(manager.grid_state().model_dump(mode="json"))
    loaded = _manager({"A": 2.0, "B": 2.0})
    mocker.patch.object(loaded, "_render_video_grid")
    loaded.set_grid_state(state)

    assert list(loaded.tiles.tiles) == ["B", "A"]


def test_a_tile_put_in_front_can_be_undone():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(300, 100, 700, 300), C=(800, 0, 1000, 100))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")

    assert manager._app.tiles.can_stack("front")
    assert not manager._app.tiles.can_stack("back")
    manager._app.tiles.stack_active("front")
    assert list(manager.tiles.tiles) == ["B", "C", "A"]
    assert not manager._app.tiles.can_stack("front")

    manager.cmd_undo_grid()
    assert list(manager.tiles.tiles) == ["A", "B", "C"]

    # C is over nothing: it stays where it is
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("C")
    assert not manager._app.tiles.can_stack("front")


def test_several_put_in_front_in_their_own_order_one_undo():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    # all over each other, A at the back
    _free(manager, A=(0, 0, 400, 200), B=(100, 50, 500, 250), C=(200, 100, 600, 300))

    manager._app.tiles.stack_all(["B", "A"], is_front=True)
    assert list(manager.tiles.tiles) == ["C", "A", "B"]

    manager._app.tiles.stack_all(["A", "B"], is_front=False)
    assert list(manager.tiles.tiles) == ["A", "B", "C"]

    manager.cmd_undo_grid()
    assert list(manager.tiles.tiles) == ["C", "A", "B"]
    manager.cmd_undo_grid()
    assert list(manager.tiles.tiles) == ["A", "B", "C"]


def test_several_over_each_other_alone_stay_as_they_are():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    # A under B; C apart
    _free(manager, A=(0, 0, 400, 200), B=(100, 50, 500, 250), C=(800, 0, 1000, 100))

    assert not manager._app.tiles.can_stack_any("front", ["A", "B"])
    assert not manager._app.tiles.can_stack_any("back", ["A", "B"])
    manager._app.tiles.stack_all(["A", "B"], is_front=True)

    assert list(manager.tiles.tiles) == ["A", "B", "C"]
    assert not manager._history._undo
    # A alone can go over B
    assert manager._app.tiles.can_stack_any("front", ["A"])


def test_several_stacked_only_in_free_tiles(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(100, 50, 500, 250))
    mocker.patch.object(manager._app.tiles, "_tile", return_value=None)

    assert not manager._app.tiles.can_stack_any("front", ["A"])
    manager._app.tiles.stack_all(["A"], is_front=True)
    assert list(manager.tiles.tiles) == ["A", "B"]


def test_tiles_are_stacked_where_they_can_go_over_each_other(mocker):

    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    PlaylistSettings().set("playlist/tile_overlap", TileOverlap.OFF)

    assert not manager._app.tiles.are_stacked()
    PlaylistSettings().set("playlist/tile_overlap", TileOverlap.ON)
    assert manager._app.tiles.are_stacked()


def test_tiles_fitted_to_the_window_leave_no_room_around_them():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(100, 100, 300, 200), B=(300, 200, 500, 300))

    manager._app.tiles.fit_to_window()

    _approx(_rects(manager)["A"], (0, 0, 500, 250))
    _approx(_rects(manager)["B"], (500, 250, 1000, 500))
    manager.cmd_undo_grid()
    _approx(_rects(manager)["A"], (100, 100, 300, 200))


def _shown(manager, width, height) -> dict[str, tuple]:
    return {
        video_id: (b.left * width, b.top * height, b.right * width, b.bottom * height)
        for video_id, b in manager.tiles.boxes(width, height)
    }


def test_tiles_scale_to_fit_by_default():
    manager = _manager({"A": 2.0, "B": 2.0})

    assert manager.tiles.resize == TileResize.FIT
    assert manager.grid_state().tile_resize == TileResize.FIT


def test_tile_sizes_kept_leave_the_tiles_where_they_are_shown():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    # the window made smaller and taller since they were placed
    manager._keep_parent.resize(800, 800)
    manager._tiled.cells_in(800, 800)
    before = _shown(manager, 800, 800)

    manager.cmd_set_tile_resize(TileResize.KEEP)

    assert manager.tiles.resize == TileResize.KEEP
    shown = _shown(manager, 800, 800)
    for video_id, rect in before.items():
        _approx(shown[video_id], rect)

    manager.cmd_undo_grid()
    assert manager.tiles.resize == TileResize.FIT
    assert manager.tiles.page_height == 500


def test_tiles_scaled_to_fit_fit_at_once():
    manager = _manager({"A": 2.0})
    _free(manager, A=(100, 100, 300, 200))
    manager.tiles.resize = TileResize.KEEP

    manager.cmd_set_tile_resize(TileResize.FIT)

    _approx(_shown(manager, 1000, 500)["A"], (0, 0, 1000, 500))


def test_tiles_are_shown_as_placed_until_the_window_is_resized():
    manager = _manager({"A": 2.0})
    _free(manager, A=(100, 100, 300, 200))

    manager._tiled.cells_in(1000, 500)
    _approx(_shown(manager, 1000, 500)["A"], (100, 100, 300, 200))

    # resized and back: fitted, and so after Undo of a change made since
    manager._tiled.cells_in(800, 800)
    manager._tiled.cells_in(1000, 500)
    _approx(_shown(manager, 1000, 500)["A"], (0, 0, 1000, 500))
    manager.begin_grid_change()
    manager.set_free_tiles({"A": Rect(0, 0, 400, 200)}, 1000, 500)
    manager.end_grid_change()
    _approx(_shown(manager, 1000, 500)["A"], (0, 0, 400, 200))
    manager.cmd_undo_grid()
    _approx(_shown(manager, 1000, 500)["A"], (0, 0, 1000, 500))


def test_tile_sizes_are_kept_in_the_grid_state(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 400, 200))
    manager.tiles.resize = TileResize.KEEP

    dumped = manager.grid_state().model_dump(mode="json")
    state = GridState.model_validate(dumped)
    loaded = _manager({"A": 2.0})
    mocker.patch.object(loaded, "_render_video_grid")
    loaded.set_grid_state(state)

    assert loaded.tiles.page_height == 500
    assert loaded.tiles.resize == TileResize.KEEP
    # whether shown as placed is for undo, not written: a playlist's are as
    # it was saved, until the window is resized
    assert "is_tiles_as_placed" not in dumped
    assert loaded.tiles.is_as_placed
    loaded._tiled.cells_in(1000, 500)
    _approx(_shown(loaded, 1000, 500)["A"], (0, 0, 400, 200))


def test_settings_applied_in_free_tiles_keep_the_tiles():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(100, 100, 300, 200), B=(600, 200, 800, 300))
    before = dict(manager.tiles.tiles)
    config = manager.grid_state().model_copy(update={"is_fit": False})

    assert manager.apply_grid_config(config)

    assert manager.tiles.tiles == before
    # for when Free Tiles is left
    assert manager._flow.layout.is_fit is False


def _adding(manager):
    """Videos added as the video blocks manager adds them, those of the
    blocks there are."""

    blocks = manager._ctx.video_blocks
    manager._app.video_blocks.batch = contextlib.nullcontext
    manager._app.video_blocks.add_videos = blocks.blocks_for_ids
    return blocks


def test_a_video_dropped_is_made_its_videos_shape_once_known():
    manager = _manager({"A": 2.0, "B": None})
    _free(manager, A=(0, 0, 400, 200))
    blocks = _adding(manager)

    manager._place_dropped_ids(["B"], None, None, DropZone.CENTER, None)
    blocks.by_video_id("B").picture_shape = 1.0
    manager.fit_to_shapes()

    rect = _rects(manager)["B"]
    assert rect.width == pytest.approx(rect.height)


def test_a_video_reopened_with_no_tile_is_made_its_videos_shape_once_known():
    manager = _manager({"A": 2.0, "B": None})
    _free(manager, A=(0, 0, 400, 200))

    manager._kind.put_back("B", None)
    manager._ctx.video_blocks.by_video_id("B").picture_shape = 1.0
    manager.fit_to_shapes()

    rect = _rects(manager)["B"]
    assert rect.width == pytest.approx(rect.height)


def test_a_drop_with_no_room_asks_first_and_cancelled_adds_nothing(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 1000, 500))
    manager._app.video_blocks.add_videos = Mock()
    question = _question(mocker)

    manager.cmd_layout_drop(["new.mp4"], None, None, DropZone.CENTER, False)

    question.assert_called_once()
    manager._app.video_blocks.add_videos.assert_not_called()


def test_a_tile_put_back_on_esc_leaves_nothing_to_undo():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    before = manager.grid_state()

    manager.begin_grid_change()
    # on a window taller than the page: its shape made the window's
    manager.set_free_tiles({"A": Rect(0, 500, 400, 700)}, 1000, 700)
    manager.cancel_grid_change()
    manager.end_grid_change()

    assert manager.grid_state() == before
    assert not manager._history._undo


def test_room_made_for_a_tile_sets_aside_those_it_covers_and_can_be_undone():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(250, 100, 450, 200), B=(400, 100, 600, 200))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")
    before = dict(manager.tiles.tiles)

    assert manager._app.tiles.can_make_room()
    manager._app.tiles.make_room()

    rects = _rects(manager)
    assert not _overlapping(rects)
    assert rects["A"] == pytest.approx(Rect(250, 100, 450, 200))
    assert not manager._app.tiles.can_make_room()

    manager.cmd_undo_grid()
    assert manager.tiles.tiles == before


def test_room_made_with_too_little_asks_to_arrange(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 1000, 500), B=(400, 100, 600, 200))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")
    question = _question(mocker, is_arranged=True)

    manager._app.tiles.make_room()

    question.assert_called_once()
    assert not _overlapping(_rects(manager))


def test_room_made_with_too_little_and_asking_off_arranges_at_once(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 1000, 500), B=(400, 100, 600, 200))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")
    PlaylistSettings().set("playlist/tile_ask_arrange", False)
    question = _question(mocker)

    manager._app.tiles.make_room()

    question.assert_not_called()
    assert not _overlapping(_rects(manager))
    # one step back, as Arrange Tiles is
    manager.cmd_undo_grid()
    assert _overlapping(_rects(manager))


def test_room_made_with_dont_ask_again_ticked_stops_asking(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 1000, 500), B=(400, 100, 600, 200))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")
    # the playlist's own, so that it is the playlist's that is turned off
    # here, the saved setting being left alone
    PlaylistSettings().set("playlist/tile_ask_arrange", True)
    saved = mocker.patch.object(Settings(), "set")
    question = _question(mocker, is_arranged=True, is_ticked=True)

    manager._app.tiles.make_room()

    assert not _overlapping(_rects(manager))
    saved.assert_called_once_with("playlist/tile_ask_arrange", False)

    # over the other again: arranged with no question
    manager.tiles.set_rect("A", Rect(0, 0, 1000, 500), 1000, 500)
    manager._app.tiles.make_room()

    question.assert_called_once()
    assert not _overlapping(_rects(manager))


def test_a_tile_locked_is_kept_in_the_grid_state_and_can_be_undone(mocker):
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 300, 200), B=(200, 100, 500, 300))
    manager._app.active_block.block = manager._ctx.video_blocks.by_video_id("A")
    assert manager._app.tiles.can_lock()

    manager._app.tiles.toggle_lock()

    assert manager._app.tiles.is_locked()
    assert list(manager.tiles.tiles) == ["B", "A"]

    loaded = _manager({"A": 2.0, "B": 2.0})
    mocker.patch.object(loaded, "_render_video_grid")
    state = manager.grid_state()
    loaded.set_grid_state(GridState.model_validate(state.model_dump(mode="json")))
    assert loaded.tiles.locked == {"A"}

    manager.cmd_undo_grid()
    assert not manager._app.tiles.is_locked()
    assert list(manager.tiles.tiles) == ["A", "B"]


def test_tiles_arranged_leave_a_locked_one_where_it_is():
    manager = _manager({"A": 2.0, "B": 2.0, "C": 2.0})
    _free(manager, A=(600, 0, 1000, 500), B=(0, 0, 200, 100), C=(700, 300, 900, 400))
    manager.tiles.set_locked("A", True)
    manager._tiled.crop = 0

    manager._app.tiles.arrange()

    rects = _rects(manager)
    _approx(rects["A"], (600, 0, 1000, 500))
    assert not _overlapping(rects)
    # the others in the room left of it, one above the other, against it:
    # the room they leave at the window's edge
    _approx(rects["B"], (100, 0, 600, 250))
    _approx(rects["C"], (100, 250, 600, 500))
    assert list(manager.tiles.tiles)[-1] == "A"


def test_leaving_free_tiles_lets_go_of_the_locks():
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 300, 200))
    manager.tiles.set_locked("A", True)

    manager._tiled.let_go()

    assert manager.tiles.locked == set()


def test_tiles_arranged_with_no_room_left_by_the_locked_ones_are_all_arranged():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 1000, 500), B=(100, 100, 300, 200))
    manager.tiles.set_locked("A", True)

    manager._app.tiles.arrange()

    rects = _rects(manager)
    assert not _overlapping(rects)
    assert rects["B"].width > 300


def test_a_locked_video_reopened_elsewhere_is_still_locked():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 400, 200), B=(500, 0, 900, 200))
    manager.tiles.set_locked("B", True)
    place = manager.place_of("B")
    manager.tiles.remove("B")
    manager.tiles.set_rect("A", Rect(400, 0, 800, 200), 1000, 500)

    manager._kind.put_back("B", place)

    assert manager.tiles.locked == {"B"}
    assert not _overlapping(_rects(manager))


# --- Fill Space, Fit Tile to Video ---


def test_fill_space_makes_a_tile_as_big_as_the_room_around_it_once():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(600, 100, 800, 300))

    assert manager._app.tiles.can_fill_space("B")

    manager._app.tiles.fill_space("B")

    _approx(_rects(manager)["B"], (500, 0, 1000, 500))
    _approx(_rects(manager)["A"], (0, 0, 500, 500))
    # no room left: again, nothing changes
    assert not manager._app.tiles.can_fill_space("B")
    manager._app.tiles.fill_space("B")
    _approx(_rects(manager)["B"], (500, 0, 1000, 500))


def test_fill_space_can_be_undone():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(600, 100, 800, 300))
    manager._app.tiles.fill_space("B")

    manager.cmd_undo_grid()

    _approx(_rects(manager)["B"], (600, 100, 800, 300))


def test_a_tile_with_no_room_around_it_or_locked_cannot_be_filled():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 500, 500), B=(500, 0, 1000, 500))

    assert not manager._app.tiles.can_fill_space("A")

    _free(manager, A=(0, 0, 500, 500), B=(600, 100, 800, 300))
    manager._app.tiles.set_locked("B", True)

    assert not manager._app.tiles.can_fill_space("B")
    manager._app.tiles.fill_space("B")
    _approx(_rects(manager)["B"], (600, 100, 800, 300))


def test_a_tile_fit_to_its_video_loses_the_bars_beside_the_picture():
    manager = _manager({"A": 16 / 9, "B": None})
    _free(manager, A=(0, 0, 500, 500), B=(600, 100, 800, 300))

    assert manager._app.tiles.can_fit_to_video("A")
    # its video's shape not known yet
    assert not manager._app.tiles.can_fit_to_video("B")

    manager._app.tiles.fit_to_video("A")

    _approx(_rects(manager)["A"], (0, 109.4, 500, 390.6))
    assert not manager._app.tiles.can_fit_to_video("A")

    manager.cmd_undo_grid()

    _approx(_rects(manager)["A"], (0, 0, 500, 500))


def test_tiles_arranged_go_all_round_a_locked_one():
    shapes = {"A": 2.0, "B": 16 / 9, "C": 16 / 9, "D": 16 / 9, "E": 16 / 9}
    manager = _manager(shapes)
    _free(
        manager,
        A=(350, 150, 650, 350),
        B=(0, 0, 160, 90),
        C=(800, 0, 960, 90),
        D=(0, 400, 160, 490),
        E=(800, 400, 960, 490),
    )
    manager.tiles.set_locked("A", True)

    manager._app.tiles.arrange()

    rects = _rects(manager)
    _approx(rects["A"], (350, 150, 650, 350))
    assert not _overlapping(rects)
    # not all in the biggest room on one side of it: some on its left, and
    # some on its right
    others = [rects[i] for i in "BCDE"]
    assert any(r.right <= 350 + 0.5 for r in others)
    assert any(r.left >= 650 - 0.5 for r in others)
    # each picture cut by no more than the limit
    for video_id in "BCDE":
        r = rects[video_id]
        stretch = (r.width / r.height) / shapes[video_id]
        assert 1 - min(stretch, 1 / stretch) <= 0.2 + 1e-6


def test_crop_limit_is_20_by_default_and_kept_in_the_grid_state(mocker):
    manager = _manager({"A": 2.0})
    _free(manager, A=(0, 0, 400, 200))
    assert manager._tiled.crop == 20
    manager._tiled.crop = 5

    state = GridState.model_validate(manager.grid_state().model_dump(mode="json"))
    loaded = _manager({"A": 2.0})
    mocker.patch.object(loaded, "_render_video_grid")
    loaded.set_grid_state(state)

    assert loaded._tiled.crop == 5
    assert loaded.asks["is_tile_crop"](5)


def test_crop_limit_set_arranges_again_tiles_as_arrange_left_them():
    shapes = {"A": 16 / 9, "B": 3 / 4, "C": 16 / 9}
    manager = _manager(shapes)
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90), C=(100, 300, 250, 390))
    manager._tiled.crop = 0
    manager._app.tiles.arrange()
    exact = _rects(manager)

    manager.cmd_set_tile_crop(50)

    assert manager._tiled.crop == 50
    assert _covered(_rects(manager)) > _covered(exact)

    manager.cmd_undo_grid()
    assert manager._tiled.crop == 0
    assert _rects(manager) == exact


def test_crop_limit_set_leaves_tiles_moved_since_where_they_are():
    manager = _manager({"A": 2.0, "B": 2.0})
    _free(manager, A=(0, 0, 200, 100), B=(700, 300, 900, 400))
    before = dict(manager.tiles.tiles)

    manager.cmd_set_tile_crop(0)

    assert manager.tiles.tiles == before


def test_tiles_arranged_round_a_locked_one_again_stay_where_they_are():
    shapes = {"A": 2.0, "B": 16 / 9, "C": 9 / 16, "D": 4 / 3, "E": 16 / 9, "F": 1.0}
    manager = _manager(shapes)
    _free(
        manager,
        A=(300, 150, 700, 350),
        B=(0, 0, 140, 80),
        C=(800, 20, 940, 100),
        D=(100, 400, 240, 480),
        E=(750, 380, 890, 460),
        F=(400, 0, 540, 80),
    )
    manager.tiles.set_locked("A", True)

    manager._app.tiles.arrange()
    arranged = _rects(manager)
    manager._app.tiles.arrange()

    assert _rects(manager) == arranged


def test_reorder_to_fit_arranges_again_tiles_as_arrange_left_them():
    shapes = {"A": 2.0, "B": 9 / 16, "C": 16 / 9, "D": 9 / 16, "E": 16 / 9}
    manager = _manager(shapes)
    _free(
        manager,
        A=(300, 0, 700, 500),
        B=(0, 0, 140, 80),
        C=(800, 20, 940, 100),
        D=(100, 400, 240, 480),
        E=(750, 380, 890, 460),
    )
    manager.tiles.set_locked("A", True)
    manager._app.tiles.arrange()
    kept = _rects(manager)

    manager.cmd_switch_is_grid_reorder()

    assert manager._flow.layout.is_reordered
    reordered = _rects(manager)
    assert reordered != kept
    _approx(reordered["A"], (300, 0, 700, 500))
    assert not _overlapping(reordered)
    # arranged again: the same
    manager._app.tiles.arrange()
    assert _rects(manager) == reordered

    manager.cmd_undo_grid()
    assert not manager._flow.layout.is_reordered
    assert _rects(manager) == kept


def test_crop_limit_from_the_settings_arranges_again_as_from_the_menu():
    shapes = {"A": 16 / 9, "B": 3 / 4, "C": 16 / 9}
    manager = _manager(shapes)
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90), C=(100, 300, 250, 390))
    manager._app.tiles.arrange()
    from_menu = _manager(shapes)
    _free(from_menu, A=(0, 0, 150, 90), B=(500, 0, 650, 90), C=(100, 300, 250, 390))
    from_menu._app.tiles.arrange()

    assert manager.apply_grid_config(
        manager.grid_state().model_copy(update={"tile_crop": 0})
    )
    from_menu.cmd_set_tile_crop(0)

    assert manager._tiled.crop == 0
    assert _rects(manager) == _rects(from_menu)
    for video_id, rect in _rects(manager).items():
        assert rect.width / rect.height == pytest.approx(shapes[video_id])


def test_both_arrange_settings_from_the_settings_arrange_again_once(mocker):
    shapes = {"A": 16 / 9, "B": 3 / 4, "C": 16 / 9}
    manager = _manager(shapes)
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90), C=(100, 300, 250, 390))
    manager._app.tiles.arrange()
    arrange = mocker.spy(manager._tiled.arranger, "arrange")
    changed = mocker.Mock()
    manager.layout_changed.connect(changed)

    assert manager.apply_grid_config(
        manager.grid_state().model_copy(update={"tile_crop": 0, "is_reordered": True})
    )

    assert (manager._tiled.crop, manager._flow.layout.is_reordered) == (0, True)
    arrange.assert_called_once()
    # the editor shown where the tiles went
    changed.assert_called()


def _mosaic(shapes, **rects):
    """Mosaic, from Free Tiles with these tiles: arranged."""

    manager = _manager(shapes)
    _free(manager, **rects)
    manager.cmd_set_grid_mode(GridMode.MOSAIC)
    return manager


def _by_hand(manager, video_id, rect):
    """A tile moved, or sized, by hand and let go, as Edit Tiles or a drag
    does it."""

    manager.begin_grid_change()
    _held_at(manager, video_id, rect)
    manager.end_grid_change()


def _held_at(manager, video_id, rect, is_pulled=False):
    """A tile moved, or sized, there by hand: not let go."""

    manager.set_free_tiles({video_id: Rect(*rect)}, 1000, 500, video_id, is_pulled)


def _moved_by(manager, video_id, dx, dy, is_pulled=False):
    """A tile moved that far from where it is, as big as it is: not let
    go. Where it was put."""

    put = _rects(manager)[video_id].moved(dx, dy)
    _held_at(manager, video_id, put, is_pulled)
    return put


ROW = {"A": 16 / 9, "B": 16 / 9, "C": 16 / 9}
SMALL = {
    "A": (0, 0, 150, 90),
    "B": (300, 0, 450, 90),
    "C": (600, 0, 750, 90),
}


def test_in_mosaic_a_tile_held_put_where_it_was_arranges_nothing_anew(monkeypatch):
    manager = _mosaic(ROW, **SMALL)
    manager.begin_grid_change()
    _held_at(manager, "A", (400, 200, 600, 312))
    shown = _rects(manager)

    calls = []
    real = manager._tiled.arranger._arranged_around
    monkeypatch.setattr(
        manager._tiled.arranger,
        "_arranged_around",
        lambda *a, **k: calls.append(1) or real(*a, **k),
    )
    # snapped there again, say
    _held_at(manager, "A", (400, 200, 600, 312))

    assert not calls
    assert _rects(manager) == shown
    manager.end_grid_change()
    assert _rects(manager) == shown


def test_mosaic_from_free_tiles_arranges_them_and_is_undone():
    manager = _manager(ROW)
    _free(manager, **SMALL)

    manager.cmd_set_grid_mode(GridMode.MOSAIC)

    assert manager.grid_state().mode == GridMode.MOSAIC
    assert manager.is_free()
    assert _covered(_rects(manager)) > 0.9 * 1000 * 500
    manager.cmd_undo_grid()
    assert manager.grid_state().mode == GridMode.FREE
    assert _rects(manager)["A"] == pytest.approx(Rect(*SMALL["A"]))


def test_free_tiles_from_mosaic_leaves_them_where_they_are():
    manager = _mosaic(ROW, **SMALL)
    arranged = _rects(manager)

    manager.cmd_set_grid_mode(GridMode.FREE)

    assert _rects(manager) == arranged
    # by hand again: moved, the others stay
    _by_hand(manager, "A", (500, 250, 900, 475))
    assert _rects(manager)["B"] == arranged["B"]


def test_mosaic_from_rows_arranges_the_cells_made_tiles():
    manager = _manager(ROW)
    manager._flow.layout.ids = ["A", "B", "C"]

    manager.cmd_set_grid_mode(GridMode.MOSAIC)

    assert manager.is_mode(GridMode.MOSAIC)
    assert sorted(manager.tiles.tiles) == ["A", "B", "C"]
    assert not _overlapping(_rects(manager))


def test_in_mosaic_a_tile_moved_stays_where_it_is_let_go():
    manager = _mosaic(ROW, **SMALL)
    before = _rects(manager)

    _by_hand(manager, "A", (500, 250, 900, 475))

    rects = _rects(manager)
    # stretched to the window's edge over the room under it, too thin for
    # another, and that right of it, which none took: cut less than the
    # crop limit
    _approx(rects["A"], (500, 250, 1000, 500))
    assert not _overlapping(rects)
    assert _covered(rects) > 0.8 * 1000 * 500
    # one change, the arranging with it
    manager.cmd_undo_grid()
    assert _rects(manager) == before


def test_in_mosaic_a_tile_moved_turns_reorder_to_fit_off():
    manager = _mosaic(ROW, **SMALL)
    manager.cmd_switch_is_grid_reorder()

    _by_hand(manager, "A", (500, 250, 900, 475))

    assert not manager._flow.layout.is_reordered


def test_in_mosaic_a_tile_sized_is_locked_as_made():
    shapes = {"A": 16 / 9, "B": 16 / 9, "C": 16 / 9, "D": 16 / 9}
    manager = _mosaic(
        shapes,
        A=(0, 0, 150, 90),
        B=(300, 0, 450, 90),
        C=(0, 300, 150, 390),
        D=(300, 300, 450, 390),
    )
    even = _rects(manager)
    a = even["A"]
    big = Rect(a.left, a.top, a.left + a.width * 1.6, a.top + a.height * 1.6)

    _by_hand(manager, "A", big)

    rects = _rects(manager)
    # where it was made, over the room under it none took
    _approx(rects["A"], (big.left, big.top, big.right, 500))
    assert not _overlapping(rects)
    assert manager._app.tiles.is_locked("A")

    # arranged again: where it was made, as big, or giving a little
    manager._app.tiles.arrange()
    rects = _rects(manager)
    assert (rects["A"].left, rects["A"].top) == pytest.approx((big.left, big.top))
    assert 0.85 <= rects["A"].width / big.width <= 1.15
    assert not _overlapping(rects)

    # let go of: as any other
    manager._app.tiles.set_locked("A", False)
    manager._app.tiles.arrange()
    areas = [r.width * r.height for r in _rects(manager).values()]
    assert areas == pytest.approx([areas[0]] * 4)


def test_in_mosaic_a_video_closed_leaves_no_gap():
    manager = _mosaic(ROW, **SMALL)

    del manager._ctx.video_blocks.blocks["B"]
    manager._reconcile_layout()

    rects = _rects(manager)
    assert set(rects) == {"A", "C"}
    # side by side, as wide as the window
    assert rects["A"].width + rects["C"].width == pytest.approx(1000)


def test_in_mosaic_a_tile_locked_or_let_go_moves_nothing():
    manager = _mosaic(ROW, **SMALL)
    before = _rects(manager)

    manager._app.tiles.set_locked("B", True)
    assert _rects(manager) == before
    manager._app.tiles.set_locked("B", False)
    assert _rects(manager) == before


def test_in_mosaic_hand_sizing_actions_are_off():
    manager = _mosaic(ROW, **SMALL)
    manager._active_id = lambda: "A"

    assert not manager._app.tiles.can_fill_space()
    assert not manager._app.tiles.can_fit_to_video()
    assert not manager._app.tiles.can_make_room()


def test_in_mosaic_shapes_coming_in_together_are_arranged_for_once():
    manager = _mosaic({"A": 16 / 9, "B": None, "C": None}, **SMALL)
    manager._tiled.arranger._unshaped = {"B", "C"}
    arrange = Mock(wraps=manager._tiled.arranger.arrange)
    manager._tiled.arranger.arrange = arrange

    for video_id in ("B", "C"):
        manager._ctx.video_blocks.by_video_id(video_id).picture_shape = 1.0
        manager.fit_to_shapes()
    _arranged_when_due(manager)

    arrange.assert_called_once()


def test_in_mosaic_the_window_resized_arranges_them_as_it_goes():
    manager = _mosaic(ROW, **SMALL)

    for width in (900, 800):
        manager._keep_parent.resize(width, 500)
        manager._tiled.cells_in(width, 500)

        # at once, each size, as Arrange would
        rects = manager.tiles.rects(width, 500)
        assert not _overlapping(rects)
        assert all(r.right <= width + 0.5 for r in rects.values())
        manager._app.tiles.arrange()
        assert _same_rects(manager.tiles.rects(width, 500), rects)

    # and once more when done, for Reorder to Fit
    _arranged_when_due(manager)
    assert _same_rects(manager.tiles.rects(800, 500), rects)
    # the same size: not again
    manager._tiled.cells_in(800, 500)
    assert not manager._tiled.arranger._arrange_timer.isActive()


def test_in_mosaic_with_reorder_to_fit_the_window_resized_is_reordered_once_done():
    manager = _mosaic({"A": 16 / 9, "B": 9 / 16, "C": 16 / 9}, **SMALL)
    manager.cmd_switch_is_grid_reorder()
    arrange = Mock(wraps=manager._tiled.arranger.arrange)
    manager._tiled.arranger.arrange = arrange

    manager._keep_parent.resize(800, 500)
    manager._tiled.cells_in(800, 500)
    # as it goes, in the order they are in, which may be quick
    arrange.assert_called_once_with(
        is_reordered=False,
        cache=manager._tiled.arranger._resize_cache,
        is_resizing=True,
    )

    _arranged_when_due(manager)
    # once done, reordered
    assert not arrange.call_args.args
    assert "is_reordered" not in arrange.call_args.kwargs


def test_in_mosaic_the_others_make_room_as_a_tile_is_moved():
    manager = _mosaic(ROW, **SMALL)
    start = _rects(manager)

    manager.begin_grid_change()
    for left in (300, 400, 500):
        _held_at(manager, "A", (left, 250, left + 400, 475))
        shown = _rects(manager)
        # each time: A where the hand has it
        assert shown["A"] == Rect(left, 250, left + 400, 475)

    # far from where it started: the others round where it would land
    landing = manager.free_tile_landing()
    others = {i: rect for i, rect in shown.items() if i != "A"}
    assert others != {i: start[i] for i in others}
    assert not _overlapping({**others, "A": landing})

    manager.end_grid_change()
    # let go, it lands there, the others as shown
    assert _rects(manager) == {**others, "A": landing}
    manager.cmd_undo_grid()
    assert _rects(manager) == start


def test_in_mosaic_the_others_stay_till_the_tile_held_is_a_step_away(mocker):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_pull", TilePull.OFF)
    start = _rects(manager)
    settled = Mock()
    manager.tiles_settled.connect(settled)

    manager.begin_grid_change()
    put = _moved_by(manager, "A", 20, 10)

    # a little: A where it is put, the others as they were
    assert _rects(manager) == {**start, "A": put}
    assert manager._tiled.arranger._rest_timer.isActive()
    settled.assert_not_called()

    # held still a moment: arranged round it
    manager._tiled.arranger._rest_timer.stop()
    manager._tiled.arranger._settle_rested()
    rested = _rects(manager)
    assert rested["A"] == put
    assert {i: rested[i] for i in "BC"} != {i: start[i] for i in "BC"}
    settled.assert_called_once()

    # a little again: as they are
    put = _moved_by(manager, "A", 10, 0)
    assert _rects(manager) == {**rested, "A": put}
    # a step away: at once
    put = _moved_by(manager, "A", 300, 100)
    assert not manager._tiled.arranger._rest_timer.isActive()
    assert {i: _rects(manager)[i] for i in "BC"} != {i: rested[i] for i in "BC"}
    manager.end_grid_change()
    assert not manager._tiled.arranger._rest_timer.isActive()


def test_in_mosaic_a_tile_moved_a_little_and_let_go_has_the_others_round_it(mocker):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_pull", TilePull.OFF)

    manager.begin_grid_change()
    _moved_by(manager, "A", 20, 10)
    landing = manager.free_tile_landing()
    manager.end_grid_change()

    rects = _rects(manager)
    assert rects["A"] == landing
    assert not _overlapping(rects)
    assert not manager._tiled.arranger._rest_timer.isActive()


@pytest.mark.parametrize(
    ("pull", "is_pulled", "lands_at_edge"),
    [
        (TilePull.NEAR, True, True),
        (TilePull.FAR, True, True),
        (TilePull.OFF, True, False),
        # by keys, or with Alt held
        (TilePull.NEAR, False, False),
    ],
)
def test_in_mosaic_a_tile_moved_lands_against_the_edge_it_is_near(
    mocker, pull, is_pulled, lands_at_edge
):
    shapes = dict.fromkeys("ABCDEF", 16 / 9)
    manager = _mosaic(shapes, **dict.fromkeys(shapes, (0, 0, 150, 90)))
    PlaylistSettings().set("playlist/tile_pull", pull)
    a = _rects(manager)["A"]
    # 120 off the left edge, in the middle down
    put = Rect(120, 250 - a.height / 2, 120 + a.width, 250 + a.height / 2)

    manager.begin_grid_change()
    _held_at(manager, "A", put, is_pulled)
    # where the hand has it, to land elsewhere
    assert _rects(manager)["A"] == put
    landing = manager.free_tile_landing()
    manager.end_grid_change()

    assert _rects(manager)["A"] == landing
    assert (landing.left == 0) == lands_at_edge
    assert landing.width == pytest.approx(a.width)
    if not lands_at_edge:
        assert landing.left == pytest.approx(120)


def test_in_mosaic_a_tile_is_not_pulled_onto_a_locked_one():
    shapes = dict.fromkeys("ABCDEF", 16 / 9)
    manager = _mosaic(shapes, **dict.fromkeys(shapes, (0, 0, 150, 90)))
    a = _rects(manager)["A"]
    # along the left edge, where A would land
    manager.tiles.set_rect("B", Rect(0, 0, 100, 500), 1000, 500)
    manager._app.tiles.set_locked("B", True)
    put = Rect(120, 250 - a.height / 2, 120 + a.width, 250 + a.height / 2)

    manager.begin_grid_change()
    _held_at(manager, "A", put, is_pulled=True)

    assert manager.free_tile_landing().left == pytest.approx(120)
    manager.cancel_grid_change()


@pytest.mark.parametrize("is_animated", [True, False])
def test_in_mosaic_the_others_slide_to_their_places_if_animated(mocker, is_animated):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_animate", is_animated)
    glide = mocker.patch.object(manager._grid, "glide")
    held = manager._ctx.video_blocks.by_video_id("A")

    manager.begin_grid_change()
    _held_at(manager, "A", (500, 250, 900, 475))
    # all but the one held, which is where the hand has it
    assert glide.call_args_list == ([mocker.call([held])] if is_animated else [])

    manager.end_grid_change()
    # let go, it slides to where it lands too
    assert glide.call_count == (2 if is_animated else 0)
    if is_animated:
        assert glide.call_args == mocker.call([])


def test_in_mosaic_a_video_in_a_window_of_its_own_jumps_to_its_place(mocker):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_animate", True)
    glide = mocker.patch.object(manager._grid, "glide")
    held = manager._ctx.video_blocks.by_video_id("A")
    native = manager._ctx.video_blocks.by_video_id("B")
    native.has_native_surface = lambda: True

    manager.begin_grid_change()
    _held_at(manager, "A", (500, 250, 900, 475))
    # resized on the way, it would be shown stretched
    assert glide.call_args == mocker.call([held, native])

    manager.end_grid_change()
    assert glide.call_args == mocker.call([native])


def test_with_no_tile_held_none_would_land():
    manager = _mosaic(ROW, **SMALL)

    assert manager.free_tile_landing() is None
    _by_hand(manager, "A", (500, 250, 900, 475))
    assert manager.free_tile_landing() is None


def test_a_tile_moved_and_put_back_with_esc_leaves_them_all_as_they_were():
    manager = _mosaic(ROW, **SMALL)
    start = _rects(manager)

    manager.begin_grid_change()
    _held_at(manager, "A", (500, 250, 900, 475))
    manager.cancel_grid_change()

    assert _rects(manager) == start


def test_in_mosaic_the_others_make_room_as_a_tile_is_sized():
    manager = _mosaic(ROW, **SMALL)
    start = _rects(manager)
    a = start["A"]

    manager.begin_grid_change()
    _held_at(manager, "A", (a.left, a.top, a.right - 200, a.bottom - 112.5))

    shown = _rects(manager)
    assert shown["B"] != start["B"]
    assert not _overlapping(shown)
    manager.cancel_grid_change()


def test_with_no_room_left_the_others_stay_as_last_shown():
    manager = _mosaic(ROW, **SMALL)

    manager.begin_grid_change()
    _held_at(manager, "A", (0, 0, 700, 400))
    shown = _rects(manager)
    # as big as the window: none for the others
    _held_at(manager, "A", (0, 0, 1000, 500))

    for video_id in ("B", "C"):
        assert _rects(manager)[video_id] == shown[video_id]
    manager.end_grid_change()
    # let go, arranged anew
    assert not _overlapping(_rects(manager))


def test_in_mosaic_there_are_no_size_steps():
    manager = _mosaic(ROW, **SMALL)
    # made bigger in Fit Shapes, say
    manager._flow.layout.sizes = {"A": 2}

    assert not manager.is_grid_cell_sizable()
    assert not manager.is_grid_sized()
    assert not manager.is_grid_cell_sized("A")


def _cut(rect, shape) -> float:
    # how much of a picture of this shape its tile cuts
    stretch = rect.width / rect.height / shape
    return 1 - min(stretch, 1 / stretch)


def test_tiles_from_the_settings_are_where_the_cells_were_by_the_old_options():
    shapes = {"A": 16 / 9, "B": 9 / 16, "C": 16 / 9, "D": 9 / 16}
    manager = _manager(shapes)
    manager.cmd_set_grid_mode(GridMode.AUTO_SHAPES)
    manager._flow.layout.ids = list(shapes)
    cells = dict(manager._flow.boxes_in(1000, 500))
    # which would lay them out in another order
    config = manager.grid_state().model_copy(
        update={"mode": GridMode.FREE, "is_reordered": True}
    )

    assert manager.apply_grid_config(config)

    assert manager.tiles.tiles == cells
    # for when Free Tiles is left
    assert manager._flow.layout.is_reordered


def test_mosaic_from_the_settings_with_a_new_crop_limit_arranges_once(mocker):
    manager = _manager(ROW)
    _free(manager, **SMALL)
    manager._app.tiles.arrange()
    arrange = mocker.spy(manager._tiled.arranger, "arrange")

    assert manager.apply_grid_config(
        manager.grid_state().model_copy(
            update={"mode": GridMode.MOSAIC, "tile_crop": 0}
        )
    )

    assert manager._tiled.crop == 0
    arrange.assert_called_once()


def test_mosaic_from_rows_tells_of_the_new_layout_once():
    manager = _manager(ROW)
    manager._flow.layout.ids = ["A", "B", "C"]
    changed = Mock()
    manager.layout_changed.connect(changed)

    manager.cmd_set_grid_mode(GridMode.MOSAIC)

    changed.assert_called_once()


def test_in_mosaic_a_video_reopened_is_arranged_with_the_others(mocker):
    manager = _mosaic(ROW, **SMALL)
    # left on from Free Tiles
    PlaylistSettings().set("playlist/tile_overlap", TileOverlap.ON)
    place = manager.place_of("B")
    manager.tiles.remove("B")
    manager._tiled.arranger.arrange()

    manager._kind.put_back("B", place)

    rects = _rects(manager)
    assert set(rects) == {"A", "B", "C"}
    assert not _overlapping(rects)


def test_in_mosaic_a_locked_video_reopened_goes_back_the_others_around_it():
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("B", True)
    locked = _rects(manager)["B"]
    place = manager.place_of("B")
    manager.tiles.remove("B")
    manager._tiled.arranger.arrange()

    manager._kind.put_back("B", place)

    rects = _rects(manager)
    assert rects["B"] == locked
    assert "B" in manager.tiles.locked
    assert not _overlapping(rects)


def test_in_mosaic_shuffled_they_are_arranged_in_the_new_order(mocker):
    shapes = {"A": 16 / 9, "B": 9 / 16, "C": 16 / 9}
    manager = _mosaic(shapes, **SMALL)
    manager._flow.layout.is_reordered = True
    mocker.patch(
        "gridplayer.utils.layout.free_tiles.random.shuffle",
        side_effect=lambda ids: ids.reverse(),
    )

    manager.cmd_shuffle_layout()

    rects = _rects(manager)
    assert not _overlapping(rects)
    # each tile its own video's shape, within the crop limit
    for video_id, rect in rects.items():
        assert _cut(rect, shapes[video_id]) <= 0.2 + 1e-6
    # kept in the order shuffled
    assert not manager._flow.layout.is_reordered


def test_in_mosaic_a_video_put_in_anothers_tile_is_arranged_for_its_shape():
    manager = _mosaic(ROW, **SMALL)
    blocks = manager._ctx.video_blocks
    block = blocks.by_video_id("B")

    def set_video(_video):
        block.video_id, block.picture_shape = "D", None

    def reindex(_block):
        blocks.blocks = {b.video_id: b for b in blocks.blocks.values()}

    block.set_video = set_video
    blocks.reindex = reindex
    manager.forget_grid_changes = lambda: None

    manager._replace_cell_video(block, ["d.mp4"])
    block.picture_shape = 9 / 16
    manager.fit_to_shapes()
    _arranged_when_due(manager)

    rect = _rects(manager)["D"]
    assert _cut(rect, 9 / 16) <= 0.2 + 1e-6


def test_in_mosaic_tiles_loaded_from_another_size_are_arranged_again():
    manager = _mosaic(ROW, **SMALL)
    state = manager.grid_state()
    manager._keep_parent.resize(800, 500)
    manager._tiled.cells_in(800, 500)

    # as undo or a playlist puts it back
    manager._load_grid_state(state)
    manager._tiled.cells_in(800, 500)

    assert manager._tiled.arranger._arranged_at == (800, 500)
    assert manager.tiles.is_page_size(800, 500)


def test_a_shape_come_in_after_arrange_is_fitted_if_a_tile_is_moved_first():
    manager = _manager({"A": 16 / 9, "B": None})
    _free(manager, A=(0, 0, 150, 90), B=(500, 0, 650, 90))
    manager._app.tiles.arrange()

    manager._ctx.video_blocks.by_video_id("B").picture_shape = 9 / 16
    manager.fit_to_shapes()
    # no longer as Arrange left them, before it is due
    manager.set_free_tiles({"A": Rect(0, 0, 200, 112.5)}, 1000, 500)
    _arranged_when_due(manager)

    rect = _rects(manager)["B"]
    assert rect.width / rect.height == pytest.approx(9 / 16)


def test_in_mosaic_a_tile_let_go_of_is_not_arranged_again_after():
    manager = _mosaic(ROW, **SMALL)
    manager.begin_grid_change()
    _held_at(manager, "A", (400, 200, 600, 312))
    # a shape came in, or the window was resized, as it went
    manager._tiled.arranger._arrange_timer.start()

    manager.end_grid_change()

    assert not manager._tiled.arranger._arrange_timer.isActive()


def test_in_mosaic_a_tile_sized_keeps_the_others_order_and_reorder_goes_off(mocker):
    manager = _mosaic(ROW, **SMALL)
    manager._flow.layout.is_reordered = True
    arrange = mocker.spy(arranger_module, "arrange_around")
    a = _rects(manager)["A"]

    manager.begin_grid_change()
    _held_at(manager, "A", (a.left, a.top, a.right + 100, a.bottom + 56.25))

    # as it goes, in the order they are in
    assert arrange.call_args.args[7] is False
    manager.end_grid_change()
    # and so after: as moved
    assert not manager._flow.layout.is_reordered


def test_in_mosaic_with_no_room_for_the_others_no_landing_is_shown():
    manager = _mosaic(ROW, **SMALL)

    manager.begin_grid_change()
    _held_at(manager, "A", (0, 0, 1000, 495))

    # let go, all are arranged anew: where it lands is not known
    assert not manager._tiled.arranger._holding.has_room
    assert manager.free_tile_landing() is None


@pytest.mark.parametrize("is_auto_lock", [True, False])
def test_in_mosaic_a_tile_let_go_is_locked_if_told(mocker, is_auto_lock):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_auto_lock", is_auto_lock)

    manager.begin_grid_change()
    _moved_by(manager, "A", 300, 200)
    manager.end_grid_change()

    assert manager._app.tiles.is_locked("A") == is_auto_lock


def test_in_mosaic_a_tile_sized_by_hand_is_locked_at_that_size(mocker):
    manager = _mosaic(ROW, **SMALL)
    PlaylistSettings().set("playlist/tile_auto_lock", False)

    _by_hand(manager, "A", (0, 0, 600, 337.5))

    assert manager._app.tiles.is_locked("A")
    assert _rects(manager)["A"] == pytest.approx(Rect(0, 0, 600, 337.5))


def test_in_mosaic_a_locked_tile_is_moved_by_hand_and_stays_locked():
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("A", True)
    was = _rects(manager)["A"]

    _by_hand(manager, "A", (500, 250, 900, 475))
    rects = _rects(manager)

    assert rects["A"] != was
    assert manager._app.tiles.is_locked("A")
    # the others around where it went, not where it was
    assert not _overlapping(rects)
    others = {i: r for i, r in rects.items() if i != "A"}
    assert any(r.overlaps(was) for r in others.values())


def test_all_the_tiles_unlocked_at_once_can_be_undone():
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("A", True)
    manager._app.tiles.set_locked("B", True)
    assert manager._app.tiles.has_locked()

    manager._app.tiles.unlock_all()
    assert not manager._app.tiles.has_locked()

    manager.cmd_undo_grid()
    assert manager._app.tiles.is_locked("A")
    assert manager._app.tiles.is_locked("B")


def _resized(manager, width, height):
    manager._keep_parent.resize(width, height)
    manager._tiled.cells_in(width, height)
    return manager.tiles.rects(width, height)


@pytest.mark.parametrize("other", [(800, 500), (500, 900), (1400, 500)])
def test_in_mosaic_a_locked_tile_is_as_big_again_with_the_window(other):
    manager = _mosaic(ROW, **SMALL)
    _by_hand(manager, "A", (0, 0, 600, 337.5))
    manager._app.tiles.set_locked("A", True)
    locked = _rects(manager)["A"]

    back = []
    for _ in range(3):
        _resized(manager, *other)
        _arranged_when_due(manager)
        back.append(_resized(manager, 1000, 500)["A"])
        _arranged_when_due(manager)

    # not a little smaller each time: as it was put, or giving a little
    assert all(rect == pytest.approx(back[0]) for rect in back)
    assert (back[0].left, back[0].top) == pytest.approx((locked.left, locked.top))
    assert 0.85 <= back[0].width / locked.width <= 1.15
    assert not _overlapping(manager.tiles.rects(1000, 500))


def test_where_a_locked_tile_was_put_is_saved():
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("A", True)
    locked = _rects(manager)["A"]
    _resized(manager, 800, 500)

    state = GridState.model_validate(manager.grid_state().model_dump(mode="json"))
    assert [home.video_id for home in state.locked_homes] == ["A"]

    manager._load_grid_state(state)
    assert _resized(manager, 1000, 500)["A"] == pytest.approx(locked)


@pytest.mark.parametrize("sized", ["A", "D", "F"])
def test_in_mosaic_no_tile_is_flipped_to_and_fro_as_the_window_is_resized(sized):
    # one sized by hand, so locked: no tile gone far from where it was, and
    # back there at the next step
    shapes = dict.fromkeys("ABCDEF", 16 / 9)
    manager = _mosaic(
        shapes, **{i: (n * 160, 0, n * 160 + 150, 84) for n, i in enumerate("ABCDEF")}
    )
    a = _rects(manager)[sized]
    _by_hand(manager, sized, (a.left, a.top, a.left + 450, a.top + 253))

    steps = []
    for width in [*range(1000, 480, -20), *range(500, 1020, 20)]:
        rects = _resized(manager, width, 500)
        steps.append(
            {i: (r.center_x / width, r.center_y / 500) for i, r in rects.items()}
        )

    def away(one, other):
        return max(abs(one[0] - other[0]), abs(one[1] - other[1]))

    flips = [
        i
        for before, now, after in zip(steps, steps[1:], steps[2:])
        for i in now
        if away(before[i], after[i]) < 0.05
        and min(away(now[i], before[i]), away(now[i], after[i])) > 0.2
    ]
    assert not flips


def test_in_mosaic_no_tile_is_moved_again_once_the_resize_is_done():
    shapes = dict.fromkeys("ABCDEF", 16 / 9)
    manager = _mosaic(
        shapes, **{i: (n * 160, 0, n * 160 + 150, 84) for n, i in enumerate("ABCDEF")}
    )

    for width in range(1000, 590, -30):
        shown = _resized(manager, width, 500)
    _arranged_when_due(manager)

    assert _same_rects(manager.tiles.rects(width, 500), shown)


def test_a_locked_tile_from_a_playlist_with_no_homes_stays_in_its_place_in_the_stack(
    mocker,
):
    # not put in front again, in whatever order the locked ones come
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("A", True)
    manager._app.tiles.set_locked("B", True)
    state = manager.grid_state().model_copy(update={"locked_homes": []})
    order = list(manager.tiles.tiles)
    stack = mocker.spy(type(manager.tiles), "stack")

    manager._load_grid_state(state)

    stack.assert_not_called()
    assert list(manager.tiles.tiles) == order
    assert manager.tiles.homes.keys() == {"A", "B"}


def test_in_mosaic_a_locked_tile_moved_is_not_made_smaller_by_arranging_again():
    manager = _locked_in_corner()
    # giving a little, to close a gap
    assert manager._tiled.arranger._gives["A"][1] != 1.0

    manager.begin_grid_change()
    _moved_by(manager, "A", 0, 60)
    manager.end_grid_change()
    moved = _rects(manager)["A"]
    manager._app.tiles.arrange()

    # its home its own size: not the size it gave to, given again
    assert _rects(manager)["A"] == pytest.approx(moved)


def test_in_mosaic_a_locked_tile_let_go_with_no_room_is_home_where_it_went():
    manager = _mosaic(ROW, **SMALL)
    manager._app.tiles.set_locked("A", True)
    manager._app.tiles.set_locked("B", True)
    b = _rects(manager)["B"]

    manager.begin_grid_change()
    _held_at(manager, "A", (0, 0, 1000, 495))
    manager.end_grid_change()
    a = _rects(manager)["A"]
    manager._app.tiles.arrange()

    # not back where none of the others fit, nor the locks let go of
    assert manager.tiles.home_rects(["A"], 1000, 500)["A"] == pytest.approx(a)
    assert _rects(manager)["B"] == pytest.approx(b)
    assert not _overlapping(_rects(manager))


def test_how_the_tiles_were_arranged_as_the_window_was_resized_is_let_go_of():
    # Mosaic left before the resize was done: not kept for the next one
    manager = _manager(ROW)
    _free(manager, **SMALL)
    manager._tiled.arranger._resize_cache = ArrangeCache()

    manager._tiled.arranger._arrange_due()

    assert manager._tiled.arranger._resize_cache is None


def _locked_in_corner():
    # A locked in the top left, giving a little, nothing above it
    shapes = dict.fromkeys("ABCD", 16 / 9)
    manager = _mosaic(
        shapes,
        A=(0, 0, 150, 90),
        B=(300, 0, 450, 90),
        C=(0, 300, 150, 390),
        D=(300, 300, 450, 390),
    )
    _by_hand(manager, "A", (0, 0, 600, 337.5))
    manager._app.tiles.arrange()
    return manager


def test_in_mosaic_a_locked_tile_moved_off_an_edge_slides_back_as_big_as_it_is():
    manager = _locked_in_corner()
    a = _rects(manager)["A"]

    # nothing above it put there: to the top, not stretched there
    _by_hand(manager, "A", a.moved(0, 60))

    assert tuple(_rects(manager)["A"]) == pytest.approx(tuple(a))
    assert not _overlapping(_rects(manager))


@pytest.mark.parametrize("is_auto_lock", [True, False])
def test_in_mosaic_a_tile_moved_keeps_its_size_if_locked_once_let_go(
    mocker, is_auto_lock
):
    manager = _locked_in_corner()
    manager._app.tiles.set_locked("A", False)
    PlaylistSettings().set("playlist/tile_auto_lock", is_auto_lock)
    a = _rects(manager)["A"]

    _by_hand(manager, "A", a.moved(0, 60))

    moved = _rects(manager)["A"]
    if is_auto_lock:
        assert tuple(moved) == pytest.approx(tuple(a))
    else:
        # stretched over the room it left, arranged again later anyway
        assert (moved.top, moved.bottom) == pytest.approx((0, a.bottom + 60))


@pytest.mark.parametrize(
    "part",
    [
        arranger_module,
        fixed_module,
        flow_module,
        history_module,
        kind_module,
        tiled_module,
    ],
)
def test_a_part_of_the_grid_uses_no_private_name_but_its_own(part):
    """As a part of a video block."""

    assert private_names_of_others(inspect.getsource(part)) == []
