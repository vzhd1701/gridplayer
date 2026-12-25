"""The Auto modes, Rows First, Columns First and Fit Shapes: the videos in their
order, a line after another, as many lines as they take."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING

from gridplayer.dialogs.input_dialog import QCustomSpinboxInput
from gridplayer.models.grid_state import GridState
from gridplayer.params.settings_bindings import GRID_STATE_ATTR
from gridplayer.params.static import GridMode
from gridplayer.settings import Settings
from gridplayer.utils.layout import Box, FlowLayout, FlowMode
from gridplayer.utils.layout.lines import FitCell, Span
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block import VideoBlock

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager

# in Fit Shapes, where a video's tile is its shape, only bigger and smaller
# (see FlowLayout.size_step)
SHAPES_STEPS = {"bigger": 1, "smaller": -1}


def _flow_mode(mode: GridMode) -> FlowMode:
    if mode == GridMode.AUTO_COLS:
        return FlowMode.COLS
    if mode == GridMode.AUTO_SHAPES:
        return FlowMode.SHAPES
    return FlowMode.ROWS


class FlowGrid:
    """A part of the grid's manager, which it reaches by its public names
    only (`self._grid`)."""

    def __init__(self, grid: GridManager, context):
        self._grid = grid
        self._ctx = context

        self.layout = FlowLayout(
            mode=_flow_mode(Settings().get("playlist/grid_mode")),
            size=Settings().get("playlist/grid_size"),
            is_fit=Settings().get("playlist/grid_fit"),
            is_match_shapes=Settings().get("playlist/grid_match_shapes"),
            crop=Settings().get("playlist/grid_crop"),
            is_linked=Settings().get("playlist/grid_link"),
            is_reordered=Settings().get("playlist/grid_reorder"),
        )

    def load(self, state: GridState) -> None:
        self.set_mode(state.mode)
        self.layout.is_fit = state.is_fit
        self.layout.is_match_shapes = state.is_match_shapes
        self.layout.crop = state.crop
        self.layout.is_reordered = state.is_reordered
        self.layout.is_linked = state.is_linked
        self.layout.size = state.size
        self.layout.ids = list(state.video_order)
        self.layout.sizes = dict(state.sizes)

    def set_mode(self, mode: GridMode) -> None:
        self.layout.mode = _flow_mode(mode)

    # --- its options ---

    def has_options(self, config: GridState) -> bool:
        """Whether its options are these already (see set_options)."""

        return (
            self.layout.is_fit == config.is_fit
            and self.layout.is_match_shapes == config.is_match_shapes
            and self.layout.crop == config.crop
            and self.layout.is_linked == config.is_linked
            and self.layout.size == config.size
        )

    def set_options(self, config: GridState) -> None:
        """All but Reorder to Fit, which is Arrange Tiles' too: the grid's."""

        self.layout.is_fit = config.is_fit
        self.layout.is_match_shapes = config.is_match_shapes
        self.layout.crop = config.crop
        self.layout.size = config.size
        self._set_linked(config.is_linked)

    def ask_size(self) -> None:
        if self.layout.mode == FlowMode.COLS:
            title = translate("Grid Size", "Videos per column")
        else:
            title = translate("Grid Size", "Videos per row")

        size = QCustomSpinboxInput.get_int(
            parent=self._grid.parent(),
            title=title,
            special_text=translate("Grid Size", "Auto"),
            initial_value=self.layout.size,
            _min=0,
            _max=1000,
        )

        if size is not None and self.layout.size != size:
            self._set_option("playlist/grid_size", size)

    def size_text(self) -> str:
        if self.layout.size == 0:
            return translate("Grid Size", "Auto")

        return str(self.layout.size)

    def toggle_fit(self) -> None:
        self._set_option("playlist/grid_fit", not self.layout.is_fit)

    def toggle_match_shapes(self) -> None:
        self._set_option("playlist/grid_match_shapes", not self.layout.is_match_shapes)

    def toggle_link(self) -> None:
        self._set_option(
            "playlist/grid_link", not self.layout.is_linked, self._set_linked
        )

    def set_crop(self, crop: int) -> None:
        if self.layout.crop != crop:
            self._set_option("playlist/grid_crop", crop)

    def _set_option(
        self, key: str, value, put: Callable[..., None] | None = None
    ) -> None:
        put = put or partial(setattr, self.layout, GRID_STATE_ATTR[key])
        self._grid.set_option(key, value, put)

    def _set_linked(self, is_linked: bool) -> None:
        # each row's own lines made one, where they are on average
        if is_linked and not self.layout.is_linked:
            self._grid.weights = self.layout.linked(self._grid.weights)

        self.layout.is_linked = is_linked

    # --- in Fit Shapes, the videos made bigger and smaller ---

    def is_any_sized(self) -> bool:
        return bool(self.layout.sized())

    def is_sized(self, video_id: str) -> bool:
        return bool(self.layout.sizes.get(video_id))

    def reset_sizes(self) -> None:
        self.layout.sizes = {}

    def reset_size(self, video_id: str) -> None:
        self._set_size(video_id, 0)

    def can_step(self, step: str, video_id: str) -> bool:
        """Whether a step changes a video's tile."""

        return self._size_after(step, video_id) is not None

    def step(self, step: str, video_id: str) -> None:
        """A video's tile made a step bigger or smaller (see
        FlowLayout.size_step)."""

        size = self._size_after(step, video_id)
        if size is not None:
            self._set_size(video_id, size)

    def _size_after(self, step: str, video_id: str) -> int | None:
        way = SHAPES_STEPS.get(step)
        if way is None:
            return None
        return self.layout.size_step(video_id, way)

    def _set_size(self, video_id: str, size: int) -> None:
        with self._grid.undoable():
            sizes = self.layout.sized()
            sizes.pop(video_id, None)
            if size:
                sizes[video_id] = size
            self.layout.sizes = sizes
            self._grid.layout_changed.emit()

    # --- the videos' order ---

    def keep_order_shown(self) -> None:
        """The order the videos are shown in taken for their own, for
        Reorder to Fit to be turned off."""

        self.layout.ids = self.layout.order()

    def place_of(self, video_id: str) -> int | None:
        if video_id not in self.layout.ids:
            return None
        return self.layout.ids.index(video_id)

    def put_back(self, video_id: str, place) -> None:
        """A video opened again, at its place in the order (see place_of),
        else where a new one goes."""

        if isinstance(place, int):
            self.layout.ids.insert(min(place, len(self.layout.ids)), video_id)
            return
        self.layout.add([video_id])

    # --- what is shown ---

    def goes_by_shapes(self) -> bool:
        """Whether the videos' shapes change how they are laid out."""

        return self.layout.mode == FlowMode.SHAPES or (
            self.layout.is_match_shapes and not self.layout.size
        )

    def boxes_in(self, width: int, height: int) -> list[tuple[str, Box]]:
        """Where each video goes in an area of this size."""

        self._fit_to(width, height)
        return self.layout.boxes(self._grid.weights)

    def place(self, width: int, height: int) -> list[tuple[VideoBlock, Box]]:
        """The videos, each with where it goes in an area of this size: on
        Auto, the lines go by the area too, so they are chosen anew each time
        it is laid out, as the window is resized among them."""

        self._fit_to(width, height)
        return self.cells()

    def cells(self) -> list[tuple[VideoBlock, Box]]:
        """The videos, each with where it goes, as they were last placed."""

        cells = []
        for video_id, box in self.layout.boxes(self._grid.weights):
            vb = self._ctx.video_blocks.by_video_id(video_id)
            if vb is not None:
                cells.append((vb, box))
        return cells

    def _fit_to(self, width: int, height: int) -> None:
        shapes = {vb.video_id: vb.picture_shape for vb in self._ctx.video_blocks}
        self.layout.fit_to(width, height, shapes)

    def fit_cells(self) -> list[FitCell]:
        """The cells for fit_weights, where they are in the grid: those of a
        line with lines of its own go between them, along it."""

        own = self.layout.own_lines()
        is_columns = self.layout.is_columns()

        cells = []
        for video_id in self.layout.ids:
            position = self.layout.position_of(video_id)
            if position is None:
                continue
            row, col = position
            width, height = Span("cols", col), Span("rows", row)
            if is_columns and col in own:
                height = Span(col, row)
            elif not is_columns and row in own:
                width = Span(row, col)
            cells.append(FitCell(width, height, self._grid.shape_of(video_id)))
        return cells
