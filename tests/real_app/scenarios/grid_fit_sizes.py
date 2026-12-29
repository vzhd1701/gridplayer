"""Fit Shapes with videos made bigger and the videos reordered to fit. A
video made bigger from its own button gets a bigger tile, in its place;
one undo puts it back, and so does Reset Sizes. Reorder to Fit lays
videos of like shapes together, showing them no smaller, and keeps the
order the videos are in.
"""

import math

from gridplayer.params.static import GridMode
from tests.real_app.support.cells import click_overlay, open_videos

# big enough for a's overlay's full layout, with its size buttons
WIDTH, HEIGHT = 1800, 1000


def _boxes(d):
    """Each video's cell, on the screen, by its id."""

    return {cell.video_id: cell.geometry() for cell in d.cells if cell.isVisible()}


def _area(rect):
    return rect.width() * rect.height()


def _log_areas(d):
    return sum(math.log(_area(rect)) for rect in _boxes(d).values())


def scenario(d):
    folder, shapes = d.media.folder, d.media.shapes
    open_videos(
        d,
        folder / "a.mp4",
        shapes / "phone.mp4",
        folder / "b.mp4",
        shapes / "square.mp4",
        folder / "c.mp4",
        size=(WIDTH, HEIGHT),
    )
    ids = [cell.video_id for cell in d.cells]

    d.managers.grid.cmd_set_grid_mode(GridMode.AUTO_SHAPES)
    d.pump(0.8)
    d.shot("1_fit_shapes")

    # a made bigger, from its own button: no picker, in Fit Shapes
    a = d.cells[0]
    overlay = a.overlay
    d.check(
        "bigger and smaller, no picker",
        overlay.cell_bigger_button.isVisibleTo(overlay)
        and not overlay.cell_size_button.isVisibleTo(overlay),
    )
    before = _area(_boxes(d)[a.video_id])
    click_overlay(d, a, "cell_bigger_button")
    d.check_soon(
        "a bigger",
        lambda: _area(_boxes(d)[a.video_id]) > before,
        lambda: (before, _area(_boxes(d)[a.video_id])),
    )
    d.stays("in its place", lambda: d.managers.grid.layout_order() == ids, 0.8)
    d.shot("2b_bigger")
    d.act(a, "grid.undo")
    d.check_soon("a back", lambda: _area(_boxes(d)[a.video_id]) == before)

    # bigger again, from its menu, then all reset
    d.act(a, "grid.cell.bigger")
    d.check_soon("a bigger again", lambda: _area(_boxes(d)[a.video_id]) > before)
    d.act(a, "grid.reset_sizes")
    d.check_soon("reset", lambda: _area(_boxes(d)[a.video_id]) == before)
    d.check_soon("nothing to reset", lambda: not d.ask("grid.is_any_cell_sized"))
    b = d.cells[2]

    # the videos reordered to fit
    before = _log_areas(d)
    d.act(b, "grid.reorder_to_fit")
    d.stays(
        "no smaller",
        lambda: _log_areas(d) >= before - 0.01,
        0.8,
        lambda: (before, _log_areas(d)),
    )
    d.check("their order kept", d.managers.grid.layout_order() == ids)
    d.shot("3_reordered")

    d.check(
        "still playing, all of them",
        len(d.cells) == 5 and all(cell.is_playable for cell in d.cells),
    )
