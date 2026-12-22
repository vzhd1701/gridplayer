"""A template makes a Fixed Grid with a big cell, the first video in it.
Make Cell Smaller and Make Cell Bigger change the active video's cell,
the videos after it moving along, and Undo and Redo take each change back
and do it again: the template too, back to the Auto grid there was.
"""

from gridplayer.params.static import GridMode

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
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.3)

    folder = d.media.folder
    d.open(
        folder / "a.mp4",
        folder / "b.mp4",
        folder / "c.mp4",
        d.media.shapes / "square.mp4",
    )
    d.wait_until(lambda: len(d.cells) == 4, "four cells")
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "all playing")
    first = d.cells[0]
    d.pump(0.5)

    actions = d.managers.actions.by_id
    d.check("no undo yet", not actions["grid.undo"].is_enabled)
    d.check("bigger cells only in Fixed Grid", actions["grid.cell.bigger"].is_skipped)

    d.act(first, "grid.template.1_5")
    d.pump(0.3)
    state = d.managers.grid.grid_state()
    d.check("Fixed Grid", state.mode == GridMode.FIXED, state.mode)
    d.check("the template ticked", actions["grid.template.1_5"].check_if())
    d.check(
        "the first video in the big cell",
        first.geometry().size() == d.cells[1].geometry().size() * 2,
        (first.geometry(), d.cells[1].geometry()),
    )
    d.shot("1_template")

    d.act(first, "grid.cell.smaller")
    d.pump(0.3)
    d.check("smaller", first.geometry().size() == d.cells[1].geometry().size())
    d.check("not the template now", not actions["grid.template.1_5"].check_if())
    d.check("can't go smaller", not actions["grid.cell.smaller"].is_enabled)
    d.shot("2_smaller")

    d.act(first, "grid.cell.bigger")
    d.pump(0.3)
    d.check("bigger again", actions["grid.template.1_5"].check_if())

    d.act(first, "grid.undo")
    d.act(first, "grid.undo")
    d.pump(0.3)
    d.check("undone to the template", actions["grid.template.1_5"].check_if())

    d.act(first, "grid.undo")
    d.pump(0.3)
    state = d.managers.grid.grid_state()
    d.check("undone to Auto", state.mode == GridMode.AUTO_ROWS, state.mode)
    d.check(
        "all the same size again",
        len({c.geometry().size().width() for c in d.cells}) == 1,
        _rects(d),
    )
    d.check("nothing more to undo", not actions["grid.undo"].is_enabled)

    d.act(first, "grid.redo")
    d.pump(0.3)
    d.check("redone", actions["grid.template.1_5"].check_if(), _rects(d))
    d.shot("3_redone")

    d.check(
        "the videos all still there, playing",
        len(d.cells) == 4 and all(c.is_playable for c in d.cells),
    )
