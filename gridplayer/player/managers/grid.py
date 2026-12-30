import contextlib
import random
from collections.abc import Callable, Generator, Iterable, Mapping
from typing import Any, NamedTuple

from PyQt6 import sip
from PyQt6.QtCore import QPoint, QRect, pyqtSignal
from PyQt6.QtGui import QRegion
from PyQt6.QtWidgets import QWidget

from gridplayer.models.grid_state import GridCell, GridState
from gridplayer.models.video import Video
from gridplayer.params.settings_bindings import GRID_STATE_ATTR
from gridplayer.params.static import (
    TILED_MODES,
    GridMode,
    TileResize,
)
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.fixed_grid import FixedGrid
from gridplayer.player.managers.flow_grid import FlowGrid
from gridplayer.player.managers.grid_history import GridHistory
from gridplayer.player.managers.grid_kind import GridKind
from gridplayer.player.managers.tiled_grid import TiledGrid
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.drop_zone import DropZone, is_gone
from gridplayer.utils.layout import (
    EVEN,
    FULL_BOX,
    Box,
    CellLayout,
    Layout,
    Weights,
)
from gridplayer.utils.layout.flow_layout import DEFAULT_SHAPE
from gridplayer.utils.layout.free_tiles import FreeTiles, Rect, TilePlace
from gridplayer.utils.layout.lines import (
    GridLines,
    MovableLines,
    fit_weights,
)
from gridplayer.utils.layout.strip import (
    StripLines,
    StripVideos,
    shape_of_strip,
    strip_layout,
    strip_share,
)
from gridplayer.utils.qt import topmost, translate
from gridplayer.widgets.empty_cell import EmptyCell
from gridplayer.widgets.held_place import HeldPlace
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.video_block import VideoBlock


class GridDimensions(NamedTuple):
    cols: int
    rows: int

    @property
    def max_size(self) -> int:
        return self.cols * self.rows


class FreePage(NamedTuple):
    """The tiles of Free Tiles, and where their page is on the screen."""

    tiles: FreeTiles
    rect: QRect


