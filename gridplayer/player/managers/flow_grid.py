"""The Auto modes, Rows First, Columns First and Fit Shapes: the videos in their
order, a line after another, as many lines as they take."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs.input_dialog import QCustomSpinboxInput
from gridplayer.models.grid_state import GridState
from gridplayer.params.settings_bindings import GRID_STATE_ATTR
from gridplayer.params.static import GridMode
from gridplayer.player.managers.grid_kind import GridKind
from gridplayer.settings import Settings
from gridplayer.utils.layout import Box, FlowLayout, FlowMode
from gridplayer.utils.layout.lines import FitCell, Span
from gridplayer.utils.qt import translate

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.widgets.video_block_context import BlockContext

# in Fit Shapes, where a video's tile is its shape, only bigger and smaller
# (see FlowLayout.size_step)
SHAPES_STEPS = {"bigger": 1, "smaller": -1}


def _flow_mode(mode: GridMode) -> FlowMode:
    if mode == GridMode.AUTO_COLS:
        return FlowMode.COLS
    if mode == GridMode.AUTO_SHAPES:
        return FlowMode.SHAPES
    return FlowMode.ROWS


class FlowGrid(GridKind[FlowLayout]):
    """The Auto modes (see GridKind)."""

    def __init__(self, grid: GridManager, context: BlockContext) -> None:
        super().__init__(grid, context)

        self.layout = FlowLayout(
            mode=_flow_mode(Settings().get("playlist/grid_mode")),
            size=Settings().get("playlist/grid_size"),
            is_fit=Settings().get("playlist/grid_fit"),
            is_match_shapes=Settings().get("playlist/grid_match_shapes"),
            crop=Settings().get("playlist/grid_crop"),
            is_linked=Settings().get("playlist/grid_link"),
            is_reordered=Settings().get("playlist/grid_reorder"),
        )

    @property
    def _is_shapes(self) -> bool:
        return self._grid.is_mode(GridMode.AUTO_SHAPES)

    # --- its state ---

    def state(self) -> dict[str, Any]:
        return {
            "is_fit": self.layout.is_fit,
            "is_match_shapes": self.layout.is_match_shapes,
            "crop": self.layout.crop,
            "is_reordered": self.layout.is_reordered,
            "is_linked": self.layout.is_linked,
            "size": self.layout.size,
            "video_order": list(self.layout.ids),
            "sizes": self.layout.sized(),
        }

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
        self, key: str, value: object, put: Callable[..., None] | None = None
    ) -> None:
        put = put or partial(setattr, self.layout, GRID_STATE_ATTR[key])
        self._grid.set_option(key, value, put)

    def _set_linked(self, is_linked: bool) -> None:
        # each row's own lines made one, where they are on average
        if is_linked and not self.layout.is_linked:
            self._grid.weights = self.layout.linked(self._grid.weights)

        self.layout.is_linked = is_linked

    # --- in Fit Shapes, the videos made bigger and smaller ---

    def can_size_cells(self) -> bool:
        return self._is_shapes and len(self.layout.ids) > 1

    def is_any_sized(self) -> bool:
        return self._is_shapes and bool(self.layout.sized())

    def is_sized(self, video_id: str) -> bool:
        return self._is_shapes and bool(self.layout.sizes.get(video_id))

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

    # --- videos that come, go and move ---

    def drop_mode(self) -> GridMode:
        return GridMode.AUTO_COLS if self.is_columns() else GridMode.AUTO_ROWS

    def keep_order_shown(self) -> bool:
        if not self._is_shapes:
            return False

        self.layout.ids = self.layout.order()
        return True

    def place_of(self, video_id: str) -> int | None:
        if video_id not in self.layout.ids:
            return None
        return self.layout.ids.index(video_id)

    def put_back(self, video_id: str, place: object) -> None:
        if isinstance(place, int):
            self.layout.ids.insert(min(place, len(self.layout.ids)), video_id)
            return
        self.layout.add([video_id])

    # --- what is shown ---

    def fit_to_shapes(self) -> None:
        # on Auto, and in Fit Shapes, the lines go by them
        if self._is_shapes or (self.layout.is_match_shapes and not self.layout.size):
            self._grid.lay_out_again()

    def boxes_in(self, width: int, height: int) -> list[tuple[str, Box]]:
        self._fit_to(width, height)
        return self.layout.boxes(self._grid.weights)

    def widgets(self) -> list[QWidget]:
        return [vb for vb, _box in self._cells()]

    def cells_in(self, width: int, height: int) -> list[tuple[QWidget, Box]]:
        # on Auto, the lines go by the area too, so they are chosen anew
        # each time it is laid out: as the window is resized among them
        self._fit_to(width, height)
        return self._cells()

    def _cells(self) -> list[tuple[QWidget, Box]]:
        cells: list[tuple[QWidget, Box]] = []
        for video_id, box in self.layout.boxes(self._grid.weights):
            vb = self._ctx.video_blocks.by_video_id(video_id)
            if vb is not None:
                cells.append((vb, box))
        return cells

    def _fit_to(self, width: int, height: int) -> None:
        # those known: one not in it is taken to be of the usual shape
        shapes = {
            vb.video_id: vb.picture_shape
            for vb in self._ctx.video_blocks
            if vb.picture_shape is not None
        }
        self.layout.fit_to(width, height, shapes)

    def has_lines(self) -> bool:
        # in Fit Shapes, they go by the videos' shapes
        return not self._is_shapes

    def own_lines(self) -> Mapping[int, int]:
        return self.layout.own_lines()

    def is_columns(self) -> bool:
        return self.layout.is_columns()

    def fit_cells(self) -> list[FitCell]:
        """Those of a line with lines of its own go between them, along
        it."""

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
