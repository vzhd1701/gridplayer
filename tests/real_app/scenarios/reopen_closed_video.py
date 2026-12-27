"""Reopen Closed Video: the video closed last opened again where it was, as
it was. In an Auto grid, the middle one comes back in the middle, paused
where it was. Closed at its end, one comes back from its start. In Edit
Grid, a big cell closed with the button in its name comes back from the
bar's button, of its size, in its place. The Recently Closed menu lists the
closes, the last first, and reopens any of them. One closed for a template with
too few cells can be reopened too. Closing the playlist forgets them all.
"""

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QCursor, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QPushButton

from gridplayer.params.static import VideoEndAction

RECENTLY_CLOSED = "closed_videos.menu"


def _names(d):
    return [
        b.video_params.uri.name
        for b in d.ctx.video_blocks.blocks_for_ids(d.managers.grid.layout_order())
    ]


def _by_name(d, name):
    return next(b for b in d.cells if b.video_params.uri.name == name)


def _can_reopen(d):
    return d.managers.actions.by_id["video.reopen_closed"].is_enabled


def _editor(d):
    return d.player._managers_inst["grid_edit"]._editor


def _click_in_editor(d, point: QPoint):
    """Pointed at, as the system would have it, then clicked."""

    editor = _editor(d)
    window = editor.windowHandle()
    QCursor.setPos(editor.mapToGlobal(point))
    d.pump(0.05)
    # a move with no button held, which QTest's never comes as
    QApplication.sendEvent(
        editor,
        QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(point),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        ),
    )
    QTest.mousePress(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
    )
    d.pump(0.05)
    QTest.mouseRelease(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, point
    )
    d.pump(0.05)


