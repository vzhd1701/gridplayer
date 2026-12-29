"""Edit Grid: an Auto grid made a Fixed Grid of its size, every cell of
it outlined in a window over the grid. A video's cell dragged by its edge
takes the next column, the video there going to a free cell; dragged by a
corner where the videos in its way have nowhere to go, it shows "No room"
and stays. The bar adds a row, and then it can. Dragged by the middle onto
another video, the other lit and "Swap" by the pointer, the two swap.
Ctrl+Z in it undoes. The gap beside a cell
is the line there, dragged to move it, one undo putting it back; where
it snaps, a word by it says to what. The bar's Reset Lines evens them,
Fit Lines to Videos fits them, each one undo; its magnet turns snapping off,
and follows Snap Lines turned on from the menu. The button in a video's
name closes
it. Esc is done: the videos' overlays
back, and only the cells with videos shown.
"""

from PyQt6.QtCore import QPoint, Qt

from gridplayer.params.static import GridMode
from gridplayer.utils.there import there
from tests.real_app.support.cells import open_videos
from tests.real_app.support.editor import (
    bar,
    bar_button,
    cell_editor,
    click_bar,
    close_button_at,
    column_widths,
    drag_target,
    line_pointed_at,
    swapped_with,
    word_by_pointer,
)
from tests.real_app.support.mouse import drag_on, mouse_on, press_key

WIDTH, HEIGHT = 640, 400


def _spans(d):
    return {
        cell.video_id: (cell.row, cell.col, cell.rowspan, cell.colspan)
        for cell in d.managers.grid.grid_state().cells
    }


def _mouse(d, kind, point: QPoint):
    mouse_on(d, cell_editor(d), kind, point)


def _drag(d, start: QPoint, end: QPoint, release=True):
    drag_on(d, cell_editor(d), start, end, steps=4, release=release)


def _inside(rect, x_share, y_share) -> QPoint:
    return QPoint(
        round(rect.left() + rect.width() * x_share),
        round(rect.top() + rect.height() * y_share),
    )


def _line_beside_a(d) -> QPoint:
    """On the line between A, two cells wide, and the column beside it."""

    beside = cell_editor(d).rect_of(0, 2, 1, 1)
    return QPoint(beside.left(), beside.center().y())


def scenario(d):
    videos = (*d.media.clips, d.media.shapes / "square.mp4")
    open_videos(d, *videos, size=(WIDTH, HEIGHT))
    a, b, c, sq = (cell.video_id for cell in d.cells)
    d.pump(0.5)

    d.part(_made_a_fixed_grid)
    d.part(_a_column_more, needs=_made_a_fixed_grid)
    d.part(_sized_over_the_next_video, a, b, needs=_a_column_more)
    d.part(_no_room, a, needs=_sized_over_the_next_video)
    d.part(_a_row_more_makes_room, a, c, sq, needs=_sized_over_the_next_video)
    d.part(_the_bar_dragged, needs=_made_a_fixed_grid)
    d.part(_two_swapped, b, c, needs=_made_a_fixed_grid)
    d.part(_a_line_moved, a, needs=_a_row_more_makes_room)
    d.part(_reset_lines, needs=_a_row_more_makes_room)
    d.part(_fit_lines_to_videos, needs=_made_a_fixed_grid)
    d.part(_a_line_snaps_and_says_so, needs=_a_row_more_makes_room)
    d.part(_snapping_off_and_on, needs=_a_row_more_makes_room)
    d.part(_closed_by_the_button_in_its_name, a, sq, needs=_made_a_fixed_grid)
    d.part(_nothing_to_undo_after_closing, needs=_made_a_fixed_grid)
    d.part(_done, a, needs=_made_a_fixed_grid)
    d.part(_done_with_a_line_held, needs=_a_row_more_makes_room)


def _made_a_fixed_grid(d):
    """Edit Grid on an Auto grid: a Fixed Grid of its size, its cells edited."""

    d.act(d.cells[0], "grid.edit")
    d.check_soon(
        "the editor shown",
        lambda: cell_editor(d) is not None and cell_editor(d).isVisible(),
    )
    editor = there(cell_editor(d), "No editor is open")
    state = d.managers.grid.grid_state()
    d.check("made a Fixed Grid", state.mode == GridMode.FIXED, state.mode)
    d.check("of its size", (state.rows, state.cols) == (2, 2), state)
    d.check(
        "over the grid",
        editor.geometry() == d.managers.grid.grid_area(),
        (editor.geometry(), d.managers.grid.grid_area()),
    )
    d.check("overlays hidden", d.ctx.is_overlay_suppressed)
    d.check("ticked in the menu", d.managers.actions.by_id["grid.edit"].check_if())
    d.shot("1_editor", widget=editor)


