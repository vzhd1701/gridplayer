from collections.abc import Callable, Mapping
from functools import partial

from PyQt6.QtCore import QRect

from gridplayer.params.static import GridMode
from gridplayer.player.managers.layout_edit import LayoutEditManager
from gridplayer.widgets.grid_editor import EditCell, GridEditor
from gridplayer.widgets.grid_span_picker import GridSpanPicker
from gridplayer.widgets.layout_editor import LayoutEditor


class GridEditManager(LayoutEditManager[GridEditor]):
    """Edit Grid (see cmd_edit_grid): the cells of a Fixed Grid resized and
    moved by hand, in a GridEditor over the grid, until Done.

    An Auto grid is made a Fixed Grid of the size it is first, which Undo
    takes back. While it lasts, every cell of the grid is shown, as with
    Show All Cells, so a video can take the empty ones. A line moved is one
    change to undo, however far.
    """

    name = "grid_edit"

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "toggle": self.cmd_edit_grid,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_editing": self.is_editing_grid,
        }

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "pick_grid_cell_span": self.cmd_pick_grid_cell_span,
        }

    def is_editing_grid(self) -> bool:
        """Whether the cells or the tiles are edited."""

        return self.is_editing() or self._app.tile_edit.is_editing()

    def cmd_edit_grid(self) -> None:
        """Edit Grid: the editor of what is shown, as it is: a Fixed Grid's
        or Free Tiles'; an Auto grid made a Fixed Grid of its cells, but Fit
        Shapes made Free Tiles, its videos' sizes only there as they are.
        Done, if either is up."""

        if self.is_editing():
            self.stop()
        elif self._app.tile_edit.is_editing():
            self._app.tile_edit.cmd_edit_free_tiles()
        elif self._app.single_mode.is_on:
            return
        elif self._app.grid.is_free() or self._app.grid.is_mode(GridMode.AUTO_SHAPES):
            self._app.tile_edit.cmd_edit_free_tiles()
        else:
            self.cmd_edit_grid_cells()

    def cmd_edit_grid_cells(self, switched_from: LayoutEditor | None = None) -> None:
        if self.is_editing():
            self.stop()
            return

        if self._app.single_mode.is_on or not self._app.grid.fixed.make():
            return

        self._app.grid.fixed.set_editing(True)

        editor = GridEditor(
            can_place=self._app.grid.fixed.can_place,
            can_resize=self._app.grid.fixed.can_resize,
            lines=self._app.grid.grid_lines,
            is_snapping=self._app.grid_lines.is_snapping,
            can_fit_lines=self._app.grid.is_grid_lines_fittable,
            can_reset_lines=self._app.grid.is_grid_lines_moved,
            can_undo=self._app.grid.can_undo,
            can_redo=self._app.grid.can_redo,
            can_reopen=self._app.closed_videos.has_any,
            parent=self.parent(),
        )
        editor.place_requested.connect(self._app.grid.fixed.place)
        editor.size_requested.connect(self._app.grid.fixed.resize)
        editor.close_requested.connect(self._close_video)
        editor.line_started.connect(self._app.grid.begin_grid_change)
        editor.weights_changed.connect(self._app.grid.set_grid_weights)
        # one change to undo, however far it was moved
        editor.line_finished.connect(self._refreshing(self._app.grid.end_grid_change))
        editor.snapping_toggled.connect(self._app.grid_lines.toggle_snapping)
        editor.fit_lines_requested.connect(
            self._refreshing(self._app.grid.cmd_fit_grid_lines)
        )
        editor.reset_lines_requested.connect(
            self._refreshing(self._app.grid.cmd_reset_grid_lines)
        )
        self._open(editor, switched_from)

    def _closing(self, editor: LayoutEditor) -> None:
        self._app.grid.fixed.set_editing(False)

    def refresh(self) -> None:
        """The editor where the grid is, with its cells as they are now: the
        tiles' instead once the grid is Free Tiles, done with once it is
        neither, or one video fills the window."""

        if self._editor is None:
            return

        if self._app.single_mode.is_on or not self._app.grid.is_fixed():
            self._leave()
            return

        state = self._app.grid.grid_state()
        cells = []
        for cell in state.cells:
            name = self._name_of(cell.video_id)
            if name is None:
                continue
            cells.append(
                EditCell(
                    cell.video_id,
                    name,
                    cell.row,
                    cell.col,
                    cell.rowspan,
                    cell.colspan,
                )
            )

        self._editor.setGeometry(self._app.grid.grid_area())
        self._editor.set_grid(
            state.rows, state.cols, state.col_weights, state.row_weights, cells
        )

    def cmd_pick_grid_cell_span(
        self, video_id: str, under: QRect
    ) -> GridSpanPicker | None:
        """A video's cell's size picked, from the button for it on the
        video, under it on the screen. Returns the picker shown."""

        span = self._app.grid.fixed.span_of(video_id)
        if span is None or not self._app.grid.is_grid_cell_shapable():
            return None

        picker = GridSpanPicker(
            *self._app.grid.fixed.room(),
            span,
            partial(self._app.grid.fixed.can_set_span, video_id),
            parent=self.parent(),
        )
        picker.picked.connect(partial(self._app.grid.fixed.set_span, video_id))
        picker.popup_under(under)
        return picker
