"""Single Mode with the strip on: the video shown big, the others small in
a strip on the right, still playing. Strip, in Single Mode, turns it on.
Shown big, by the menu and by a double click on it, one of the strip takes
the big place; Next Video does too. The line between the big video and
the strip is dragged as the grid's are, snapping where the big video just
fits, and Undo takes it back. Leaving Single Mode puts the grid back.
"""

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtWidgets import QApplication

from gridplayer.params.static import StripMode
from tests.real_app.support.cells import open_videos
from tests.real_app.support.grid import grid_point, line_word
from tests.real_app.support.mouse import mouse

# a window twice as wide as tall: the 16:9 videos' strip, at a quarter of
# the height a video, is 100 * 16 / 9 = 178 wide, and the big one just
# fits at 400 * 16 / 9 = 711
WIDTH, HEIGHT = 800, 400
STRIP_LINE = WIDTH - 178
MAIN_FITS = 711


def _big(d):
    return d.managers.single_mode.single_mode_video()


def _boxes(d):
    return [
        (
            c.geometry().x(),
            c.geometry().y(),
            c.geometry().width(),
            c.geometry().height(),
        )
        for c in d.cells
    ]


def _on_grid(d, x, y=HEIGHT // 2) -> QPoint:
    return grid_point(d, x, y)


def scenario(d):
    open_videos(d, *d.media.clips, size=(WIDTH, HEIGHT))
    d.wait_until(lambda: not any(c.video_params.is_paused for c in d.cells), "playing")
    in_grid = _boxes(d)

    d.act(d.cells[0], "single_mode.toggle")
    d.check_soon("single mode", lambda: d.managers.single_mode.is_on)

    d.act(d.cells[0], "single_mode.strip.swap")
    d.check_soon("strip on", lambda: d.ask("single_mode.is_strip", StripMode.SWAP))
    d.check_soon("all in sight", lambda: all(c.isVisible() for c in d.cells))
    d.check_soon(
        "the first big",
        lambda: _boxes(d)[0] == (0, 0, STRIP_LINE, HEIGHT),
        lambda: _boxes(d),
    )
    d.check_soon(
        "the others in the strip, a quarter of the height each",
        lambda: [(b[0], b[3]) for b in _boxes(d)[1:]] == [(STRIP_LINE, 100)] * 2,
        lambda: _boxes(d),
    )
    d.check_soon(
        "the strip keeps playing",
        lambda: not any(c.video_params.is_paused for c in d.cells),
    )
    d.shot("1_strip")

    # shown big from its menu, Show Big there alone
    d.make_active(d.cells[0])
    d.check(
        "the big one's menu: Leave Single Mode, no Show Big",
        not d.managers.actions.by_id["single_mode.toggle"].is_skipped
        and d.managers.actions.by_id["single_mode.show_big"].is_skipped,
    )
    d.make_active(d.cells[2])
    d.check(
        "the strip's one's menu: Show Big and Leave Single Mode",
        d.ask("single_mode.active_is_in_strip")
        and not d.managers.actions.by_id["single_mode.show_big"].is_skipped
        and not d.managers.actions.by_id["single_mode.toggle"].is_skipped,
    )
    d.act(d.cells[2], "single_mode.show_big")
    d.check_soon("the third big", lambda: _big(d) is d.cells[2], lambda: _boxes(d))
    d.stays("still single mode", lambda: d.managers.single_mode.is_on, 0.3)
    d.check_soon(
        "the third on the left",
        lambda: d.cells[2].geometry().x() == 0,
        lambda: _boxes(d),
    )

    # Next Video: the one after it, round to the first
    d.act(d.cells[2], "single_mode.next_video")
    d.check_soon("next is the first", lambda: _big(d) is d.cells[0], lambda: _boxes(d))

    # a double click on one in the strip
    second = d.cells[1].geometry()
    mouse(d, "move", d.cells[1].mapToGlobal(second.center() - second.topLeft()))
    mouse(d, "double", d.cells[1].mapToGlobal(second.center() - second.topLeft()))
    d.check_soon(
        "a double click shows it big", lambda: _big(d) is d.cells[1], lambda: _boxes(d)
    )
    d.stays("still single mode after it", lambda: d.managers.single_mode.is_on, 0.3)
    d.shot("2_swapped")

    # the strip's line dragged, snapping where the big one fits
    mouse(d, "move", _on_grid(d, STRIP_LINE - 1))
    d.check(
        "resize pointer on the strip's line",
        QApplication.overrideCursor() is not None
        and QApplication.overrideCursor().shape() == Qt.CursorShape.SplitHCursor,
    )
    mouse(d, "press", _on_grid(d, STRIP_LINE - 1))
    mouse(d, "move", _on_grid(d, 680))
    mouse(d, "move", _on_grid(d, MAIN_FITS - 5))
    d.check(
        "snapped where the big one fits",
        d.cells[1].geometry().width() == MAIN_FITS,
        _boxes(d),
    )
    d.check("says so", line_word(d) == "Left fits", line_word(d))
    mouse(d, "release", _on_grid(d, MAIN_FITS - 5))
    d.check(
        "kept in the grid state",
        d.managers.grid.grid_state().strip_share is not None,
        d.managers.grid.grid_state().strip_share,
    )
    d.check("still single mode after the drag", d.managers.single_mode.is_on)
    d.shot("3_moved")

    d.act(d.cells[1], "grid.undo")
    d.check_soon(
        "undone",
        lambda: (
            d.cells[1].geometry().width() == STRIP_LINE
            and d.managers.grid.grid_state().strip_share is None
        ),
        lambda: _boxes(d),
    )

    d.act(d.cells[1], "single_mode.toggle")
    d.check_soon("single mode left", lambda: not d.managers.single_mode.is_on)
    d.check_soon("the grid as it was", lambda: _boxes(d) == in_grid, lambda: _boxes(d))