def _a_column_more(d):
    """A column more, from the bar."""

    editor = cell_editor(d)
    click_bar(d, editor, "more_cols")
    d.check_soon(
        "three columns",
        lambda: d.managers.grid.grid_state().cols == 3,
        lambda: d.managers.grid.grid_state(),
    )
    d.check_soon(
        "the new ones empty, shown", lambda: len(d.managers.grid.fixed.empty_cells) == 2
    )


def _sized_over_the_next_video(d, a, b):
    """A's right edge to the next line: B goes to the free cell beside it. Needs a
    free cell beside B."""

    editor = cell_editor(d)
    rect = editor.rect_of(0, 0, 1, 1)
    _drag(
        d,
        QPoint(rect.right() - 4, rect.center().y()),
        QPoint(editor.rect_of(0, 1, 1, 1).right(), rect.center().y()),
    )
    spans = _spans(d)
    d.check("A two cells wide", spans[a] == (0, 0, 1, 2), spans)
    d.check("B moved to the free cell", spans[b] == (0, 2, 1, 1), spans)


def _no_room(d, a):
    """A's corner down a row: C and D in the way, one free cell. Needs A two cells
    wide, and one free cell."""

    editor = cell_editor(d)
    rect = editor.rect_of(0, 0, 1, 2)
    end = _inside(editor.rect_of(1, 1, 1, 1), 0.9, 0.9)
    _drag(d, QPoint(rect.right() - 4, rect.bottom() - 4), end, release=False)
    target, is_room = drag_target(editor)
    d.check("no room shown", not is_room, target)
    d.shot("2_no_room", widget=editor)
    _mouse(d, "release", end)
    d.stays("A as it was", lambda: _spans(d)[a] == (0, 0, 1, 2), 0.3, lambda: _spans(d))


def _a_row_more_makes_room(d, a, c, sq):
    """A row more, and A's corner goes down. Needs A two cells wide."""

    editor = cell_editor(d)
    click_bar(d, editor, "more_rows")
    d.pump(0.3)
    rect = editor.rect_of(0, 0, 1, 2)
    _drag(
        d,
        QPoint(rect.right() - 4, rect.bottom() - 4),
        QPoint(editor.rect_of(1, 1, 1, 1).right(), editor.rect_of(1, 1, 1, 1).bottom()),
    )
    spans = _spans(d)
    d.check("A two by two", spans[a] == (0, 0, 2, 2), spans)
    d.check(
        "C and the square moved, nearest",
        {spans[c][:2], spans[sq][:2]} == {(1, 2), (2, 0)},
        spans,
    )
    d.shot("3_big", widget=editor)


