from collections.abc import Callable, Mapping
from typing import Any

from PyQt6.QtCore import QEvent, QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QMouseEvent

from gridplayer.player.managers.base import EventFilter, FilterScope
from gridplayer.player.managers.layout_drag import LayoutDragManager
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.layout.lines import LINE_REACH, Line, LineDrag, MovableLines
from gridplayer.utils.qt import is_modal_open
from gridplayer.widgets.grid_line_mark import GridLineMark, GridLineTag


class GridLinesManager(LayoutDragManager[LineDrag]):
    """Dragging the lines between the cells, to size them by hand.

    Within LINE_REACH of a line, the pointer turns to a resize one. Pressed
    there, the left button moves it, the line shown and the cells on either
    side resized as it goes. With "Snap Lines" on, it snaps where a video
    next to it just fits its cell, where the cells on either side are the
    same size, and with Link Rows off, in line with the row before or
    after (see GridLines.snaps), a word beside it saying which, unless Alt
    is held. Esc puts it back where it was. A double click evens out all
    the lines its way: the columns, the rows, or those of its row.

    The line is shown while it is held, and with "Show grid lines on
    hover" while the pointer is on it. It is a window of its own, always on
    top, so it goes as soon as the pointer is seen to have left the
    player's windows, for another application's window come over them, say,
    or the application is no longer the active one.
    """

    name = "grid_lines"

    # Snap Lines turned on or off
    snapping_changed = pyqtSignal()

    event_filters = (
        # takes a press on a line between cells before anything else would
        EventFilter(FilterScope.APP, 30),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # the line the pointer is on, and the one being moved
        self._hover: Line | None = None
        self._drag: LineDrag | None = None
        self._is_drag_single = False
        # where the cells were when it was pressed on
        self._area = QRect()

        self._mark: GridLineMark | None = None
        self._tag: GridLineTag | None = None

        # the pointer has left the window it was on, and come to none of the
        # player's since: going from one of its windows to the next, as from
        # a cell's overlay to the next cell's, it comes to the next at once
        self._is_pointer_out = False

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "toggle_shown": self.toggle_show_on_hover,
            "toggle_snap": self.toggle_snapping,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_shown": self.is_show_on_hover,
            "is_snap": self.is_snapping,
        }

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            **super().event_map,
            QEvent.Type.Enter: self.pointer_enter,
            QEvent.Type.Leave: self.pointer_leave,
        }

    def is_show_on_hover(self) -> bool:
        return PlaylistSettings().get("playlist/show_grid_lines")

    def toggle_show_on_hover(self) -> None:
        PlaylistSettings().set("playlist/show_grid_lines", not self.is_show_on_hover())

        if self._drag is None:
            self._hide_mark()
            self._hover_under_pointer()

    def is_snapping(self) -> bool:
        return PlaylistSettings().get("playlist/grid_line_snap")

    def toggle_snapping(self) -> None:
        PlaylistSettings().set("playlist/grid_line_snap", not self.is_snapping())
        self.snapping_changed.emit()

    def pointer_enter(self) -> None:
        self._is_pointer_out = False

    def pointer_leave(self) -> None:
        # seen to by the check, unless it comes to another of the windows
        self._is_pointer_out = True

    def mouse_move(self, event: QMouseEvent) -> bool | None:
        self._is_pointer_out = False

        if self._drag is None:
            if event.buttons() == Qt.MouseButton.NoButton:
                self._hover_under_pointer()
            return None

        if not event.buttons() & Qt.MouseButton.LeftButton:
            # let go of somewhere the release never came from
            self._finish()
            return None

        self._move_to(QCursor.pos(), event.modifiers())
        return True

    def mouse_double_click(self, event: QMouseEvent) -> bool | None:
        if event.button() != Qt.MouseButton.LeftButton:
            return None

        # the second press of it took the line
        if self._drag is not None:
            line, lines = self._drag.line, self._drag.lines
            self._finish()
        else:
            found = self._line_under_pointer()
            if found is None:
                return None
            line, lines, _area = found

        self._app.grid.begin_grid_change()
        self._app.grid.set_grid_weights(lines.evened(line))
        self._app.grid.end_grid_change()

        self._swallowed_buttons.add(event.button())
        return True

    def _press(self, event: QMouseEvent) -> bool | None:
        if event.button() != Qt.MouseButton.LeftButton:
            return None

        found = self._line_under_pointer()
        if found is None:
            return None

        line, lines, area = found
        self._start(line, lines, area)
        self._swallowed_buttons.add(event.button())
        return True

    def _leave(self) -> None:
        self._set_hover(None)

    def _line_under_pointer(self) -> tuple[Line, MovableLines, QRect] | None:
        """The line the pointer is on, if one can be moved now, with the
        lines and where the grid is on the screen."""

        if is_modal_open() or self._ctx.is_drag_ui or self._is_pointer_taken():
            return None

        lines = self._app.grid.movable_lines()
        if lines is None:
            return None

        area = self._app.grid.grid_area()
        pos = QCursor.pos()
        if not area.contains(pos):
            return None

        # the List window over it
        if self.is_elsewhere_at(pos):
            return None

        local = pos - area.topLeft()
        line = lines.line_at(local.x(), local.y(), LINE_REACH)
        if line is None:
            return None

        return line, lines, area

    def _hover_under_pointer(self) -> None:
        found = None if self._is_pointer_out else self._line_under_pointer()

        if found is None:
            self._set_hover(None)
            return

        line, lines, area = found
        self._set_hover(line)

        if self.is_show_on_hover():
            position = lines.position(line)
            self._show_mark(lines, area, line, position, is_snapped=False)

    def _set_hover(self, line: Line | None) -> None:
        self._hover = line

        if line is None:
            if self._drag is None:
                self._hide_mark()
                self._set_cursor(None)
                self._check_timer.stop()
            return

        self._set_cursor(_cursor_of(line))
        self._check_timer.start()

    def _start(self, line: Line, lines: MovableLines, area: QRect) -> None:
        self._drag = LineDrag(line, lines)
        self._area = area
        # the strip's edge, or the grid's lines
        self._is_drag_single = self._app.single_mode.is_on
        self._begin_drag()

        self._set_cursor(_cursor_of(line))
        self._show_mark(lines, area, line, lines.position(line), is_snapped=False)

    def _move_to(self, global_pos: QPoint, modifiers: Qt.KeyboardModifier) -> None:
        drag = self._drag
        if drag is None:
            return

        if self._is_drag_gone():
            self._finish()
            return

        line = drag.line

        local = global_pos - self._area.topLeft()
        position = local.x() if line.is_column else local.y()
        is_snapping = (
            not modifiers & Qt.KeyboardModifier.AltModifier and self.is_snapping()
        )

        weights = drag.moved(position, is_snapping)
        self._app.grid.set_grid_weights(weights)

        position = drag.position(weights)
        is_snapped = drag.target is not None
        self._show_mark(drag.lines, self._area, line, position, is_snapped)

        if self._tag is None:
            self._tag = GridLineTag(self.parent())
        self._tag.show_snap(
            drag.target, line.is_column, position, global_pos, self._area
        )

    def _finish(self) -> None:
        self._end_drag()
        self._drag = None

        self._hide_mark()
        self._hide_tag()

        # still on it, or gone
        self._hover_under_pointer()

    def _cancel(self) -> None:
        if self._drag is not None and not self._is_drag_gone():
            self._app.grid.set_grid_weights(self._drag.before)

        self._finish()

    def _is_drag_gone(self) -> bool:
        # Single Mode come or gone while the line was held: its weights
        # are not for the lines there are now
        return self._is_drag_single != self._app.single_mode.is_on

    def _show_mark(
        self,
        lines: MovableLines,
        area: QRect,
        line: Line,
        position: int,
        is_snapped: bool,
    ) -> None:
        if self._mark is None:
            self._mark = GridLineMark(self.parent())

        start, end = lines.span(line)
        if line.is_column:
            origin, across = area.x(), area.y()
        else:
            origin, across = area.y(), area.x()

        self._mark.show_line(
            line.is_column,
            origin + position,
            across + start,
            across + end,
            is_snapped,
        )

    def _hide_tag(self) -> None:
        if self._tag is not None and self._tag.isVisible():
            self._tag.hide()

    def _hide_mark(self) -> None:
        if self._mark is not None and self._mark.isVisible():
            self._mark.hide()


def _cursor_of(line: Line) -> Qt.CursorShape:
    return (
        Qt.CursorShape.SplitHCursor if line.is_column else Qt.CursorShape.SplitVCursor
    )