def _button(box, text):
    return next(b for b in box.findChildren(QPushButton) if b.text() == text)


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(lambda: len(d.cells) == 3, "three cells")
    d.wait_until(lambda: all(c.is_video_initialized for c in d.cells), "loaded")
    d.check("nothing to reopen at first", not _can_reopen(d))

    # the middle one, paused halfway, closed and opened again
    middle = _by_name(d, "b.mp4")
    d.act(middle, "seek.to_percent.50")
    d.run(middle, "active_block.do", "set_pause", True)
    d.wait_until(lambda: middle.video_params.is_paused, "paused")
    d.pump(0.5)
    position = middle.time
    d.act(middle, "video.close")
    d.wait_until(lambda: len(d.cells) == 2, "closed")
    d.check("it can be reopened", _can_reopen(d))

    d.act(d.cells[0], "video.reopen_closed")
    d.wait_until(lambda: len(d.cells) == 3, "reopened")
    back = _by_name(d, "b.mp4")
    d.check("back in the middle", _names(d) == ["a.mp4", "b.mp4", "c.mp4"], _names(d))
    d.wait_until(lambda: back.is_video_initialized, "loaded again")
    # as the player has it, once it has had time to say
    d.pump(1.0)
    d.check("still paused", back.video_params.is_paused)
    d.check(
        "where it was",
        abs(back.time - position) < 500,
        (back.time, position),
    )
    d.check("nothing more to reopen", not _can_reopen(d))

    # two closed: the menu lists them, the last first, either reopened
    d.act(_by_name(d, "c.mp4"), "video.close")
    d.wait_until(lambda: len(d.cells) == 2, "c closed")
    d.act(_by_name(d, "a.mp4"), "video.close")
    d.wait_until(lambda: len(d.cells) == 1, "a closed")
    listed = d.menu(d.cells[0], RECENTLY_CLOSED)
    d.check(
        "listed, the last first",
        [title.split("	")[0] for title in listed] == ["a.mp4", "c.mp4"],
        listed,
    )
    d.choose(d.cells[0], RECENTLY_CLOSED, "c.mp4")
    d.wait_until(lambda: len(d.cells) == 2, "c reopened from the menu")
    d.check(
        "the other still listed",
        [title.split("	")[0] for title in d.menu(d.cells[0], RECENTLY_CLOSED)]
        == ["a.mp4"],
    )
    d.act(d.cells[0], "video.reopen_closed")
    d.wait_until(lambda: len(d.cells) == 3, "a reopened")
    d.check("all back in order", _names(d) == ["a.mp4", "b.mp4", "c.mp4"], _names(d))

    # closed at its end: back from its start. Reopened a moment ago, it's to have
    # loaded first: a loading video's commands are dropped
    last = _by_name(d, "c.mp4")
    d.wait_until(lambda: last.is_video_initialized, "c loaded again")
    d.run(last, "active_block.do", "ending.set_action", VideoEndAction.CLOSE)
    d.run(last, "active_block.do", "set_pause", False)
    d.act(last, "seek.to_percent.90")
    d.wait_until(lambda: len(d.cells) == 2, "closed at its end", timeout=20)
    d.act(d.cells[0], "video.reopen_closed")
    d.wait_until(lambda: len(d.cells) == 3, "reopened")
    again = _by_name(d, "c.mp4")
    d.run(again, "active_block.do", "ending.set_action", VideoEndAction.LOOP_FILE)
    d.wait_until(lambda: again.is_video_initialized, "loaded again")
    d.pump(1.0)
    d.check("from its start", 0 < again.time < 3000, again.time)

    # in Edit Grid: a big cell closed by its button, reopened by the bar's
    d.act(d.cells[0], "grid.edit")
    d.pump(0.5)
    first = _by_name(d, "a.mp4")
    d.managers.grid.fixed.set_span(first.video_id, 1, 2)
    d.pump(0.3)
    cells = {c.video_id: c for c in d.managers.grid.grid_state().cells}
    big = cells[first.video_id]
    d.check("a big cell", (big.rowspan, big.colspan) == (1, 2), big)

    editor = _editor(d)
    cell = next(c for c in editor._cells if c.video_id == first.video_id)
    _click_in_editor(d, editor.close_rect_of(cell).center().toPoint())
    d.wait_until(lambda: len(d.cells) == 2, "closed from the editor")
    d.check("the bar's button on", editor._action_buttons["reopen"].isEnabled())

    editor._action_buttons["reopen"].click()
    d.wait_until(lambda: len(d.cells) == 3, "reopened from the bar")
    cells = {c.video_id: c for c in d.managers.grid.grid_state().cells}
    back = cells.get(first.video_id)
    d.check(
        "of its size, in its place",
        back is not None
        and (back.row, back.col, back.rowspan, back.colspan)
        == (big.row, big.col, big.rowspan, big.colspan),
        (back, big),
    )
    d.check("the bar's button off", not editor._action_buttons["reopen"].isEnabled())
    d.shot("1_editor", widget=editor)
    editor.done.emit()
    d.pump(0.3)

    # those a template has no room for
    d.act(d.cells[0], "grid.mode.rows_first")
    d.open(d.media.shapes / "square.mp4")
    d.wait_until(lambda: len(d.cells) == 4, "a fourth cell")
    d.through_modal(
        lambda: d.act(d.cells[0], "grid.template.1_2"),
        "2_template",
        lambda box: _button(box, "Close Videos").click(),
    )
    d.wait_until(lambda: len(d.cells) == 3, "one closed for the template")
    listed = d.menu(d.cells[0], RECENTLY_CLOSED)
    d.check("it can be reopened", _can_reopen(d) and len(listed) == 1, listed)

    # closing the playlist forgets them
    d.act(d.cells[0], "video.close")
    d.wait_until(lambda: len(d.cells) == 2, "one more closed")
    d.check("it can be reopened", _can_reopen(d))
    d.act(d.cells[0], "playlist.close")
    d.wait_until(lambda: not d.cells, "the playlist closed")
    d.check("nothing to reopen after", not _can_reopen(d))