def _the_bar_dragged(d):
    """The bar dragged up out of the way, and kept there."""

    editor = cell_editor(d)
    its_bar = bar(editor)
    grab = its_bar.geometry().topLeft() + QPoint(4, its_bar.height() // 2)
    _drag(d, grab, grab - QPoint(0, 150))
    moved = its_bar.geometry()
    d.check("bar moved up", moved.top() < HEIGHT - 150, moved)
    click_bar(d, editor, "more_cols")
    click_bar(d, editor, "fewer_cols")
    d.stays(
        "bar kept there",
        lambda: bar(cell_editor(d)).geometry() == moved,
        0.3,
        lambda: its_bar.geometry(),
    )

    # dragged by a button that is off, as well
    redo = bar_button(editor, "redo")
    d.check("redo off", not redo.isEnabled())
    grab = its_bar.mapTo(editor, redo.geometry().center())
    _drag(d, grab, grab + QPoint(0, 60))
    d.check(
        "bar moved by it",
        its_bar.geometry().top() == moved.top() + 60,
        its_bar.geometry(),
    )


def _two_swapped(d, b, c):
    """B dragged by its middle onto C: C lit, a word saying so; let go, they swap."""

    editor = cell_editor(d)
    spans = _spans(d)
    b_at, c_at = spans[b], spans[c]
    _drag(
        d,
        editor.rect_of(*b_at).center(),
        editor.rect_of(*c_at).center(),
        release=False,
    )
    swapping = swapped_with(editor)
    d.check("C lit", swapping is not None and swapping.video_id == c, swapping)
    d.check("the swap said", word_by_pointer(editor) == "Swap")
    d.shot("3_swap", widget=editor)
    _mouse(d, "release", editor.rect_of(*c_at).center())
    d.check_soon("the word gone", lambda: word_by_pointer(editor) is None)
    d.check_soon(
        "swapped",
        lambda: (_spans(d)[b], _spans(d)[c]) == (c_at, b_at),
        lambda: _spans(d),
    )

    # undone with its key, in the editor
    press_key(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("swap undone", lambda: _spans(d)[b] == b_at, lambda: _spans(d))

    d.stays(
        "no click: still playing",
        lambda: not any(cell.video_params.is_paused for cell in d.cells),
        0.3,
    )


def _a_line_moved(d, a):
    """The gap between A and the column beside it is a line, moved left. Needs A two
    by two, a column beside it."""

    editor = cell_editor(d)
    at = _line_beside_a(d)
    _mouse(d, "hover", at)
    d.check("a line under the pointer", line_pointed_at(editor) is not None)
    d.check(
        "Reset Lines off, the lines even",
        not bar_button(editor, "reset_lines").isEnabled(),
    )
    _drag(d, at, at - QPoint(80, 0))
    weights = d.managers.grid.grid_state().col_weights
    d.check("the columns no longer even", len(set(weights)) > 1, weights)
    d.check("A as big as it was", _spans(d)[a] == (0, 0, 2, 2), _spans(d))
    d.shot("4_line", widget=editor)

    press_key(cell_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon(
        "one undo puts it back", lambda: not d.managers.grid.grid_state().col_weights
    )


def _reset_lines(d):
    """The bar's Reset Lines, one undo. Needs A two by two, a column beside it, the
    lines even."""

    at = _line_beside_a(d)
    _drag(d, at, at - QPoint(80, 0))
    editor = cell_editor(d)
    d.check("Reset Lines on", bar_button(editor, "reset_lines").isEnabled())
    click_bar(d, editor, "reset_lines")
    d.check_soon(
        "reset: even",
        lambda: len(set(d.managers.grid.grid_state().col_weights)) <= 1,
        lambda: d.managers.grid.grid_state().col_weights,
    )
    d.check_soon(
        "the editor drawing them even",
        lambda: len(set(column_widths(cell_editor(d)))) <= 1,
        lambda: column_widths(cell_editor(d)),
    )
    d.check_soon(
        "Reset Lines off again",
        lambda: not bar_button(cell_editor(d), "reset_lines").isEnabled(),
    )
    press_key(cell_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.pump(0.3)
    press_key(cell_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("both undone", lambda: not d.managers.grid.grid_state().col_weights)


def _fit_lines_to_videos(d):
    """The bar's Fit Lines to Videos, one undo. Needs the lines even."""

    d.stays(
        "Fit Lines as the menu has it",
        lambda: (
            bar_button(cell_editor(d), "fit_lines").isEnabled()
            == d.managers.grid.is_grid_lines_fittable()
        ),
        0.3,
    )
    editor = cell_editor(d)
    d.check("Fit Lines on", bar_button(editor, "fit_lines").isEnabled())
    click_bar(d, editor, "fit_lines")
    d.check_soon(
        "fitted: the lines moved",
        lambda: bool(d.managers.grid.grid_state().col_weights),
    )
    d.stays(
        "the editor drawing them there",
        lambda: (
            column_widths(cell_editor(d))
            == tuple(d.managers.grid.grid_state().col_weights)
        ),
        0.3,
        lambda: column_widths(cell_editor(d)),
    )
    press_key(cell_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("fit undone", lambda: not d.managers.grid.grid_state().col_weights)


def _a_line_snaps_and_says_so(d):
    """Moved a little, it snaps back to even, and says so. Needs A two by two, a
    column beside it, the lines even."""

    at = _line_beside_a(d)
    editor = cell_editor(d)
    _drag(d, at, at + QPoint(3, 0), release=False)
    word = word_by_pointer(editor)
    d.check("the snap said", word == "Even", word)
    d.shot("4_snapped", widget=editor)
    _mouse(d, "release", at + QPoint(3, 0))
    d.check_soon("and no longer, let go", lambda: word_by_pointer(editor) is None)


def _snapping_off_and_on(d):
    """Snap Lines off from the bar's magnet, on again by its menu item. Needs A two
    by two, a column beside it, the lines even."""

    editor = cell_editor(d)
    at = _line_beside_a(d)
    d.stays(
        "the magnet pressed in", lambda: bar_button(editor, "snap").isChecked(), 0.2
    )
    click_bar(d, editor, "snap")
    d.check_soon("snapping off", lambda: not d.managers.grid_lines.is_snapping())
    d.check_soon(
        "the magnet let out", lambda: not bar_button(editor, "snap").isChecked()
    )
    _drag(d, at, at + QPoint(3, 0), release=False)
    d.check("no snap said", word_by_pointer(editor) is None)
    _mouse(d, "release", at + QPoint(3, 0))
    d.pump(0.2)
    press_key(cell_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.pump(0.3)
    d.managers.actions.by_id["grid.lines.snap"].trigger()
    d.check_soon("snapping on", lambda: d.managers.grid_lines.is_snapping())
    d.check_soon(
        "the magnet pressed in again",
        lambda: bar_button(cell_editor(d), "snap").isChecked(),
    )


def _closed_by_the_button_in_its_name(d, a, sq):
    """The square closed with the button in its name. Needs A two by two."""

    editor = cell_editor(d)
    square = next(cell for cell in editor.cells() if cell.video_id == sq)
    close = editor.close_rect_of(square).center().toPoint()
    _mouse(d, "hover", close)
    d.check(
        "the close button under the pointer", close_button_at(editor, close) == square
    )
    d.shot("5_close", widget=editor)
    _mouse(d, "press", close)
    _mouse(d, "release", close)
    d.wait_until(lambda: len(d.cells) == 3, "the square closed")
    d.check("the others where they were", _spans(d)[a] == (0, 0, 2, 2), _spans(d))


def _nothing_to_undo_after_closing(d):
    """Closing it left nothing to undo: the next change can be, at once. Needs a
    video just closed."""

    editor = cell_editor(d)
    d.check("nothing to undo", not bar_button(editor, "undo").isEnabled())
    click_bar(d, editor, "more_rows")
    d.check_soon("then undo lit", lambda: bar_button(editor, "undo").isEnabled())
    click_bar(d, editor, "undo")
    d.pump(0.2)


def _done(d, a):
    """Esc: the editor gone, the grid as it was made. Needs A two by two, one of the four videos closed."""

    editor = cell_editor(d)
    press_key(editor, Qt.Key.Key_Escape)
    d.check_soon("editor gone", lambda: cell_editor(d) is None)
    d.check_soon("overlays back", lambda: not d.ctx.is_overlay_suppressed)
    d.check_soon(
        "not ticked", lambda: not d.managers.actions.by_id["grid.edit"].check_if()
    )
    d.stays(
        "still a Fixed Grid",
        lambda: d.managers.grid.grid_state().mode == GridMode.FIXED,
        0.3,
        lambda: d.managers.grid.grid_state(),
    )
    d.check("A still big", _spans(d)[a] == (0, 0, 2, 2), _spans(d))
    d.check(
        "the other videos still there, playing",
        len(d.cells) == 3 and all(cell.is_playable for cell in d.cells),
    )
    d.shot("6_done")


def _done_with_a_line_held(d):
    """Done with a line still held: let go of where it is, one change to undo. Needs
    A two by two, a column beside it, the lines even."""

    d.act(d.cells[0], "grid.edit")
    d.wait_until(lambda: cell_editor(d) is not None, "the editor again")
    d.pump(0.3)
    editor = cell_editor(d)
    at = _line_beside_a(d)
    _drag(d, at, at - QPoint(80, 0), release=False)
    press_key(editor, Qt.Key.Key_Return)
    d.check_soon("editor gone", lambda: cell_editor(d) is None)
    d.stays(
        "the line where it was let go",
        lambda: len(set(d.managers.grid.grid_state().col_weights)) > 1,
        0.3,
        lambda: d.managers.grid.grid_state().col_weights,
    )
    d.managers.actions.by_id["grid.undo"].trigger()
    d.check_soon(
        "undone: even again",
        lambda: (
            len({round(w, 6) for w in d.managers.grid.grid_state().col_weights}) <= 1
        ),
        lambda: d.managers.grid.grid_state().col_weights,
    )
