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
from PyQt6.QtTest import QTest

from gridplayer.params.static import GridMode
from tests.real_app.support.cells import open_videos
from tests.real_app.support.mouse import drag_on, mouse_on

WIDTH, HEIGHT = 640, 400


def _editor(d):
    return d.player._managers_inst["grid_edit"]._editor


def _spans(d):
    return {
        cell.video_id: (cell.row, cell.col, cell.rowspan, cell.colspan)
        for cell in d.managers.grid.grid_state().cells
    }


def _mouse(d, kind, point: QPoint):
    mouse_on(d, _editor(d), kind, point)


def _drag(d, start: QPoint, end: QPoint, release=True):
    drag_on(d, _editor(d), start, end, steps=4, release=release)


def _inside(rect, x_share, y_share) -> QPoint:
    return QPoint(
        round(rect.left() + rect.width() * x_share),
        round(rect.top() + rect.height() * y_share),
    )


def scenario(d):
    videos = (*d.media.clips, d.media.shapes / "square.mp4")
    open_videos(d, *videos, size=(WIDTH, HEIGHT))
    a, b, c, sq = (cell.video_id for cell in d.cells)
    d.pump(0.5)

    d.act(d.cells[0], "grid.edit")
    d.check_soon(
        "the editor shown", lambda: _editor(d) is not None and _editor(d).isVisible()
    )
    editor = _editor(d)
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

    # a column more, from the bar
    editor._more_cols.click()
    d.check_soon(
        "three columns",
        lambda: d.managers.grid.grid_state().cols == 3,
        lambda: d.managers.grid.grid_state(),
    )
    d.check_soon(
        "the new ones empty, shown", lambda: len(d.managers.grid.fixed.empty_cells) == 2
    )

    # A's right edge to the next line: B goes to the free cell beside it
    editor = _editor(d)
    rect = editor.rect_of(0, 0, 1, 1)
    _drag(
        d,
        QPoint(rect.right() - 4, rect.center().y()),
        QPoint(editor.rect_of(0, 1, 1, 1).right(), rect.center().y()),
    )
    spans = _spans(d)
    d.check("A two cells wide", spans[a] == (0, 0, 1, 2), spans)
    d.check("B moved to the free cell", spans[b] == (0, 2, 1, 1), spans)

    # A's corner down a row: C and D in the way, one free cell
    rect = editor.rect_of(0, 0, 1, 2)
    end = _inside(editor.rect_of(1, 1, 1, 1), 0.9, 0.9)
    _drag(d, QPoint(rect.right() - 4, rect.bottom() - 4), end, release=False)
    d.check("no room shown", not editor._is_target_ok, editor._target)
    d.shot("2_no_room", widget=editor)
    _mouse(d, "release", end)
    d.stays("A as it was", lambda: _spans(d)[a] == (0, 0, 1, 2), 0.3, lambda: _spans(d))

    # a row more, and then there is
    editor._more_rows.click()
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

    # the bar dragged up out of the way, and kept there
    bar = editor._bar
    grab = bar.geometry().topLeft() + QPoint(4, bar.height() // 2)
    _drag(d, grab, grab - QPoint(0, 150))
    moved = bar.geometry()
    d.check("bar moved up", moved.top() < HEIGHT - 150, moved)
    editor._more_cols.click()
    editor._fewer_cols.click()
    d.stays(
        "bar kept there",
        lambda: _editor(d)._bar.geometry() == moved,
        0.3,
        lambda: bar.geometry(),
    )

    # dragged by a button that is off, as well
    redo = editor._action_buttons["redo"]
    d.check("redo off", not redo.isEnabled())
    grab = bar.mapTo(editor, redo.geometry().center())
    _drag(d, grab, grab + QPoint(0, 60))
    d.check("bar moved by it", bar.geometry().top() == moved.top() + 60, bar.geometry())

    # B dragged by its middle onto C: C lit, a word saying so; let go,
    # they swap
    b_at, c_at = spans[b], spans[c]
    _drag(
        d,
        editor.rect_of(*b_at).center(),
        editor.rect_of(*c_at).center(),
        release=False,
    )
    swapping = editor._swap_with
    d.check("C lit", swapping is not None and swapping.video_id == c, swapping)
    d.check(
        "the swap said",
        editor._tag is not None
        and editor._tag.isVisible()
        and editor._tag._text == "Swap",
    )
    d.shot("3_swap", widget=editor)
    _mouse(d, "release", editor.rect_of(*c_at).center())
    d.check_soon("the word gone", lambda: not editor._tag.isVisible())
    d.check_soon(
        "swapped",
        lambda: (_spans(d)[b], _spans(d)[c]) == (c_at, b_at),
        lambda: _spans(d),
    )

    # undone with its key, in the editor
    QTest.keyClick(editor, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("swap undone", lambda: _spans(d)[b] == b_at, lambda: _spans(d))

    d.stays(
        "no click: still playing",
        lambda: not any(cell.video_params.is_paused for cell in d.cells),
        0.3,
    )

    # the gap between A and the column beside it is a line, moved left
    editor = _editor(d)
    line_x = editor.rect_of(0, 2, 1, 1).left()
    at = QPoint(line_x, editor.rect_of(0, 2, 1, 1).center().y())
    _mouse(d, "hover", at)
    d.check("a line under the pointer", editor._hover_line is not None)
    d.check("Reset Lines off, the lines even", not editor._reset_lines.isEnabled())
    _drag(d, at, at - QPoint(80, 0))
    weights = d.managers.grid.grid_state().col_weights
    d.check("the columns no longer even", len(set(weights)) > 1, weights)
    d.check("A as big as it was", _spans(d)[a] == (0, 0, 2, 2), _spans(d))
    d.shot("4_line", widget=editor)

    QTest.keyClick(_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon(
        "one undo puts it back", lambda: not d.managers.grid.grid_state().col_weights
    )

    # the bar's Reset Lines, then Fit Lines to Videos, each one undo
    _drag(d, at, at - QPoint(80, 0))
    editor = _editor(d)
    d.check("Reset Lines on", editor._reset_lines.isEnabled())
    editor._reset_lines.click()
    d.check_soon(
        "reset: even",
        lambda: len(set(d.managers.grid.grid_state().col_weights)) <= 1,
        lambda: d.managers.grid.grid_state().col_weights,
    )
    d.check_soon(
        "the editor drawing them even",
        lambda: len(set(_editor(d)._col_weights)) <= 1,
        lambda: _editor(d)._col_weights,
    )
    d.check_soon(
        "Reset Lines off again", lambda: not _editor(d)._reset_lines.isEnabled()
    )
    QTest.keyClick(_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.pump(0.3)
    QTest.keyClick(_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("both undone", lambda: not d.managers.grid.grid_state().col_weights)
    d.stays(
        "Fit Lines as the menu has it",
        lambda: (
            _editor(d)._fit_lines.isEnabled()
            == d.managers.grid.is_grid_lines_fittable()
        ),
        0.3,
    )
    fit = _editor(d)._fit_lines
    d.check("Fit Lines on", fit.isEnabled())
    fit.click()
    d.check_soon(
        "fitted: the lines moved",
        lambda: bool(d.managers.grid.grid_state().col_weights),
    )
    d.stays(
        "the editor drawing them there",
        lambda: (
            _editor(d)._col_weights == tuple(d.managers.grid.grid_state().col_weights)
        ),
        0.3,
        lambda: _editor(d)._col_weights,
    )
    weights = d.managers.grid.grid_state().col_weights
    QTest.keyClick(_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.check_soon("fit undone", lambda: not d.managers.grid.grid_state().col_weights)

    # moved a little, it snaps back to even, and says so
    editor = _editor(d)
    _drag(d, at, at + QPoint(3, 0), release=False)
    tag = editor._tag
    d.check(
        "the snap said",
        tag is not None and tag.isVisible() and tag._text == "Even",
        tag and tag._text,
    )
    d.shot("4_snapped", widget=editor)
    _mouse(d, "release", at + QPoint(3, 0))
    d.check_soon("and no longer, let go", lambda: not editor._tag.isVisible())

    # Snap Lines off from the bar's magnet, on again by its menu item
    d.stays("the magnet pressed in", lambda: editor._snap.isChecked(), 0.2)
    editor._snap.click()
    d.check_soon("snapping off", lambda: not d.managers.grid_lines.is_snapping())
    d.check_soon("the magnet let out", lambda: not editor._snap.isChecked())
    _drag(d, at, at + QPoint(3, 0), release=False)
    d.check("no snap said", not editor._tag.isVisible())
    _mouse(d, "release", at + QPoint(3, 0))
    d.pump(0.2)
    QTest.keyClick(_editor(d), Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    d.pump(0.3)
    d.managers.actions.by_id["grid.lines.snap"].trigger()
    d.check_soon("snapping on", lambda: d.managers.grid_lines.is_snapping())
    d.check_soon("the magnet pressed in again", lambda: _editor(d)._snap.isChecked())

    # the square closed with the button in its name
    editor = _editor(d)
    square = next(cell for cell in editor.cells() if cell.video_id == sq)
    close = editor.close_rect_of(square).center().toPoint()
    _mouse(d, "hover", close)
    d.check("the close button under the pointer", editor._close_at(close) == square)
    d.shot("5_close", widget=editor)
    _mouse(d, "press", close)
    _mouse(d, "release", close)
    d.wait_until(lambda: len(d.cells) == 3, "the square closed")
    d.check("the others where they were", _spans(d)[a] == (0, 0, 2, 2), _spans(d))

    # closing it left nothing to undo: the next change can be, at once
    editor = _editor(d)
    d.check("nothing to undo", not editor._action_buttons["undo"].isEnabled())
    editor._more_rows.click()
    d.check_soon("then undo lit", lambda: editor._action_buttons["undo"].isEnabled())
    editor._action_buttons["undo"].click()
    d.pump(0.2)

    # done
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    d.check_soon("editor gone", lambda: _editor(d) is None)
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

    # Done with a line still held: let go of where it is, one change to undo
    d.act(d.cells[0], "grid.edit")
    d.wait_until(lambda: _editor(d) is not None, "the editor again")
    d.pump(0.3)
    editor = _editor(d)
    at = QPoint(
        editor.rect_of(0, 2, 1, 1).left(), editor.rect_of(0, 2, 1, 1).center().y()
    )
    _drag(d, at, at - QPoint(80, 0), release=False)
    QTest.keyClick(editor, Qt.Key.Key_Return)
    d.check_soon("editor gone", lambda: _editor(d) is None)
    d.stays(
        "the line where it was let go",
        lambda: len(set(d.managers.grid.grid_state().col_weights)) > 1,
        0.3,
        lambda: d.managers.grid.grid_state().col_weights,
    )
    weights = d.managers.grid.grid_state().col_weights
    d.managers.actions.by_id["grid.undo"].trigger()
    d.check_soon(
        "undone: even again",
        lambda: (
            len({round(w, 6) for w in d.managers.grid.grid_state().col_weights}) <= 1
        ),
        lambda: d.managers.grid.grid_state().col_weights,
    )
