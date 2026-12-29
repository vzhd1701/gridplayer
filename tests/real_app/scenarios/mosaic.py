"""Mosaic in the real app: chosen, the tiles are arranged. A tile
dragged by the mouse, or sized by its edge, goes where the pointer takes
it, the others making room around where it would land, sliding there; let
go, it lands there, the others as they were shown, and Undo takes it all
back. Let go of near the window's edge, it lands against it, unless Pull
to Edge is off. Sized by its edge, it is locked at that size, and the window
resized, the others are arranged around it, none over another."""

from PyQt6.QtCore import QPoint, Qt

from gridplayer.params.menu import SUBMENUS
from gridplayer.params.static import GridMode, TilePull
from tests.real_app.support.cells import cell_named
from tests.real_app.support.mouse import drag, keep_videos_from_dragging, mouse
from tests.real_app.support.tiles import (
    HEIGHT,
    WIDTH,
    is_near,
    open_as_tiles,
    overlapping,
    tile_point,
    tile_rects,
)


def _area(rect) -> float:
    return rect.width * rect.height


def _in_place(d) -> bool:
    """Whether each video is where its tile is, on the screen: none on its
    way there still, nor about to be arranged around a tile held still."""

    page = d.managers.grid.free_page()
    grid = d.managers.grid
    # held still, the others are arranged in a moment, then slide
    if grid._tiled.arranger._rest_timer.isActive() or grid._grid.is_gliding():
        return False
    for video_id, rect in page.tiles.rects(
        page.rect.width(), page.rect.height()
    ).items():
        block = d.ctx.video_blocks.by_video_id(video_id)
        at = block.mapToGlobal(QPoint(0, 0)) - page.rect.topLeft()
        found = (at.x(), at.y(), at.x() + block.width(), at.y() + block.height())
        if not is_near(found, rect, slack=1.5):
            return False
    return True


def _is_locked(d, name) -> bool:
    return d.managers.tiles.is_locked(cell_named(d, name).video_id)


def _landing(d):
    return d.managers.grid.free_tile_landing()


def _held_and_let_go(d, name, start, end, label):
    """A tile dragged from start to end and held, then let go: held still,
    the others make room around where it would land, and stay so."""

    before = tile_rects(d)
    drag(d, start, end, release=False)
    d.wait_until(lambda: _in_place(d), f"{label}: held, the others in their places")
    shown = tile_rects(d)
    landing = _landing(d)
    d.check(f"{label}: while held, it would land", landing is not None)
    others = {n: r for n, r in shown.items() if n != name}
    d.check(
        f"{label}: while held, the others moved",
        any(not is_near(r, before[n], slack=1) for n, r in others.items()),
        (before, shown),
    )
    d.check(
        f"{label}: while held, none over another, nor where it would land",
        not overlapping({**others, name: landing}),
        (shown, landing),
    )
    d.shot(f"{label}_held")

    mouse(d, "release", end)
    d.wait_until(lambda: _in_place(d), f"{label}: let go, all in their places")
    let_go = tile_rects(d)
    d.check(
        f"{label}: let go, it landed there, the others as shown",
        all(
            is_near(let_go[n], r, slack=1) for n, r in {**others, name: landing}.items()
        ),
        (shown, landing, let_go),
    )
    d.check(f"{label}: let go, none would land", _landing(d) is None)
    d.shot(f"{label}_let_go")
    return before, let_go


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d, mode="grid.mode.mosaic")

    d.part(_chosen_from_the_menu)
    d.part(_only_the_lock_on_a_video)
    d.part(_moved_by_its_middle)
    d.part(_pulled_to_the_edge)
    d.part(_sized_by_its_edge)
    d.part(_window_resized)
    d.part(_window_resized_with_a_lock)


def _chosen_from_the_menu(d):
    grid = d.managers.grid
    d.check("Mosaic", grid.is_mode(GridMode.MOSAIC))

    # its menu: what is Free Tiles' alone not there
    actions = d.managers.actions.by_id

    def shown(name):
        action = actions[name]
        return action.show_if is None or bool(action.show_if())

    there = [
        "tiles.lock",
        "tiles.reorder_to_fit",
        "tiles.crop.20",
        "tiles.pull.near",
        "tiles.animate",
        "tiles.snap.window_edges",
    ]
    gone = [
        "grid.cell.bigger",
        "grid.reset_sizes",
        "tiles.arrange",
        "tiles.fit_to_window",
        "tiles.overlap.on",
        "tiles.fill_space",
        "grid.lines.fit_to_videos",
        "grid.lines.reset",
    ]
    d.check("in the menu", all(map(shown, there)), {n: shown(n) for n in there})
    d.check("not in the menu", not any(map(shown, gone)), {n: shown(n) for n in gone})
    # Reorder to Fit and Crop Limit in the Grid menu itself
    inline_if = SUBMENUS["Arrange"]["inline_if"]
    d.check("Arrange put in the menu", d.ctx.commands.resolve(inline_if)())
    d.check("none over another", not overlapping(tile_rects(d)), tile_rects(d))
    d.shot("0_arranged")


def _only_the_lock_on_a_video(d):
    """Each video's own buttons: only its lock."""

    overlay = d.cells[0].overlay
    d.check(
        "only the lock on the video",
        not overlay._cell_size_wanted
        and overlay._tile_buttons_wanted
        and not overlay._fill_buttons_wanted,
        (
            overlay._cell_size_wanted,
            overlay._tile_buttons_wanted,
            overlay._fill_buttons_wanted,
        ),
    )


