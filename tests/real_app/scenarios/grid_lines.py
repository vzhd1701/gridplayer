"""The line between two cells is dragged with the mouse: the pointer turns
over it, the line shows once pressed, the cells go with it, it snaps where
the phone video
just fits, and not with Alt held. Esc puts it back, a double click evens
it out, and none of it is a click or a drag of a video. Undo takes a
drag back. Fit Lines to
Videos and Reset Lines do it from the menu, and Fit Shapes has no lines.
A short last row that Fill Gaps spreads has lines of its own, moved apart
from the columns over it, and with Link Rows off every row has, snapping
in line with the next. The line shows as soon as the pointer is on it,
and goes once the pointer leaves, unless "Show grid lines on hover" is off.
"""

import shutil

from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.grid_state import GridState
from gridplayer.params.static import GridMode
from tests.real_app.support.cells import open_videos
from tests.real_app.support.grid import grid_point, line_word
from tests.real_app.support.mouse import mouse, pointer_shape

# side by side, the phone video's whole picture is 300 * 9 / 16 wide, and
# the 16:9 one's 533: just more than there is. Small enough for the
# offscreen screen, 800 by 600, which the line's window is kept inside
WIDTH, HEIGHT = 700, 300
PHONE_FITS = 168.75
# the middles of two rows
TOP, BOTTOM = HEIGHT // 4, HEIGHT * 3 // 4


def _lines_manager(d):
    return d.managers.grid_lines


def _widths(d):
    return [cell.geometry().width() for cell in d.cells]


def _row_widths(d, top):
    return [c.geometry().width() for c in d.cells if (c.geometry().top() == 0) == top]


