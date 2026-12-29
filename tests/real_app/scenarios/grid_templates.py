"""A template makes a Fixed Grid with a big cell, the first video in it.
Make Cell Smaller and Make Cell Bigger change the active video's cell,
the videos after it moving along, and Undo and Redo take each change back
and do it again: the template too, back to the Auto grid there was.
"""

from gridplayer.params.static import GridMode
from tests.real_app.support.cells import open_videos

WIDTH, HEIGHT = 600, 450


def _rects(d):
    """Each video's cell, as shares of the grid's area, by its file."""

    area = d.managers.grid.grid_area()
    return {
        cell.video_params.uri.name: (
            round(cell.x() / area.width(), 2),
            round(cell.y() / area.height(), 2),
            round(cell.width() / area.width(), 2),
            round(cell.height() / area.height(), 2),
        )
        for cell in d.cells
    }


def scenario(d):
    videos = (*d.media.clips, d.media.shapes / "square.mp4")
    open_videos(d, *videos, size=(WIDTH, HEIGHT))
    first = d.cells[0]

    actions = d.managers.actions.by_id
    d.stays("no undo yet", lambda: not actions["grid.undo"].is_enabled, 0.5)
    d.check("bigger cells only in Fixed Grid", actions["grid.cell.bigger"].is_skipped)

    d.act(first, "grid.template.1_5")
    d.check_soon(
        "Fixed Grid",
        lambda: d.managers.grid.grid_state().mode == GridMode.FIXED,
        lambda: d.managers.grid.grid_state().mode,
    )
    d.check_soon("the template ticked", lambda: actions["grid.template.1_5"].check_if())
    d.check_soon(
        "the first video in the big cell",
        lambda: first.geometry().size() == d.cells[1].geometry().size() * 2,
        lambda: (first.geometry(), d.cells[1].geometry()),
    )
    d.shot("1_template")

    d.act(first, "grid.cell.smaller")
    d.check_soon(
        "smaller", lambda: first.geometry().size() == d.cells[1].geometry().size()
    )
    d.check_soon(
        "not the template now", lambda: not actions["grid.template.1_5"].check_if()
    )
    d.check_soon(
        "can't go smaller", lambda: not actions["grid.cell.smaller"].is_enabled
    )
    d.shot("2_smaller")

    d.act(first, "grid.cell.bigger")
    d.check_soon("bigger again", lambda: actions["grid.template.1_5"].check_if())

    d.act(first, "grid.undo")
    d.act(first, "grid.undo")
    d.check_soon(
        "undone to the template", lambda: actions["grid.template.1_5"].check_if()
    )

    d.act(first, "grid.undo")
    d.check_soon(
        "undone to Auto",
        lambda: d.managers.grid.grid_state().mode == GridMode.AUTO_ROWS,
        lambda: d.managers.grid.grid_state().mode,
    )
    d.check_soon(
        "all the same size again",
        lambda: len({c.geometry().size().width() for c in d.cells}) == 1,
        lambda: _rects(d),
    )
    d.check_soon("nothing more to undo", lambda: not actions["grid.undo"].is_enabled)

    d.act(first, "grid.redo")
    d.check_soon(
        "redone", lambda: actions["grid.template.1_5"].check_if(), lambda: _rects(d)
    )
    d.shot("3_redone")

    d.check(
        "the videos all still there, playing",
        len(d.cells) == 4 and all(c.is_playable for c in d.cells),
    )
