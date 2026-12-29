"""Free Tiles, Tile Overlap: Push Aside. A tile dragged onto another makes
it smaller in its own place, keeping its shape, and it comes back as the
tile goes away; over too much of it, it goes where there is room. Esc puts
them all back with nothing to undo; let go of, the drag is one change to
undo. Make Room sets aside the tiles one is over.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from gridplayer.params.static import TileOverlap
from tests.real_app.support.cells import cell_named
from tests.real_app.support.grid import undo_steps
from tests.real_app.support.mouse import drag, keep_videos_from_dragging, mouse
from tests.real_app.support.tiles import (
    is_near,
    open_as_tiles,
    overlapping,
    place_tile,
    tile_point,
    tile_rects,
)

A = (20, 20, 220, 120)
B = (260, 20, 460, 120)
C = (20, 200, 220, 300)


def _is_inside(rect, spot) -> bool:
    return (
        rect.left >= spot[0] - 0.5
        and rect.top >= spot[1] - 0.5
        and rect.right <= spot[2] + 0.5
        and rect.bottom <= spot[3] + 0.5
    )


def _shape(rect) -> float:
    return rect.width / rect.height


def _are_as_placed(d) -> bool:
    rects = tile_rects(d)
    return is_near(rects["a.mp4"], A) and is_near(rects["b.mp4"], B)


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d)
    place_tile(d, "a.mp4", A)
    place_tile(d, "b.mp4", B)
    place_tile(d, "c.mp4", C)

    a = cell_named(d, "a.mp4")
    d.act(a, "tiles.overlap.push")
    d.check_soon(
        "Push Aside on",
        lambda: d.managers.tiles.overlap() == TileOverlap.PUSH,
        lambda: d.managers.tiles.overlap(),
    )

    # a dragged by its middle onto b, held: b smaller in its own place
    drag(d, tile_point(d, 120, 70), tile_point(d, 220, 70), release=False)
    rects = tile_rects(d)
    b_rect = rects["b.mp4"]
    d.check("a went onto b's place", rects["a.mp4"].right > B[0], rects["a.mp4"])
    d.check("none over another", not overlapping(rects), rects)
    d.check(
        "b smaller in its place, of its shape",
        b_rect.width < 199
        and _is_inside(b_rect, B)
        and is_near((_shape(b_rect),), (2,), 0.05),
        b_rect,
    )
    d.shot("1_pushed")

    # back again, still held: b as it was
    mouse(d, "move", tile_point(d, 125, 70))
    mouse(d, "move", tile_point(d, 120, 70))
    d.stays(
        "b back as a goes away",
        lambda: is_near(tile_rects(d)["b.mp4"], B),
        0.1,
        lambda: tile_rects(d)["b.mp4"],
    )

    # Esc: all back, nothing to undo
    undo = undo_steps(d)
    undone = len(undo)
    mouse(d, "move", tile_point(d, 220, 70))
    QTest.keyClick(d.player.windowHandle(), Qt.Key.Key_Escape)
    d.pump(0.2)
    mouse(d, "release", tile_point(d, 220, 70))
    d.stays("Esc put them back", lambda: _are_as_placed(d), 0.2, lambda: tile_rects(d))
    d.check("nothing to undo from Esc", len(undo) == undone, len(undo))

    # over most of b: b goes where there is room, as big as it was
    drag(d, tile_point(d, 120, 70), tile_point(d, 320, 70))
    rects = tile_rects(d)
    b_rect = rects["b.mp4"]
    d.check("none over another once let go", not overlapping(rects), rects)
    d.check(
        "b gone where there is room",
        not _is_inside(b_rect, B) and is_near((b_rect.width,), (200,)),
        b_rect,
    )
    d.shot("2_jumped")
    d.act(a, "grid.undo")
    d.check_soon("one change undone", lambda: _are_as_placed(d), lambda: tile_rects(d))

    # Make Room: a put over b, b set aside
    d.managers.tiles.set_overlap(TileOverlap.ON)
    place_tile(d, "a.mp4", (100, 20, 300, 120))
    d.act(a, "tiles.make_room")
    d.check_soon(
        "Make Room left none over another",
        lambda: not overlapping(tile_rects(d)),
        lambda: tile_rects(d),
    )
    d.stays(
        "a stayed",
        lambda: is_near(tile_rects(d)["a.mp4"], (100, 20, 300, 120)),
        0.2,
        lambda: tile_rects(d)["a.mp4"],
    )
    b_rect = tile_rects(d)["b.mp4"]
    d.check("b in its place", _is_inside(b_rect, B), b_rect)
    d.shot("3_made_room")