def _on_grid(d, x, y=HEIGHT // 2) -> QPoint:
    return grid_point(d, x, y)


def _mark(d):
    mark = _lines_manager(d)._mark
    if mark is None or not mark.isVisible():
        return None
    return mark.geometry()


def scenario(d):
    shapes = d.media.shapes
    open_videos(d, shapes / "phone.mp4", shapes / "square.mp4", size=(WIDTH, HEIGHT))
    d.wait_until(lambda: not any(c.video_params.is_paused for c in d.cells), "playing")

    d.stays(
        "side by side, even", lambda: _widths(d) == [350, 350], 0.5, lambda: _widths(d)
    )

    d.part(_shown_on_hover)
    d.part(_dragged_and_snapped)
    d.part(_esc_puts_it_back)
    d.part(_drag_undone_and_redone)
    d.part(_double_click_evens_out)
    d.part(_from_the_menu)
    d.part(_snapping_off)
    d.part(_fixed_grid)
    d.part(_no_lines_in_fit_shapes)
    d.part(_fill_gaps)
    d.part(_gone_once_the_pointer_leaves)
    d.part(_a_sixth_video_fills_the_row)
    d.part(_link_rows_off)
    d.part(_link_rows_on)
    d.part(_link_rows_named_by_the_layout)


def _shown_on_hover(d):
    """Over the line: the pointer turns, the line shows."""

    mouse(d, "move", _on_grid(d, 300))
    d.check("no line away from it", pointer_shape() is None and _mark(d) is None)

    mouse(d, "move", _on_grid(d, 348))
    d.check(
        "resize pointer on it",
        pointer_shape() == Qt.CursorShape.SplitHCursor,
        pointer_shape(),
    )
    d.check("the line shown on hover", _mark(d) is not None, _mark(d))


def _dragged_and_snapped(d):
    """Dragged: the line shows, the cells go with it, live."""

    mouse(d, "press", _on_grid(d, 348))
    mark = _mark(d)
    d.check(
        "the line shown on it",
        mark is not None
        and mark.width() == 4
        and mark.height() == HEIGHT
        and mark.x() + mark.width() // 2 == _on_grid(d, 350).x(),
        mark,
    )
    mouse(d, "move", _on_grid(d, 300))
    mouse(d, "move", _on_grid(d, 250))
    d.check("cells follow the line", _widths(d) == [250, 450], _widths(d))
    d.shot("1_dragged")

    # near where the phone video just fits, it snaps there
    mouse(d, "move", _on_grid(d, 174))
    d.check("snapped where the phone fits", _widths(d)[0] == 169, _widths(d))
    mark = _mark(d)
    d.check("snapped line thicker", mark is not None and mark.width() == 6, mark)
    d.check(
        "says why: the video on the left fits",
        line_word(d) == "Left fits",
        line_word(d),
    )
    d.shot("2_snapped")

    # Alt held: no snapping
    mouse(d, "move", _on_grid(d, 174), modifiers=Qt.KeyboardModifier.AltModifier)
    d.check("with Alt where the pointer is", _widths(d)[0] == 174, _widths(d))
    d.check("with Alt nothing said", line_word(d) is None, line_word(d))

    # the cells even
    mouse(d, "move", _on_grid(d, 345))
    d.check("snapped even", _widths(d) == [350, 350], _widths(d))
    d.check("says why: even", line_word(d) == "Even", line_word(d))

    mouse(d, "move", _on_grid(d, 174))
    mouse(d, "release", _on_grid(d, 174))
    d.check("left where it was let go", _widths(d)[0] == 169, _widths(d))
    weights = d.managers.grid.grid_state().col_weights
    d.check("kept in the grid state", len(weights) == 2, weights)
    d.check(
        "no click: still playing",
        not any(c.video_params.is_paused for c in d.cells),
    )
    d.check(
        "no video moved",
        [c.video_params.uri.name for c in d.cells] == ["phone.mp4", "square.mp4"],
    )


def _esc_puts_it_back(d):
    """Esc puts it back where it was pressed. Needs the line where the drag before
    left it."""

    mouse(d, "move", _on_grid(d, 170))
    mouse(d, "press", _on_grid(d, 170))
    mouse(d, "move", _on_grid(d, 450))
    d.check("dragged again", _widths(d)[0] == 450, _widths(d))
    QTest.keyClick(d.player, Qt.Key.Key_Escape)
    d.check_soon("Esc puts it back", lambda: _widths(d)[0] == 169, lambda: _widths(d))
    mouse(d, "release", _on_grid(d, 450))
    d.check("let go after Esc: no move", _widths(d)[0] == 169, _widths(d))
    d.check("no pointer left", pointer_shape() is None and _mark(d) is None)


def _drag_undone_and_redone(d):
    """The drag undone and done again, the one put back by Esc no change. Needs that
    drag to be the last change."""

    d.act(d.cells[0], "grid.undo")
    d.check("drag undone", _widths(d) == [350, 350], _widths(d))
    d.act(d.cells[0], "grid.redo")
    d.check("drag redone", _widths(d)[0] == 169, _widths(d))


def _double_click_evens_out(d):
    """A double click evens the lines out. Needs the line where the drag left it."""

    mouse(d, "move", _on_grid(d, 169))
    mouse(d, "double", _on_grid(d, 169))
    d.check("double click evens out", _widths(d) == [350, 350], _widths(d))
    d.act(d.cells[0], "grid.undo")
    d.check("double click undone", _widths(d)[0] == 169, _widths(d))
    d.act(d.cells[0], "grid.redo")
    d.check("not single mode", not d.managers.single_mode.is_on)
    d.check(
        "no click: still playing",
        not any(c.video_params.is_paused for c in d.cells),
    )


def _from_the_menu(d):
    cell = d.cells[0]
    d.act(cell, "grid.lines.fit_to_videos")
    d.check_soon(
        "fit: the phone video just fits",
        lambda: abs(_widths(d)[0] - PHONE_FITS) <= 1,
        lambda: _widths(d),
    )
    d.shot("3_fitted")
    d.act(cell, "grid.lines.reset")
    d.check_soon("reset: even", lambda: _widths(d) == [350, 350], lambda: _widths(d))


def _snapping_off(d):
    """Needs the lines even."""

    cell = d.cells[0]
    d.act(cell, "grid.lines.snap")
    mouse(d, "move", _on_grid(d, 349))
    mouse(d, "press", _on_grid(d, 349))
    mouse(d, "move", _on_grid(d, 174))
    d.check("snapping off: where the pointer is", _widths(d)[0] == 174, _widths(d))
    d.check("snapping off: nothing said", line_word(d) is None, line_word(d))
    mouse(d, "release", _on_grid(d, 174))
    d.act(cell, "grid.lines.snap")
    d.act(cell, "grid.lines.reset")
    d.pump(0.3)


def _fixed_grid(d):
    """Fixed Grid: the cells, and the empty one, go with the line at once, and the
    pointer finds it where it went."""

    d.managers.grid.apply_grid_config(
        GridState(mode=GridMode.FIXED, rows=1, cols=3, preallocate=True)
    )
    d.check_soon(
        "fixed: three even", lambda: _widths(d) == [233, 234], lambda: _widths(d)
    )
    mouse(d, "move", _on_grid(d, 467))
    mouse(d, "press", _on_grid(d, 467))
    mouse(d, "move", _on_grid(d, 600))
    mouse(d, "release", _on_grid(d, 600))
    d.check("fixed: moved at once", _widths(d) == [233, 367], _widths(d))
    mouse(d, "move", _on_grid(d, 300))
    mouse(d, "move", _on_grid(d, 599))
    d.check(
        "fixed: found where it went",
        pointer_shape() == Qt.CursorShape.SplitHCursor,
        pointer_shape(),
    )
    mouse(d, "move", _on_grid(d, 300))


def _no_lines_in_fit_shapes(d):
    """Fit Shapes lays the videos out by their shapes: no lines to move."""

    d.managers.grid.cmd_set_grid_mode(GridMode.AUTO_SHAPES)
    d.pump(0.5)
    mouse(d, "move", _on_grid(d, 300))
    line = d.managers.grid.grid_lines()
    d.check("no lines in Fit Shapes", line is None)
    actions = d.managers.actions.by_id
    for name in (
        "grid.lines.fit_to_videos",
        "grid.lines.reset",
        "grid.lines.snap",
        "grid.link_rows",
    ):
        actions[name].adapt()
        d.check(f"{name} hidden in Fit Shapes", actions[name].is_skipped)


def _fill_gaps(d):
    """Fill Gaps: three videos over two, the two with lines of their own."""

    for name in ("c.mp4", "d.mp4", "e.mp4"):
        shutil.copy(d.media.shapes / "square.mp4", d.out / name)
    d.open(*(d.out / name for name in ("c.mp4", "d.mp4", "e.mp4")))
    d.wait_until(lambda: len(d.cells) == 5, "five cells")
    d.managers.grid.apply_grid_config(
        GridState(mode=GridMode.AUTO_ROWS, is_fit=True, is_match_shapes=False, size=3)
    )
    d.managers.grid.cmd_reset_grid_lines()
    d.check_soon(
        "fill gaps: three over two",
        lambda: (
            _row_widths(d, True) == [233, 234, 233]
            and _row_widths(d, False) == [350, 350]
        ),
        lambda: (_row_widths(d, True), _row_widths(d, False)),
    )

    mouse(d, "move", _on_grid(d, 233, TOP))
    mouse(d, "press", _on_grid(d, 233, TOP))
    mouse(d, "move", _on_grid(d, 150, TOP))
    mouse(d, "release", _on_grid(d, 150, TOP))
    d.check(
        "a column moved: the short row stays",
        _row_widths(d, True)[0] == 150 and _row_widths(d, False) == [350, 350],
        (_row_widths(d, True), _row_widths(d, False)),
    )

    mouse(d, "move", _on_grid(d, 300, BOTTOM))
    mouse(d, "move", _on_grid(d, 233, BOTTOM))
    d.check("no column line in the short row", pointer_shape() is None, pointer_shape())
    mouse(d, "move", _on_grid(d, 351, BOTTOM))
    d.check(
        "the short row's own line",
        pointer_shape() == Qt.CursorShape.SplitHCursor,
        pointer_shape(),
    )
    mouse(d, "press", _on_grid(d, 351, BOTTOM))
    mouse(d, "move", _on_grid(d, 250, BOTTOM))
    mouse(d, "release", _on_grid(d, 250, BOTTOM))
    d.check(
        "its line moved: the columns stay",
        _row_widths(d, False) == [250, 450] and _row_widths(d, True)[0] == 150,
        (_row_widths(d, True), _row_widths(d, False)),
    )
    d.check(
        "kept",
        d.managers.grid.grid_state().line_weights != [],
        d.managers.grid.grid_state(),
    )


def _gone_once_the_pointer_leaves(d):
    """Shown on hover, gone once the pointer leaves, and not once turned off. Needs
    the short row's line where Fill Gaps left it."""

    mouse(d, "move", _on_grid(d, 300, BOTTOM))
    mouse(d, "move", _on_grid(d, 251, BOTTOM))
    mark = _mark(d)
    d.check("shown on hover", mark is not None and mark.width() == 4, mark)
    QApplication.sendEvent(d.player.windowHandle(), QEvent(QEvent.Type.Leave))
    d.check_soon(
        "gone once the pointer leaves", lambda: _mark(d) is None, lambda: _mark(d)
    )
    d.check_soon(
        "its pointer too", lambda: pointer_shape() is None, lambda: pointer_shape()
    )
    d.act(d.cells[0], "grid.lines.show")
    # back from elsewhere: Qt drops a move to where the last one was
    mouse(d, "move", _on_grid(d, 300, BOTTOM))
    mouse(d, "move", _on_grid(d, 251, BOTTOM))
    d.check("not shown on hover once off", _mark(d) is None, _mark(d))
    d.check(
        "its pointer still",
        pointer_shape() == Qt.CursorShape.SplitHCursor,
        pointer_shape(),
    )
    mouse(d, "move", _on_grid(d, 300, BOTTOM))
    d.act(d.cells[0], "grid.lines.show")


def _a_sixth_video_fills_the_row(d):
    """A sixth video fills the row: both rows have the columns. Needs the columns as
    Fill Gaps left them."""

    shutil.copy(d.media.shapes / "square.mp4", d.out / "f.mp4")
    d.open(d.out / "f.mp4")
    d.wait_until(lambda: len(d.cells) == 6, "six cells")
    d.check_soon(
        "full rows in the columns",
        lambda: (
            _row_widths(d, True)[0] == 150
            and _row_widths(d, False) == _row_widths(d, True)
        ),
        lambda: (_row_widths(d, True), _row_widths(d, False)),
    )


def _link_rows_off(d):
    """Link Rows off: nothing moves, until a row's line is moved. Needs two full
    rows, in the same columns."""

    columns = _row_widths(d, True)
    d.act(d.cells[0], "grid.link_rows")
    d.check_soon(
        "not linked",
        lambda: not d.managers.grid.grid_state().is_linked,
        lambda: d.managers.grid.grid_state(),
    )
    d.stays(
        "unlinked: nothing moved",
        lambda: _row_widths(d, True) == columns and _row_widths(d, False) == columns,
        0.3,
        lambda: (_row_widths(d, True), _row_widths(d, False)),
    )

    mouse(d, "move", _on_grid(d, 150, TOP))
    mouse(d, "press", _on_grid(d, 150, TOP))
    mouse(d, "move", _on_grid(d, 110, TOP))
    d.check(
        "the top row's line alone",
        _row_widths(d, True)[0] == 110 and _row_widths(d, False) == columns,
        (_row_widths(d, True), _row_widths(d, False)),
    )
    mark = _mark(d)
    d.check(
        "its line over the top row only",
        mark is not None and mark.height() == HEIGHT // 2,
        mark,
    )
    d.shot("4_unlinked")

    # back near the bottom row's line: in line with it
    mouse(d, "move", _on_grid(d, 155, TOP))
    d.check("snapped in line", _row_widths(d, True) == columns, _row_widths(d, True))
    d.check("says why: aligned", line_word(d) == "Aligned", line_word(d))
    mouse(d, "move", _on_grid(d, 110, TOP))
    mouse(d, "release", _on_grid(d, 110, TOP))


def _link_rows_on(d):
    """Link Rows on: the rows' lines where they are on average. Needs the top row's
    line moved with Link Rows off."""

    d.act(d.cells[0], "grid.link_rows")
    d.check_soon(
        "linked",
        lambda: d.managers.grid.grid_state().is_linked,
        lambda: d.managers.grid.grid_state(),
    )
    d.check_soon(
        "own lines gone",
        lambda: d.managers.grid.grid_state().line_weights == [],
        lambda: d.managers.grid.grid_state(),
    )
    d.check_soon(
        "linked: on average",
        lambda: (
            _row_widths(d, True)[0] == 130
            and _row_widths(d, False) == _row_widths(d, True)
        ),
        lambda: (_row_widths(d, True), _row_widths(d, False)),
    )


def _link_rows_named_by_the_layout(d):
    """Its name goes by the way the videos are laid out."""

    link = d.managers.actions.by_id["grid.link_rows"]
    link.adapt()
    d.check("named for rows", link.text() == "Link Rows", link.text())
    d.managers.grid.cmd_set_grid_mode(GridMode.AUTO_COLS)
    d.pump(0.3)
    link.adapt()
    d.check("named for columns", link.text() == "Link Columns", link.text())
