"""Fixed Grid: so many rows and columns, the videos in its cells, some of them
covering more than one."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from PyQt6.QtWidgets import QMessageBox, QWidget

from gridplayer.dialogs.input_dialog import QFixedGridSizeDialog
from gridplayer.models.grid_state import GridCell, GridState
from gridplayer.params.static import (
    GRID_TEMPLATES,
    MAX_FIXED_SIZE,
    GridMode,
    GridTemplate,
)
from gridplayer.player.managers.grid_kind import GridKind
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.layout import EVEN, Box, GridLayout, grid_box
from gridplayer.utils.layout.flow_layout import DEFAULT_SHAPE
from gridplayer.utils.layout.lines import FitCell
from gridplayer.utils.qt import count_txt, translate
from gridplayer.widgets.empty_cell import EmptyCell
from gridplayer.widgets.messagebox import QCustomMessageBox

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.widgets.video_block_context import BlockContext

# a video's cell made a step bigger or smaller: rows and columns more
CELL_STEPS = {
    "bigger": (1, 1),
    "smaller": (-1, -1),
    "wider": (0, 1),
    "narrower": (0, -1),
    "taller": (1, 0),
    "shorter": (-1, 0),
}


class FixedGrid(GridKind[GridLayout]):
    """So many rows and columns (see GridKind)."""

    def __init__(self, grid: GridManager, context: BlockContext) -> None:
        super().__init__(grid, context)

        self.layout = GridLayout(
            max_rows=Settings().get("playlist/grid_rows"),
            max_cols=Settings().get("playlist/grid_cols"),
            preallocate=Settings().get("playlist/grid_preallocate"),
        )
        # those shown for the cells no video covers, and where each is
        self._empty_cells: dict[EmptyCell, tuple[int, int]] = {}

    # --- its state ---

    def state(self) -> dict[str, Any]:
        return {
            "rows": self.layout.max_rows,
            "cols": self.layout.max_cols,
            "preallocate": self.layout.preallocate,
            "cells": list(self.layout.cells),
        }

    def load(self, state: GridState) -> None:
        self.layout.max_rows = max(1, state.rows)
        self.layout.max_cols = max(1, state.cols)
        self.layout.preallocate = state.preallocate
        self.layout.cells = [cell.model_copy() for cell in state.cells]

        if state.mode == GridMode.FIXED:
            self.layout.resize(
                self.layout.max_rows, self.layout.max_cols, self.layout.preallocate
            )
            # one kept while every cell was shown, as Edit Grid does
            self.layout.compact_edges()

    # --- its size ---

    def size_text(self) -> str:
        return f"{self.layout.max_cols}x{self.layout.max_rows}"

    def ask_size(self) -> None:
        """A Fixed Grid of the size asked for; from another mode, whether
        to show all its cells is asked too."""

        with self._grid.undoable():
            self.ask_and_apply(include_preallocate=not self._grid.is_fixed())

    def ask_and_apply(self, *, include_preallocate: bool) -> None:
        if self._grid.is_fixed():
            rows, cols = self.layout.max_rows, self.layout.max_cols
            preallocate = self.layout.preallocate
        else:
            cols, rows = self._grid.grid_dimensions
            preallocate = False

        result = QFixedGridSizeDialog.get_size(
            parent=self._grid.parent(),
            rows=rows,
            cols=cols,
            preallocate=preallocate,
            include_preallocate=include_preallocate,
        )
        if result is None:
            return

        new_rows, new_cols, new_preallocate = result
        if not self.apply(new_rows, new_cols, new_preallocate):
            return

        self._keep_size(new_rows, new_cols)
        if include_preallocate:
            PlaylistSettings().set("playlist/grid_preallocate", new_preallocate)

    def make(self) -> bool:
        """A Fixed Grid of the size the grid is now, the videos in their
        order, to edit its cells."""

        if self._grid.is_fixed():
            return True

        cols, rows = self._grid.grid_dimensions
        with self._grid.undoable():
            if not self.apply(rows, cols, preallocate=False):
                return False
            self._keep_size(rows, cols)
            PlaylistSettings().set("playlist/grid_preallocate", False)
        return True

    def apply(self, rows: int, cols: int, preallocate: bool) -> bool:
        """The grid made a Fixed Grid of this size, or resized to it, the
        videos there is no room for closed. False if that was cancelled."""

        if self._grid.is_fixed():
            return self._resize(rows, cols, preallocate)

        ordered = self._grid.live_order()
        extra_ids = ordered[rows * cols :]
        keep_ids = ordered[: rows * cols]
        if extra_ids and not self._confirm_overflow(rows * cols, len(extra_ids)):
            return False

        # where they were, while they are there
        self._grid.remember_closing(extra_ids)

        self._grid.turn_fixed()
        self.layout.max_rows = rows
        self.layout.max_cols = cols
        self.layout.preallocate = preallocate
        self.layout.pack_flow(keep_ids)
        if extra_ids:
            self._grid.close_videos(extra_ids)
            return True

        self._grid.layout_changed.emit()
        return True

    def _resize(self, rows: int, cols: int, preallocate: bool) -> bool:
        snapshot = self.layout.copy()
        leftover = self.layout.resize(rows, cols, preallocate)

        if leftover:
            if not self._confirm_overflow(rows * cols, len(leftover)):
                self.layout = snapshot
                return False
            self._grid.remember_closing(leftover)
            self._grid.close_videos(leftover)
            return True

        self._grid.layout_changed.emit()
        return True

    def leave(self) -> bool:
        """Removing its empty cells is asked about first."""

        holes = self.layout.empty_positions(preallocate=False)
        if holes and self._ctx.video_blocks:
            is_removed = QCustomMessageBox.confirm(
                self._grid.parent(),
                translate("Dialog - Set grid size", "Set grid size", "Header"),
                translate("Dialog - Set grid size", "Remove the empty cells?"),
                translate("Dialog - Set grid size", "Remove"),
                info=translate("Dialog - Set grid size", "Videos keep their order."),
            )
            if not is_removed:
                return False

        self.let_go()
        return True

    def let_go(self) -> None:
        self._grid.keep_order(self.layout.order())
        self.layout.cells = []

    def toggle_preallocate(self) -> None:
        if not self._grid.is_fixed():
            return

        with self._grid.undoable():
            self.layout.preallocate = not self.layout.preallocate
            if not self.layout.preallocate:
                self.layout.compact_edges()
            PlaylistSettings().set("playlist/grid_preallocate", self.layout.preallocate)
            self._grid.layout_changed.emit()

    def _keep_size(self, rows: int, cols: int) -> None:
        # the playlist's own values: a Fixed Grid of this size
        session = PlaylistSettings()
        session.set("playlist/grid_mode", GridMode.FIXED)
        session.set("playlist/grid_rows", rows)
        session.set("playlist/grid_cols", cols)

    def _confirm_overflow(self, capacity: int, count: int) -> bool:
        return QCustomMessageBox.confirm(
            self._grid.parent(),
            translate("Dialog - Set grid size", "Set grid size", "Header"),
            translate("Dialog - Set grid size", "Close {COUNT} videos?").format(
                COUNT=count_txt(count)
            ),
            translate("Dialog - Set grid size", "Close Videos"),
            info=translate(
                "Dialog - Set grid size", "This grid holds {CAPACITY} videos."
            ).format(CAPACITY=count_txt(capacity)),
            is_destructive=True,
            icon=QMessageBox.Icon.Warning,
        )

    # --- its templates ---

    def is_template(self, name: str) -> bool:
        return self.is_shaped_as(GRID_TEMPLATES[name])

    def is_shaped_as(self, template: GridTemplate) -> bool:
        return self._grid.is_fixed() and self.layout.is_template(template)

    def template_now(self) -> GridTemplate | None:
        """The Fixed Grid there is as a template: its size and its big
        cells, row by row. None for a grid that is not a Fixed Grid."""

        if not self._grid.is_fixed():
            return None

        big = sorted(
            (c.row, c.col, c.rowspan, c.colspan) for c in self.layout.big_cells()
        )
        return GridTemplate(self.layout.max_cols, self.layout.max_rows, tuple(big))

    def set_template(self, name: str) -> None:
        self.apply_template(GRID_TEMPLATES[name])

    def apply_template(self, template: GridTemplate) -> None:
        """A Fixed Grid with big cells, the videos put in it in their order,
        the first in the first big cell."""

        ordered = self._grid.live_order()
        capacity = len(template.places())
        extra_ids = ordered[capacity:]
        if extra_ids and not self._confirm_overflow(capacity, len(extra_ids)):
            return

        # where they were, while they are there
        self._grid.remember_closing(extra_ids)

        with self._grid.undoable():
            self._grid.turn_fixed()
            self.layout.apply_template(template, ordered[:capacity])
            self._grid.weights = EVEN
            self._keep_size(template.rows, template.cols)

            if extra_ids:
                self._grid.close_videos(extra_ids)
            else:
                self._grid.layout_changed.emit()

    # --- how many cells a video's covers ---

    def span_of(self, video_id: str) -> tuple[int, int] | None:
        """How many rows and columns a video's cell covers."""

        return self.layout.span_of(video_id)

    def room(self) -> tuple[int, int]:
        """The rows and columns a cell can cover, at most."""

        return self.layout.max_rows, self.layout.max_cols

    def can_set_span(self, video_id: str, rowspan: int, colspan: int) -> bool:
        return self.layout.copy().set_span(video_id, rowspan, colspan)

    def set_span(self, video_id: str, rowspan: int, colspan: int) -> None:
        if self.layout.span_of(video_id) == (rowspan, colspan):
            return

        if not self._set_span(video_id, rowspan, colspan):
            self._warn_no_room()

    def can_size_cells(self) -> bool:
        return self.layout.max_rows * self.layout.max_cols > 1

    def can_shape_cells(self) -> bool:
        return True

    def can_step(self, step: str, video_id: str) -> bool:
        """Whether there is room to make a video's cell a step bigger or
        smaller."""

        rows, cols = CELL_STEPS[step]
        return self.layout.step_span(video_id, rows, cols) is not None

    def step(self, step: str, video_id: str) -> None:
        """A video's cell made a step bigger or smaller (see CELL_STEPS),
        the videos in the way moved to make room. Bigger, where there is no
        room for a row and a column more, takes one of them (see
        GridLayout.steps)."""

        rows, cols = CELL_STEPS[step]
        span = self.layout.step_span(video_id, rows, cols)
        if span is not None:
            self._set_span(video_id, *span)
        elif self.layout.steps(video_id, rows, cols):
            self._warn_no_room()

    def is_any_sized(self) -> bool:
        return bool(self.layout.big_cells())

    def is_sized(self, video_id: str) -> bool:
        return self.layout.span_of(video_id) not in {None, (1, 1)}

    def reset_sizes(self) -> None:
        """One cell for each video, those not big staying where they are."""

        for cell in self.layout.big_cells():
            self.layout.set_span(cell.video_id, 1, 1)

    def reset_size(self, video_id: str) -> None:
        self.set_span(video_id, 1, 1)

    def _set_span(self, video_id: str, rowspan: int, colspan: int) -> bool:
        with self._grid.undoable():
            if not self.layout.set_span(video_id, rowspan, colspan):
                return False
            self._grid.layout_changed.emit()
            return True

    def _warn_no_room(self) -> None:
        self._grid.warning.emit(
            translate("Warning", "No room in the grid to make the cell bigger.")
        )

    # --- its cells edited by hand (see GridEditManager) ---

    def set_editing(self, is_editing: bool) -> None:
        """Every cell shown, as with Show All Cells, the empty ones kept,
        while its cells are edited."""

        if self.layout.is_editing == is_editing:
            return

        self.layout.is_editing = is_editing
        if not is_editing:
            self.layout.compact_edges()
        self._grid.layout_changed.emit()

    def can_place(
        self, video_id: str, row: int, col: int, rowspan: int, colspan: int
    ) -> bool:
        return self._grid.is_fixed() and self.layout.can_place(
            video_id, row, col, rowspan, colspan
        )

    def place(
        self, video_id: str, row: int, col: int, rowspan: int, colspan: int
    ) -> bool:
        """A video's cell moved or resized (see GridLayout.place)."""

        if not self._grid.is_fixed():
            return False

        with self._grid.undoable():
            if not self.layout.place(video_id, row, col, rowspan, colspan):
                return False
            self._grid.layout_changed.emit()
            return True

    def can_resize(self, rows: int, cols: int) -> bool:
        """Whether it can have this size with no video closed: those it cuts
        off go into its empty cells."""

        if not self._grid.is_fixed():
            return False
        if not (1 <= rows <= MAX_FIXED_SIZE and 1 <= cols <= MAX_FIXED_SIZE):
            return False
        return not self.layout.copy().resize(rows, cols)

    def resize(self, rows: int, cols: int) -> bool:
        if not self.can_resize(rows, cols):
            return False

        with self._grid.undoable():
            self.layout.resize(rows, cols)

            session = PlaylistSettings()
            session.set("playlist/grid_rows", rows)
            session.set("playlist/grid_cols", cols)
            self._grid.layout_changed.emit()
        return True

    # --- videos that come, go and move ---

    def drop_mode(self) -> GridMode:
        return GridMode.FIXED

    def add(self, video_ids: list[str], is_any_gone: bool) -> list[str]:
        leftover = super().add(video_ids, is_any_gone)
        self.layout.compact_edges()
        return leftover

    def place_of(self, video_id: str) -> GridCell | None:
        return next((c for c in self.layout.cells if c.video_id == video_id), None)

    def put_back(self, video_id: str, place: object) -> None:
        """A video opened again in the cell it had (see place_of), if it is
        free, else where a new one goes."""

        if isinstance(place, GridCell) and self.layout.put_back(
            place.model_copy(update={"video_id": video_id})
        ):
            return
        self.layout.add([video_id])

    # --- what is shown ---

    def shows_empty_cells(self) -> bool:
        return self.layout.shows_every_cell

    def boxes_in(self, width: int, height: int) -> list[tuple[str, Box]]:
        weights = self._grid.weights
        return [(cell.video_id, box) for cell, box in self.layout.boxes(weights)]

    def widgets(self) -> list[QWidget]:
        self._add_empty_cells()
        return [widget for widget, _box in self._cells()]

    def cells_in(self, width: int, height: int) -> list[tuple[QWidget, Box]]:
        # the lines between the cells go where they are moved to, as they are
        return self._cells()

    @property
    def empty_cells(self) -> Sequence[EmptyCell]:
        return tuple(self._empty_cells)

    def position_of_empty(self, widget: QWidget) -> tuple[int, int] | None:
        """The row and column of an empty cell, None for another widget."""

        if not isinstance(widget, EmptyCell):
            return None
        return self._empty_cells.get(widget)

    def _add_empty_cells(self) -> None:
        """An empty cell for each place in the grid no video covers."""

        for position in self.layout.empty_positions():
            self._empty_cells[EmptyCell(parent=self._grid.parent())] = position

    def discard_empty_cells(self) -> None:
        for empty in self._empty_cells:
            empty.hide()
            empty.deleteLater()
        self._empty_cells = {}

    def _cells(self) -> list[tuple[QWidget, Box]]:
        """The videos and the empty cells, each with where it goes."""

        cols, rows = self.layout.displayed_size()
        weights = self._grid.weights

        cells: list[tuple[QWidget, Box]] = []
        for cell, box in self.layout.boxes(weights):
            vb = self._ctx.video_blocks.by_video_id(cell.video_id)
            if vb is not None:
                cells.append((vb, box))

        for empty, (row, col) in self._empty_cells.items():
            # no longer shown, the grid not laid out again yet: Edit Grid left
            # by going into Single Mode
            if row >= rows or col >= cols:
                continue

            cells.append((empty, grid_box(row, col, rows, cols, weights=weights)))

        return cells

    def has_lines(self) -> bool:
        return True

    def fit_cells(self) -> list[FitCell]:
        """The empty ones are taken to be DEFAULT_SHAPE."""

        cells = [
            FitCell.at(
                cell.row,
                cell.col,
                self._grid.shape_of(cell.video_id),
                cell.rowspan,
                cell.colspan,
            )
            for cell in self.layout.cells
            if cell.video_id
        ]
        cells.extend(
            FitCell.at(row, col, DEFAULT_SHAPE)
            for row, col in self.layout.empty_positions()
        )
        return cells