def _moved_by_its_middle(d):
    """A, by its middle, toward the bottom right corner: with Pull to Edge off, it
    lands where it is let go of."""

    d.act(d.cells[0], "tiles.pull.off")
    d.check("Pull to Edge off", d.ask("tiles.is_pull", TilePull.OFF))
    a = tile_rects(d)["a.mp4"]
    start = tile_point(d, a.center_x, a.center_y)

    _, moved = _held_and_let_go(d, "a.mp4", start, start + QPoint(120, 80), "1_moved")
    d.check("a moved", moved["a.mp4"].left > a.left, (a, moved["a.mp4"]))
    d.act(d.cells[0], "grid.undo")
    d.wait_until(lambda: _in_place(d), "undone, all in their places")


def _pulled_to_the_edge(d):
    """With Pull to Edge on, let go of near the window's left edge, it lands against
    it, as big as it was; with Alt held, where it is let go."""

    d.act(d.cells[0], "tiles.pull.near")
    a = tile_rects(d)["a.mp4"]
    start = tile_point(d, a.center_x, a.center_y)
    off_edge = QPoint(round(40 - a.left), 60)
    drag(d, start, start + off_edge, release=False)
    d.wait_until(lambda: _in_place(d), "held near the edge, the others in place")
    held = tile_rects(d)["a.mp4"]
    landing = _landing(d)
    d.check(
        "held near the edge: where the pointer has it, to land against the edge",
        abs(held.left - 40) < 2 and landing.left == 0,
        (held, landing),
    )
    d.shot("1b_held_near_edge")
    mouse(d, "release", start + off_edge)
    d.wait_until(lambda: _in_place(d), "let go near the edge, all in their places")
    pulled = tile_rects(d)["a.mp4"]
    d.check(
        "let go near the edge: against it, as big",
        pulled.left == 0 and abs(pulled.width - a.width) < 1,
        (a, pulled),
    )
    d.check("none over another", not overlapping(tile_rects(d)), tile_rects(d))
    d.shot("1c_pulled")
    d.act(d.cells[0], "grid.undo")
    d.wait_until(lambda: _in_place(d), "undone, all in their places")

    drag(d, start, start + off_edge, modifiers=Qt.KeyboardModifier.AltModifier)
    d.wait_until(lambda: _in_place(d), "let go with Alt, all in their places")
    free = tile_rects(d)["a.mp4"]
    d.check("let go with Alt: where it was let go", abs(free.left - 40) < 2, free)
    d.act(d.cells[0], "grid.undo")
    d.wait_until(lambda: _in_place(d), "undone, all in their places")


def _sized_by_its_edge(d):
    """B made bigger by its left edge."""

    b = tile_rects(d)["b.mp4"]
    edge = tile_point(d, b.left + 1, b.center_y)
    before, sized = _held_and_let_go(d, "b.mp4", edge, edge - QPoint(120, 0), "2_sized")
    d.check("b bigger", _area(sized["b.mp4"]) > 1.2 * _area(b), (b, sized["b.mp4"]))
    d.check("sized by its edge: locked", _is_locked(d, "b.mp4"))

    d.act(d.cells[0], "grid.undo")
    d.check_soon(
        "undone: as before the sizing",
        lambda: all(is_near(tile_rects(d)[n], r, slack=1) for n, r in before.items()),
        lambda: (before, tile_rects(d)),
    )
    d.check_soon("undone: not locked", lambda: not _is_locked(d, "b.mp4"))


def _window_resized(d):
    """The window made narrower: arranged for it at once, not once done."""

    grid = d.managers.grid
    d.player.resize(WIDTH - 150, HEIGHT)
    d.pump(0.05)
    rects = tile_rects(d)
    width = d.managers.grid.free_page().rect.width()
    d.check(
        "resized: arranged at once",
        grid._tiled.arranger._arranged_at == grid.area_size()
        and not overlapping(rects),
        (grid._tiled.arranger._arranged_at, grid.area_size(), rects),
    )
    d.check(
        "resized: all in the window",
        all(r.right <= width + 0.5 for r in rects.values()),
        (width, rects),
    )
    d.shot("3_resized")


def _window_resized_with_a_lock(d):
    """B sized again, so locked, and the window made narrower, then wider: the others
    around it, none over another, all in the window."""

    grid = d.managers.grid
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.5)
    b = tile_rects(d)["b.mp4"]
    edge = tile_point(d, b.left + 1, b.center_y)
    drag(d, edge, edge - QPoint(120, 0))
    d.wait_until(lambda: _in_place(d), "sized again, all in their places")
    d.check("sized again: locked", _is_locked(d, "b.mp4"))
    for width in (WIDTH - 100, WIDTH - 200, WIDTH - 100, WIDTH):
        d.player.resize(width, HEIGHT)
        d.pump(0.05)
    d.wait_until(
        lambda: not grid._tiled.arranger._arrange_timer.isActive(), "resize done"
    )
    d.wait_until(lambda: _in_place(d), "resized with a lock, all in their places")
    rects = tile_rects(d)
    page = d.managers.grid.free_page().rect
    d.check("resized with a lock: none over another", not overlapping(rects), rects)
    d.check(
        "resized with a lock: all in the window",
        all(
            r.right <= page.width() + 0.5 and r.bottom <= page.height() + 0.5
            for r in rects.values()
        ),
        (page, rects),
    )
    d.check("resized with a lock: still locked", _is_locked(d, "b.mp4"))
    d.shot("4_locked_resized")