class GridManager(ManagerBase):
    name = "grid"

    warning = pyqtSignal(str)
    layout_changed = pyqtSignal()
    # in Mosaic, the others arranged around a tile held still (see
    # TileArranger)
    tiles_settled = pyqtSignal()
    # what there is to undo or redo
    undo_changed = pyqtSignal()

    connections = (
        ("warning", "dialogs.warning"),
        ("video_blocks.video_count_changed", "forget_grid_changes"),
        ("video_blocks.video_count_changed", "reload_video_grid"),
        ("video_blocks.videos_reloaded", "reload_video_grid"),
        ("layout_changed", "reload_video_grid"),
        ("video_blocks.picture_shape_changed", "fit_to_shapes"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        mode = Settings().get("playlist/grid_mode")
        self._mode = mode
        self._fixed = FixedGrid(self, self._ctx)
        self._flow = FlowGrid(self, self._ctx)
        # the lines between the cells, moved by hand
        self.weights = EVEN
        # in Single Mode, the strip's share of the window, moved by hand
        self._strip_share: float | None = None

        self._tiled = TiledGrid(self, self._ctx)

        # the last lines fit_weights found, and for what: asked for each
        # time the menu is made, to say whether fitting would change them
        self._fitted: tuple[tuple[object, ...], Weights] | None = None

        self._history = GridHistory(self)

        self._add_anchor: QWidget | None = None
        self._reloading = False

        self._grid = CellLayout(self.parent())
        self._grid.laid_out.connect(self._stack_tiles)
        self._grid.laid_out.connect(self._forget_cell_steps)
        # the videos one over another as the tiles were the last time, and
        # those whose overlays were cut where others covered them
        self._stacked: list[VideoBlock] = []
        self._cut: set[VideoBlock] = set()

        self._info_label = EmptyCell(
            message=translate("Main Window", "Drag and drop media files or URLs here"),
            parent=self.parent(),
        )
        # in the Fixed Strip, the place of the video shown big
        self._held_place = HeldPlace(parent=self.parent())
        self._held_place.hide()

    def start(self) -> None:
        self.layout_changed.emit()

    # --- commands / public queries ---

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "set_mode": self.cmd_set_grid_mode,
            "ask_size": self._flow.ask_size,
            "toggle_fit": self._flow.toggle_fit,
            "toggle_match_shapes": self._flow.toggle_match_shapes,
            "toggle_link": self._flow.toggle_link,
            "set_crop": self._flow.set_crop,
            "toggle_reorder": self.cmd_switch_is_grid_reorder,
            "reset_sizes": self.cmd_reset_grid_sizes,
            "reset_cell_size": self.cmd_reset_grid_cell_size,
            "toggle_preallocate": self._fixed.toggle_preallocate,
            "ask_fixed_size": self._fixed.ask_size,
            "shuffle": self.cmd_shuffle_layout,
            "fit_lines": self.cmd_fit_grid_lines,
            "reset_lines": self.cmd_reset_grid_lines,
            "step_cell": self.cmd_step_grid_cell,
            "set_template": self._fixed.set_template,
            "undo": self.cmd_undo_grid,
            "redo": self.cmd_redo_grid,
            "set_tile_crop": self.cmd_set_tile_crop,
            "set_tile_resize": self.cmd_set_tile_resize,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_mode": self.is_mode,
            "get_size": self._flow.size_text,
            "is_fit": lambda: self._flow.layout.is_fit,
            "is_match_shapes": lambda: self._flow.layout.is_match_shapes,
            "is_size_auto": lambda: self._flow.layout.size == 0,
            "is_link": lambda: self._flow.layout.is_linked,
            "is_crop": lambda crop: self._flow.layout.crop == crop,
            "is_reorder": self.is_reordered,
            "is_any_cell_sized": self.is_grid_sized,
            "is_cell_sized": self.is_grid_cell_sized,
            "is_preallocate": lambda: self._fixed.layout.preallocate,
            "get_fixed_size": self._fixed.size_text,
            "can_fit_lines": self.is_grid_lines_fittable,
            "are_lines_moved": self.is_grid_lines_moved,
            "can_step_cell": self.is_grid_cell_steppable,
            "can_size_cell": self.is_grid_cell_sizable,
            "can_shape_cell": self.is_grid_cell_shapable,
            "is_template": self._fixed.is_template,
            "can_undo": self.can_undo,
            "can_redo": self.can_redo,
            "is_free": self.is_free,
            "is_tile_crop": lambda crop: self.tile_crop() == crop,
            "is_tile_resize": lambda resize: self.tile_resize() == resize,
        }

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "step_grid_cell": self.cmd_step_grid_cell,
            "is_grid_cell_steppable": self.is_grid_cell_steppable,
        }

    def is_mode(self, mode: GridMode) -> bool:
        return self._mode == mode

    def is_fixed(self) -> bool:
        return self._mode == GridMode.FIXED

    def is_free(self) -> bool:
        """Tiles of their own: Free Tiles, or Mosaic."""

        return self._mode in TILED_MODES

    def is_reordered(self) -> bool:
        """Whether Reorder to Fit is on."""

        return self._flow.layout.is_reordered

    def free_capacity(self) -> int | None:
        """How many more videos there is room for, None for any number."""

        return self._layout.free_capacity()

    def layout_order(self) -> list[str]:
        """The videos' ids, in the order they are laid out."""

        return self._layout.order()

    def cell_count(self) -> int:
        return self.grid_dimensions.max_size

    def can_undo(self) -> bool:
        return self._history.can_undo()

    def can_redo(self) -> bool:
        return self._history.can_redo()

    def tile_crop(self) -> int:
        return self._tiled.crop

    def tile_resize(self) -> TileResize:
        return self._tiled.layout.resize

    @property
    def _kind(self) -> GridKind:
        """The kind of grid it is now, by its mode."""

        if self._mode in TILED_MODES:
            return self._tiled
        return self._fixed if self._mode == GridMode.FIXED else self._flow

    @property
    def _layout(self) -> Layout:
        return self._kind.layout

    @property
    def grid_dimensions(self) -> GridDimensions:
        cols, rows = self._layout.displayed_size()
        return GridDimensions(cols, rows)

    @property
    def fixed(self) -> FixedGrid:
        """Its Fixed Grid, as it was last in other modes."""

        return self._fixed

    def turn_fixed(self) -> None:
        """The mode made Fixed Grid, from any other."""

        self._tiled.layout.clear()
        self._mode = GridMode.FIXED

    def remember_closing(self, video_ids: list[str]) -> None:
        """Videos about to be closed, to reopen: told while they are still
        where they were."""

        self._app.closed_videos.remember(
            self._ctx.video_blocks.blocks_for_ids(video_ids)
        )

    def close_videos(self, video_ids: list[str]) -> None:
        """Those there is no room for."""

        self._app.video_blocks.remove_videos(video_ids)

    def keep_order(self, video_ids: list[str]) -> None:
        """The videos' order, for the modes that go by one."""

        self._flow.layout.ids = video_ids

    @property
    def tiles(self) -> FreeTiles:
        """Where the tiles of Free Tiles and Mosaic are; none in other modes."""

        return self._tiled.layout

    def arrange_tiles(self) -> None:
        """The tiles laid out anew (see TilesManager.arrange), as part of the
        change going on."""

        self._tiled.arranger.arrange()

    def tiles_placed(self) -> None:
        """Some were by hand: they are no longer as Arrange left them."""

        self._tiled.arranger.is_arranged = False

    def lay_out_again(self) -> None:
        """The cells there are placed again, where the grid now has them."""

        self._grid.invalidate()

    @contextlib.contextmanager
    def slow_ui_operation(self) -> Generator[None]:
        self.parent().setUpdatesEnabled(False)
        try:
            yield
        finally:
            self.parent().setUpdatesEnabled(True)

    def grid_state(self) -> GridState:
        return GridState(
            mode=self._mode,
            **self._flow.state(),
            **self._fixed.state(),
            **self._tiled.state(),
            col_weights=list(self.weights.cols),
            row_weights=list(self.weights.rows),
            line_weights=[list(weights) for weights in self.weights.lines],
            strip_share=self._strip_share,
        )

    def set_grid_state(self, state: GridState) -> None:
        """The grid as a playlist or a snapshot has it: nothing done before
        is to be undone in it."""

        self.forget_grid_changes()
        self._load_grid_state(state)

        if self._ctx.video_blocks:
            self._reconcile_layout()

        self._render_video_grid()

    def _load_grid_state(self, state: GridState) -> None:
        self._mode = state.mode
        self._flow.load(state)
        self._fixed.load(state)
        self._tiled.load(state)
        self.weights = Weights(
            tuple(state.col_weights),
            tuple(state.row_weights),
            tuple(tuple(weights) for weights in state.line_weights),
        )
        self._strip_share = state.strip_share

    # --- undo ---

    def undoable(self) -> contextlib.AbstractContextManager[None]:
        """A change of the grid made in it can be undone."""

        return self._history.change()

    def begin_grid_change(self) -> None:
        """A change made over time, a line dragged: undone as one, once it
        ends (see end_grid_change)."""

        self._history.begin()

    def is_changing(self) -> bool:
        """Whether a change made over time is going on."""

        return self._history.is_changing()

    def end_grid_change(self) -> None:
        if self._history.is_changing():
            self._tiled.arranger.put_down()
            self._history.end()
        self._tiled.arranger.let_go()

    def cancel_grid_change(self) -> None:
        """The change made over time put back: the grid as it was at its
        start, with nothing to undo."""

        before = self._history.cancel()
        self._tiled.arranger.let_go()
        if before is not None:
            self.restore(before, self.grid_state())

    def forget_grid_changes(self) -> None:
        """Nothing to undo or redo (see GridHistory.forget)."""

        self._history.forget()

    def cmd_undo_grid(self) -> None:
        self._history.undo()

    def cmd_redo_grid(self) -> None:
        self._history.redo()

    def in_sight(self, state: GridState) -> GridState | float | None:
        """What of a state of the grid's is seen now."""

        if self._strip_videos() is not None:
            return state.strip_share
        if self._app.single_mode.is_on:
            # one video: as the grid is, nothing; each step one
            return state
        return state.model_copy(update={"strip_share": None})

    def restore(self, state: GridState, now: GridState) -> None:
        """The grid as it was in a state of its own, from how it is now."""

        # the playlist's own values as they were too, those that differ
        for key, attr in GRID_STATE_ATTR.items():
            if getattr(state, attr) != getattr(now, attr):
                PlaylistSettings().set(key, getattr(state, attr))

        self._load_grid_state(state)
        self.layout_changed.emit()
        if self._app.single_mode.is_on:
            # the strip's share, which the grid is not laid out again for
            self._grid.invalidate()

    def apply_grid_config(self, config: GridState) -> bool:
        """Apply mode/size/fit/match shapes/crop/link/rows/cols/preallocate
        like the Grid menu.

        Restores do not use this — ``set_grid_state`` keeps cell positions.
        Returns False if the user cancelled a confirmation dialog.
        """
        with self.undoable():
            if not self._apply_grid_config(config):
                return False

        # the tiles maybe arranged again, the editor following
        self.layout_changed.emit()
        return True

    def _apply_grid_config(self, config: GridState) -> bool:
        mode = config.mode
        rows = max(1, int(config.rows))
        cols = max(1, int(config.cols))
        preallocate = bool(config.preallocate)

        same_fixed = (
            mode == GridMode.FIXED
            and self.is_fixed()
            and self._fixed.layout.max_rows == rows
            and self._fixed.layout.max_cols == cols
            and self._fixed.layout.preallocate == preallocate
        )
        same_flow = (
            mode != GridMode.FIXED
            and not self.is_fixed()
            and self._mode == mode
            and self.is_reordered() == config.is_reordered
            and self._flow.has_options(config)
        )
        if same_fixed or same_flow:
            self._set_options(config)
            return True

        if mode == GridMode.FIXED:
            if not self._fixed.apply(rows, cols, preallocate):
                return False
            self._set_options(config)
            return True

        if mode in TILED_MODES:
            self._make_tiled(mode, config)
            return True

        if not self._turn_auto(mode):
            return False
        self._set_options(config)
        return True

    def _turn_auto(self, mode: GridMode) -> bool:
        """The mode made one of Auto's, the videos in their order. False if
        that was cancelled."""

        if not self._kind.leave():
            return False

        self._mode = mode
        self._flow.set_mode(mode)
        return True

    def _set_options(self, config: GridState) -> None:
        self._flow.set_options(config)
        self._tiled.set_resize(config.tile_resize)
        self._set_arrange_options(config.tile_crop, config.is_reordered)

    def _set_arrange_options(self, crop: int, is_reordered: bool) -> None:
        """Arrange's Crop Limit and Reorder to Fit (Fit Shapes' too): the
        tiles of Mosaic, and as Arrange Tiles left them, arranged again,
        once, by the new ones."""

        if (crop, is_reordered) == (self.tile_crop(), self.is_reordered()):
            return

        self._tiled.crop = crop
        self._flow.layout.is_reordered = is_reordered
        if self._tiled.arranger.is_kept_arranged:
            self._tiled.arranger.arrange()
            self._grid.invalidate()

    def grid_drop_mode(self) -> GridMode:
        """The mode drops go by: before or after a video along the line it
        is in, a row or a column, or on any side in Fixed Grid."""

        return self._kind.drop_mode()

    def grid_lines(self) -> GridLines | None:
        """The lines between the cells as they are laid out now, None
        where there are none to move: in Fit Shapes, whose lines go by the
        videos' shapes, in Free Tiles, in Single Mode, or with one cell."""

        if self._app.single_mode.is_on or not self._kind.has_lines():
            return None

        if not self._ctx.video_blocks and not self._kind.shows_empty_cells():
            return None

        # told to be laid out again, it has no area until it is
        self._grid.activate()

        cols, rows = self.grid_dimensions
        area = self._grid.geometry()
        if (cols <= 1 and rows <= 1) or area.isEmpty():
            return None

        cells = [
            (box, getattr(widget, "picture_shape", None))
            for widget, box in self._grid.placed()
        ]
        if not cells:
            return None

        return GridLines(
            cells,
            cols,
            rows,
            self.weights,
            area.width(),
            area.height(),
            own=self._kind.own_lines(),
            is_columns=self._kind.is_columns(),
        )

    def movable_lines(self) -> MovableLines | None:
        """The lines to move by hand now: the grid's, or in Single Mode the
        strip's edge, if it has one."""

        if self._app.single_mode.is_on:
            return self._strip_lines()
        return self.grid_lines()

    def grid_area(self) -> QRect:
        """Where the cells are laid out, on the screen."""

        # moved lines leave it with no place until it is laid out again
        self._grid.activate()
        area = self._grid.geometry()
        return QRect(self.parent().mapToGlobal(area.topLeft()), area.size())

    def set_grid_weights(self, weights: Weights) -> None:
        """Move the lines between the cells (see Weights); in Single Mode,
        the strip's (see strip_weights)."""

        if self._app.single_mode.is_on:
            self._strip_share = strip_share(weights)
        else:
            self.weights = weights
        self._grid.invalidate()

    def is_grid_lines_moved(self) -> bool:
        if self._app.single_mode.is_on:
            return self._strip_share is not None and self._strip_videos() is not None

        lines = self.grid_lines()
        return lines is not None and not lines.is_even()

    def cmd_fit_grid_lines(self) -> None:
        """Move the lines between the cells to where the videos show best,
        the fewest bars left (see fit_weights)."""

        lines = self.grid_lines()
        if lines is None:
            return

        with self.undoable():
            self.set_grid_weights(self._fitted_weights(lines))

    def is_grid_lines_fittable(self) -> bool:
        """Whether Fit Lines to Videos would move any line: not the
        strip's, which snaps where the big video fits instead."""

        lines = self.grid_lines()
        if lines is None:
            return False

        return not lines.is_at(self._fitted_weights(lines))

    def _fitted_weights(self, lines: GridLines) -> Weights:
        cells = tuple(self._kind.fit_cells())
        own = tuple(sorted(lines.own.items()))
        key = (cells, lines.cols, lines.rows, lines.width, lines.height, own)

        if self._fitted is None or self._fitted[0] != key:
            weights = fit_weights(
                cells, lines.cols, lines.rows, lines.width, lines.height, lines.own
            )
            self._fitted = (key, weights)

        return self._fitted[1]

    def cmd_reset_grid_lines(self) -> None:
        with self.undoable():
            self.set_grid_weights(EVEN)

    def shape_of(self, video_id: str) -> float:
        """A video's shape: DEFAULT_SHAPE while it has no picture yet, or
        if it has none at all."""

        block = self._ctx.video_blocks.by_video_id(video_id)
        shape = block.picture_shape if block is not None else None
        return shape or DEFAULT_SHAPE

    def is_shape_known(self, video_id: str) -> bool:
        block = self._ctx.video_blocks.by_video_id(video_id)
        return bool(block and block.picture_shape)

    def get_cell_at(self, global_pos: QPoint) -> VideoBlock | EmptyCell | None:
        # the one in front, where Free Tiles has one over another
        return topmost(
            widget
            for widget in (
                *self._ctx.video_blocks,
                *self._fixed.empty_cells,
                self._info_label,
            )
            if widget.isVisible()
            and widget.rect().contains(widget.mapFromGlobal(global_pos))
        )

    def set_add_anchor(self, widget: QWidget | None) -> None:
        self._add_anchor = widget

    def add_videos_to_layout(self, videos: Iterable[Video]) -> list[VideoBlock]:
        videos = list(videos)
        if self._app.playlist.is_shuffle_on_load():
            random.shuffle(videos)

        anchor = self._add_anchor
        self._add_anchor = None
        if anchor is not None and getattr(anchor, "is_empty_cell", False):
            self.cmd_layout_drop(videos, None, anchor, DropZone.CENTER, False)
            return []

        videos = self._clip_videos(videos)
        if not videos or not self._kind.is_room_for(len(videos)):
            return []

        return self._app.video_blocks.add_videos(videos)

    def ask_to_arrange(self, text: str) -> bool:
        """Whether to arrange all tiles anew. Don't ask again, ticked as
        they are arranged, is for this playlist and those after it."""

        is_arranged, is_checked = QCustomMessageBox.confirm_with_check(
            self.parent(),
            translate("Dialog - Free Tiles", "Free Tiles", "Header"),
            text,
            translate("Dialog - Free Tiles", "Arrange"),
            info=translate("Dialog - Free Tiles", "Arrange all videos to make room?"),
            check=translate("Dialog - Free Tiles", "Don't ask again"),
        )

        if is_arranged and is_checked:
            PlaylistSettings().set_from_now_on("playlist/tile_ask_arrange", False)

        return is_arranged

    def _clip_videos(
        self, videos: list[Video], is_replace: bool = False
    ) -> list[Video]:
        cap = self._layout.free_capacity()
        if cap is None:
            return videos

        if is_replace:
            cap += 1

        if len(videos) <= cap:
            return videos

        kept = videos[:cap]
        extra = len(videos) - cap
        self.warning.emit(
            #: COLS and ROWS are the grid's size, as 3x2
            translate(
                "Warning",
                "Grid is full ({COLS}x{ROWS}). {COUNT} files were not added.",
            )
            .replace("{COLS}", str(self._fixed.layout.max_cols))
            .replace("{ROWS}", str(self._fixed.layout.max_rows))
            .replace("{COUNT}", str(extra))
        )
        return kept

    def _block_at(self, row: int, col: int) -> VideoBlock | None:
        video_id = self._layout.id_at(row, col)
        if not video_id:
            return None
        return self._ctx.video_blocks.by_video_id(video_id)

    # --- Auto vs Fixed ---

    def cmd_set_grid_mode(self, mode: GridMode) -> None:
        if self._mode == mode:
            return

        with self.undoable():
            self._set_grid_mode(mode)

    def _set_grid_mode(self, mode: GridMode) -> None:
        if mode == GridMode.FIXED:
            self._fixed.ask_and_apply(include_preallocate=True)
            return

        if mode in TILED_MODES:
            self._make_tiled(mode)
            PlaylistSettings().set("playlist/grid_mode", mode)
            return

        if not self._turn_auto(mode):
            return

        PlaylistSettings().set("playlist/grid_mode", mode)
        self.layout_changed.emit()

    def cmd_set_tile_resize(self, resize: TileResize) -> None:
        if self.tile_resize() != resize:
            self.set_option("playlist/tile_resize", resize, self._tiled.set_resize)

    def cmd_set_tile_crop(self, crop: int) -> None:
        """How much Arrange Tiles may cut each picture."""

        if self.tile_crop() != crop:
            self.set_option(
                "playlist/tile_crop",
                crop,
                lambda value: self._set_arrange_options(value, self.is_reordered()),
            )

    def cmd_switch_is_grid_reorder(self) -> None:
        self.set_option(
            "playlist/grid_reorder",
            not self.is_reordered(),
            lambda value: self._set_arrange_options(self.tile_crop(), value),
        )

    def set_option(self, key: str, value: object, put: Callable[..., None]) -> None:
        """An option of the grid's changed, by its setting: the playlist's
        own value. put is what sets it on the grid."""

        with self.undoable():
            put(value)
            PlaylistSettings().set(key, value)
            self.layout_changed.emit()

    def is_grid_sized(self) -> bool:
        """Whether any video is made bigger or smaller: in Fit Shapes (see
        FlowLayout.sizes), or in a Fixed Grid, its cell covering more than
        one."""

        return self._kind.is_any_sized()

    def cmd_reset_grid_sizes(self) -> None:
        """Every video back to its size: in a Fixed Grid, one cell each,
        the others staying where they are."""

        if not self.is_grid_sized():
            return

        with self.undoable():
            self._kind.reset_sizes()
            self.layout_changed.emit()

    def is_grid_cell_sized(self, video_id: str | None = None) -> bool:
        """Whether a video, the active one by default, is made bigger or
        smaller (see is_grid_sized)."""

        video_id = video_id or self._active_id()
        if video_id is None:
            return False
        return self._kind.is_sized(video_id)

    def cmd_reset_grid_cell_size(self, video_id: str | None = None) -> None:
        """A video, the active one by default, back to its size."""

        video_id = video_id or self._active_id()
        if video_id is None or not self.is_grid_cell_sized(video_id):
            return
        self._kind.reset_size(video_id)

    def cmd_shuffle_layout(self) -> None:
        with self.undoable():
            self._layout.shuffle()
            self._kind.moved()
            self.layout_changed.emit()

    # --- big cells ---

    def _active_id(self) -> str | None:
        block = self._app.active_block.block
        return block.video_id if block is not None else None

    def is_grid_cell_sizable(self) -> bool:
        """Whether the videos' cells can be made bigger and smaller, all of
        them shown: in a Fixed Grid of more than one cell, or in Fit Shapes
        with more than one video (see FlowLayout.sizes)."""

        return not self._app.single_mode.is_on and self._kind.can_size_cells()

    def is_grid_cell_shapable(self) -> bool:
        """Whether they can be made wider, taller and so on, and their size
        picked: in a Fixed Grid (see is_grid_cell_sizable)."""

        return self._kind.can_shape_cells() and self.is_grid_cell_sizable()

    def _step_target(self, video_id: str | None) -> str | None:
        video_id = video_id or self._active_id()
        if video_id is None or not self.is_grid_cell_sizable():
            return None
        return video_id

    def is_grid_cell_steppable(self, step: str, video_id: str | None = None) -> bool:
        """Whether there is room to make a video's cell, the active one's by
        default, a step bigger or smaller; in Fit Shapes, whether a step
        changes its tile."""

        video_id = self._step_target(video_id)
        if video_id is None:
            return False
        return self._kind.can_step(step, video_id)

    def cmd_step_grid_cell(self, step: str, video_id: str | None = None) -> None:
        """A video's cell, the active one's by default, made a step bigger
        or smaller (see FixedGrid.step); in Fit Shapes, its tile (see
        FlowGrid.step)."""

        video_id = self._step_target(video_id)
        if video_id is not None:
            self._kind.step(step, video_id)

    def live_order(self) -> list[str]:
        """The videos there are, in the order they are laid out in."""

        live_set = set(self._ctx.video_blocks.video_ids)
        ordered = [i for i in self._layout.order() if i in live_set]
        ordered.extend(i for i in self._ctx.video_blocks.video_ids if i not in ordered)
        return ordered

    # --- Free Tiles ---

    def _make_free(self) -> None:
        """Free Tiles, each video's tile where its cell is now, on a page
        the size of the area: nothing moves, until it is moved by hand."""

        # as the grid is out of Single Mode
        live = set(self._ctx.video_blocks.video_ids)
        boxes = self._kind.boxes_in(*self.area_size())

        # in a Fixed Grid, its empty cells kept as room on the page
        self._kind.let_go()
        self._mode = GridMode.FREE
        self._tiled.make((i, box) for i, box in boxes if i in live)

    def _make_tiled(self, mode: GridMode, config: GridState | None = None) -> None:
        """Free Tiles or Mosaic, the tiles where the cells are, or the
        other's tiles kept; Mosaic arranges them at once, those locked
        staying where they are. config's options set too: the flow's for
        when it is left, and Arrange's, which Mosaic arranges them by."""

        if not self.is_free():
            # where the cells are by the flow's options as they were
            self._make_free()
        is_arranging = mode == GridMode.MOSAIC and not self.is_mode(mode)
        if is_arranging:
            # arranged once, below, by the new options
            self._tiled.arranger.is_arranged = False
        if config is not None:
            self._set_options(config)
        self._mode = mode
        if is_arranging:
            self._tiled.arranger.arrange()
            self._grid.invalidate()
        self.layout_changed.emit()

    def area_size(self) -> tuple[int, int]:
        area = self._grid.geometry()
        if area.isEmpty():
            area = self.parent().rect()
        return max(area.width(), 1), max(area.height(), 1)

    def free_tile_landing(self) -> Rect | None:
        """Mosaic: where the tile held would land (see TileArranger)."""

        return self._tiled.arranger.landing()

    def glide(self, still_id: str | None = None) -> None:
        """Animate Tiles: laid out next, the tiles slide to their places,
        all but this one's, which is where the hand has it, and those whose
        video draws into a window of its own: resized on the way, it would
        be shown stretched (see CellLayout), so they jump there."""

        if not PlaylistSettings().get("playlist/tile_animate"):
            return
        still = [
            block
            for block in self._ctx.video_blocks
            if block.video_id == still_id or block.has_native_surface()
        ]
        self._grid.glide(still)

    def free_page(self) -> FreePage | None:
        """The tiles to move and size by hand now, and where their page is
        on the screen: in Free Tiles, out of Single Mode. The page is all of
        the area, the room beside the tiles' own free to move them to (see
        set_free_tiles)."""

        if not self.is_free() or self._app.single_mode.is_on:
            return None

        area = self.grid_area()
        if area.isEmpty():
            return None

        return FreePage(self._tiled.layout.filled(area.width(), area.height()), area)

    def set_free_tiles(
        self,
        rects: dict[str, Rect],
        page_width: float,
        page_height: float,
        held: str | None = None,
        is_pulled: bool = False,
    ) -> None:
        """Tiles moved or sized by hand: one (held), and those it pushed
        aside, on a page of this size (see TileDrag): the area it was,
        which the page now takes the shape of. In Mosaic, the held one, if
        is_pulled (moved by the mouse, without Alt), is to land against the
        window's edge it is near (see TileArranger)."""

        self._tiled.layout.fill(page_width, page_height)
        # in Mosaic, the others make room as it goes
        if held is not None and self.is_mode(GridMode.MOSAIC):
            self._tiled.arranger.hold(held)
        for video_id, rect in rects.items():
            self._tiled.layout.set_rect(video_id, rect, page_width, page_height)
        self._tiled.arranger.is_arranged = False
        self._tiled.arranger.arrange_live(is_pulled)
        self._grid.invalidate()

    def _forget_cell_steps(self) -> None:
        # laid out anew, the room each cell or tile has to be made bigger or
        # smaller, or to fill, changed with it or with another: its buttons
        # to be looked at again
        for vb in self._ctx.video_blocks:
            vb.cell_size.forget_steps()

    def _stack_tiles(self) -> None:
        """In Free Tiles, the videos one over another as their tiles are,
        once laid out: the overlays of those behind cut where those in
        front cover them, as an overlay of its own window is over every
        video (see OverlayBlock.set_covered)."""

        stacked = []
        if not self._app.single_mode.is_on:
            for video_id in self._kind.stacked():
                vb = self._ctx.video_blocks.by_video_id(video_id)
                if vb is not None and not vb.isHidden():
                    stacked.append(vb)

        if stacked != self._stacked:
            for vb in stacked:
                vb.raise_()
            self._stacked = stacked

        cut = set()
        for at, vb in enumerate(stacked):
            own = vb.geometry()
            covered = QRegion()
            for front in stacked[at + 1 :]:
                over = front.geometry().intersected(own)
                if not over.isEmpty():
                    covered += over.translated(-own.topLeft())
            if not covered.isEmpty():
                cut.add(vb)
            if vb in cut or vb in self._cut:
                vb.overlay.set_covered(covered)

        # out of sight, or out of Free Tiles: whole again
        for vb in self._cut - cut:
            if not sip.isdeleted(vb) and vb not in stacked:
                vb.overlay.set_covered(QRegion())
        self._cut = cut

    def _reconcile_layout(self) -> None:
        live_set = set(self._ctx.video_blocks.video_ids)
        gone = [i for i in self._layout.order() if i not in live_set]
        if gone:
            self._kind.keep_shown()
        for video_id in gone:
            self._layout.remove(video_id)
        new_ids = [
            i for i in self._ctx.video_blocks.video_ids if not self._layout.contains(i)
        ]

        leftover = self._kind.add(new_ids, bool(gone))
        if leftover:
            self._app.video_blocks.remove_videos(leftover)

    # --- drop / move ---

    def cmd_layout_drop(
        self,
        videos: Iterable[Video],
        src_block: VideoBlock | None,
        dst: QWidget | None,
        zone: DropZone | None,
        is_replace: bool,
    ) -> None:
        # since they were dropped on it, as they were read or the viewer was
        # asked: they go where there is room
        if is_gone(dst):
            dst = zone = None

        dst_id = getattr(dst, "video_id", None) if dst is not None else None
        row, col = None, None
        # Empty cells have no id; only then ask the view for coordinates.
        if dst is not None and dst_id is None:
            pos = self._fixed.position_of_empty(dst)
            if pos is not None:
                row, col = pos

        if src_block is not None:
            with self.undoable():
                if dst is not None and dst is not src_block:
                    self.stop_reordering()
                self._drop_move(src_block, dst, row, col, zone, is_replace, dst_id)
            return

        if dst is not None:
            self.stop_reordering()
        self._drop_new(videos, dst, row, col, zone, is_replace, dst_id)

    def add_video_after(self, video: Video, block: VideoBlock) -> None:
        """A new video in the cell after a video's own, as a drop on its
        right edge puts one, but Reorder to Fit left as it is: no place was
        picked for it, so it may go where the order puts it."""

        self._drop_new(
            [video], block, None, None, DropZone.AFTER, False, block.video_id
        )

    def stop_reordering(self) -> None:
        """Reorder to Fit turned off for a drop where a video goes, so that
        it stays there: the order shown is taken for the videos' own. In
        Mosaic too: the tiles' order is where they
        are."""

        if not self.is_reordered() or not self._kind.keep_order_shown():
            return

        self._flow.layout.is_reordered = False
        PlaylistSettings().set("playlist/grid_reorder", False)

    def _drop_move(
        self,
        src_block: VideoBlock,
        dst: QWidget | None,
        row: int | None,
        col: int | None,
        zone: DropZone | None,
        is_replace: bool,
        dst_id: str | None,
    ) -> None:
        src_id = src_block.video_id
        self._kind.keep_shown()
        leftover = self._layout.drop(
            [],
            row,
            col,
            zone,
            is_replace=is_replace,
            src_id=src_id,
            dst_id=dst_id,
        )
        if leftover:
            self.warning.emit(
                translate("Warning", "Cannot move the video in that direction.")
            )
            return

        if is_replace and isinstance(dst, VideoBlock) and dst is not src_block:
            # in Mosaic, arranged as it goes (see TileArranger)
            self._app.closed_videos.remember([dst])
            self._app.video_blocks.remove_videos([dst.video_id])
            return

        if dst is not src_block:
            self._kind.moved()
        self.layout_changed.emit()

    def _drop_new(
        self,
        videos: Iterable[Video],
        dst: QWidget | None,
        row: int | None,
        col: int | None,
        zone: DropZone | None,
        is_replace: bool,
        dst_id: str | None,
    ) -> None:
        replaced = dst if is_replace and isinstance(dst, VideoBlock) else None
        videos = self._clip_videos(list(videos), is_replace=replaced is not None)
        if not videos:
            return

        # the first one in the place of the video replaced
        if not self._kind.is_room_for(len(videos) - (0 if replaced is None else 1)):
            return

        if replaced is not None:
            videos = self._replace_cell_video(replaced, videos)
            dst_id = replaced.video_id
            zone = DropZone.AFTER
            if not videos:
                self.layout_changed.emit()
                return

        self._place_dropped_ids(videos, row, col, zone, dst_id)

    def _replace_cell_video(self, dst: VideoBlock, videos: list[Video]) -> list[Video]:
        old_id = dst.video_id
        self._app.closed_videos.remember([dst])
        dst.set_video(videos[0])
        self._ctx.video_blocks.reindex(dst)
        self._layout.replace_id(old_id, dst.video_id)
        self._kind.replaced(dst.video_id)
        # the earlier states have the video it had (see forget_grid_changes)
        self.forget_grid_changes()
        return videos[1:]

    def place_of(self, video_id: str) -> GridCell | TilePlace | int | None:
        """Where a video is, to be put back there (see put_back_videos):
        its cell in a Fixed Grid, its tile in Free Tiles, else its place in
        the order."""

        return self._kind.place_of(video_id)

    def put_back_videos(
        self, videos: list[Video], places: Iterable[GridCell | TilePlace | int | None]
    ) -> None:
        """Videos opened again, each where it was if it can be, else where a
        new one goes."""

        with self._app.video_blocks.batch():
            added = self._app.video_blocks.add_videos(videos)
            # those earlier in the order first, each put among the others
            # as it was
            pairs = sorted(
                zip(added, places, strict=True),
                key=lambda pair: pair[1] if isinstance(pair[1], int) else -1,
            )
            for block, place in pairs:
                self._kind.put_back(block.video_id, place)

    def _place_dropped_ids(
        self,
        videos: list[Video],
        row: int | None,
        col: int | None,
        zone: DropZone | None,
        dst_id: str | None,
    ) -> None:
        with self._app.video_blocks.batch():
            added = self._app.video_blocks.add_videos(videos)
            ids = [vb.video_id for vb in added]
            if not ids:
                return

            leftover = self._kind.add_at(ids, row, col, zone, dst_id)
            if leftover == ids:
                self.warning.emit(
                    translate("Warning", "Cannot add videos in that direction.")
                )
            if leftover:
                self._app.video_blocks.remove_videos(leftover)

    # --- render / layout ---

    def on_single_mode_changed(self) -> None:
        if not self._app.single_mode.is_on:
            self._held_place.hide()
            self.layout_changed.emit()
            return

        for empty in self._fixed.empty_cells:
            empty.hide()

        strip = self._strip_videos()
        if strip is not None:
            # what the strip shows are the video blocks
            self._held_place.set_video(strip.main)

        self._grid.set_widgets([*self._ctx.video_blocks, self._held_place])
        self._grid.set_place(self._place_single)
        self._grid.activate()
        # the big one, and those in the strip
        self._sync_visibility([widget for widget, _box in self._grid.placed()])
        self._sync_cell_sizable()

    def strip_held_video_at(self, global_pos: QPoint) -> VideoBlock | None:
        """The video shown big, where its place held in the Fixed Strip is
        at this point on the screen."""

        place = self._held_place
        held = place.video_block
        if held is None or not place.isVisible() or held not in self._ctx.video_blocks:
            return None
        if place.rect().contains(place.mapFromGlobal(global_pos)):
            return held
        return None

    def _sync_cell_sizable(self) -> None:
        # the buttons on the videos that make their cells bigger and smaller,
        # or their tiles fill the room around them, and so on
        is_sizable = self.is_grid_cell_sizable()
        is_shapable = self.is_grid_cell_shapable()
        is_tile = self.is_free() and not self._app.single_mode.is_on
        for vb in self._ctx.video_blocks:
            vb.cell_size.set_sizable(
                is_sizable, is_shapable, is_tile, not self.is_mode(GridMode.MOSAIC)
            )

    def reload_video_grid(self) -> None:
        # Count-changed fires before single mode exits. Skip until the grid
        # is rebuilt with every cell visible.
        if self._reloading or self._app.single_mode.is_on:
            return
        self._reloading = True
        try:
            self._reconcile_layout()
            self._render_video_grid()
        finally:
            self._reloading = False

    def fit_to_shapes(self) -> None:
        """Lay the grid out again for a video's shape, which Auto goes by;
        in Single Mode, the strip, whose tiles go by every video's."""

        if self._app.single_mode.is_on:
            if self._strip_videos() is not None:
                self._grid.invalidate()
            return

        self._kind.fit_to_shapes()

    def _place_single(self, width: int, height: int) -> list[tuple[QWidget, Box]]:
        # The single video fills the area. Going to the next one shows it and
        # hides the other, and showing lays the area out again.
        strip = self._strip_videos()
        if strip is None:
            return [
                (vb, FULL_BOX) for vb in self._ctx.video_blocks if not vb.isHidden()
            ]

        layout = strip_layout(
            len(strip.strip),
            width,
            height,
            self._strip_shape(),
            self._strip_share,
            strip.side,
        )
        tiles = dict(zip(strip.strip, layout.boxes))
        placed: list[tuple[QWidget, Box]] = [(strip.main, layout.main)]
        # in the Fixed Strip, the big one's place held
        held = tiles.pop(strip.main, None)
        if held is not None:
            placed.append((self._held_place, held))
        return [*placed, *tiles.items()]

    def _strip_videos(self) -> StripVideos[VideoBlock] | None:
        if not self._app.single_mode.is_on:
            return None
        return self._app.single_mode.strip_videos()

    def _strip_shape(self) -> float:
        # of all the videos, the one shown big too: the strip stays as it is
        # whichever is
        return shape_of_strip(
            [vb.picture_shape or DEFAULT_SHAPE for vb in self._ctx.video_blocks]
        )

    def _strip_lines(self) -> StripLines | None:
        strip = self._strip_videos()
        area = self._grid.geometry()
        if strip is None or area.isEmpty():
            return None

        return StripLines(
            len(strip.strip),
            area.width(),
            area.height(),
            self._strip_shape(),
            strip.main.picture_shape,
            self._strip_share,
            strip.side,
        )

    def _render_video_grid(self) -> None:
        if self._app.single_mode.is_on:
            return

        with self.slow_ui_operation():
            self._info_label.hide()
            self._fixed.discard_empty_cells()

            if not self._ctx.video_blocks and not self._kind.shows_empty_cells():
                widgets = self._grid.set_cells([(self._info_label, FULL_BOX)])
            else:
                widgets = self._kind.widgets()
                self._grid.set_widgets(widgets)
                self._grid.set_place(self._kind.cells_in)

            # Every cell, hidden or not, in place before any comes on screen.
            self._grid.activate()

            self._sync_visibility(widgets)
            self._sync_cell_sizable()

    def _sync_visibility(self, placed: Iterable[QWidget]) -> None:
        placed_set = set(placed)
        for vb in [*self._ctx.video_blocks, self._held_place]:
            if vb not in placed_set:
                vb.hide()

        for widget in placed:
            if widget.isHidden():
                widget.show()
