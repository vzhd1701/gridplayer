"""Free Tiles, Lock Tile: a locked tile is neither moved nor sized by
hand, its edges give no resize pointer, and the others stop at it, even
with Tile Overlap on, or pushing aside, a lock shown on it while one
is moved. It is in front of the others. Arrange Tiles leaves it where it
is, the others laid out beside it; Fit Tiles to Window makes it bigger
with them.
"""

from gridplayer.params.static import TileOverlap
from tests.real_app.support.cells import cell_named
from tests.real_app.support.mouse import (
    drag,
    keep_videos_from_dragging,
    mouse,
    pointer_shape,
)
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


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d)
    place_tile(d, "a.mp4", A)
    place_tile(d, "b.mp4", B)
    place_tile(d, "c.mp4", C)

    grid = d.player._managers_inst["grid"]
    a, b = cell_named(d, "a.mp4"), cell_named(d, "b.mp4")

    d.act(b, "tiles.lock")
    d.check_soon(
        "b locked", lambda: grid.tiles.locked == {b.video_id}, lambda: grid.tiles.locked
    )
    d.check_soon(
        "b in front",
        lambda: list(grid.tiles.tiles)[-1] == b.video_id,
        lambda: list(grid.tiles.tiles),
    )

    # its edge: no resize pointer
    mouse(d, "move", tile_point(d, 459, 70))
    d.stays(
        "no resize pointer on b's edge",
        lambda: pointer_shape() is None,
        0.2,
        lambda: pointer_shape(),
    )

    # its middle dragged: it stays
    drag(d, tile_point(d, 360, 70), tile_point(d, 400, 200))
    d.check("b stayed", is_near(tile_rects(d)["b.mp4"], B), tile_rects(d)["b.mp4"])

    # another held: a lock on b, and only while it is
    badges = d.player._managers_inst["free_tiles"]._locks._badges
    drag(d, tile_point(d, 120, 250), tile_point(d, 160, 250), release=False)
    shown = [x.geometry() for x in badges if x.isVisible()]
    b_middle = tile_point(d, 360, 70)
    d.check(
        "a lock on b while c is moved",
        len(shown) == 1 and shown[0].contains(b_middle),
        shown,
    )
    d.shot("0_lock_shown")
    mouse(d, "release", tile_point(d, 160, 250))
    d.check_soon(
        "no lock once let go",
        lambda: not [x.geometry() for x in badges if x.isVisible()],
        lambda: [x.geometry() for x in badges if x.isVisible()],
    )
    place_tile(d, "c.mp4", C)

    for overlap in TileOverlap:
        d.managers.tiles.set_overlap(overlap)
        place_tile(d, "a.mp4", A)
        drag(d, tile_point(d, 120, 70), tile_point(d, 260, 70))
        rects = tile_rects(d)
        d.check(
            f"a stopped at b ({overlap.name})",
            is_near(rects["a.mp4"], (60, 20, 260, 120)) and is_near(rects["b.mp4"], B),
            rects,
        )
    d.shot("1_stopped")

    d.act(a, "tiles.arrange")
    d.stays(
        "b stayed when arranged",
        lambda: is_near(tile_rects(d)["b.mp4"], B),
        0.3,
        lambda: tile_rects(d)["b.mp4"],
    )
    rects = tile_rects(d)
    d.check("arranged with none over another", not overlapping(rects), rects)
    d.shot("2_arranged")
    d.act(a, "grid.undo")
    d.pump(0.2)
    d.act(a, "tiles.fit_to_window")
    d.check_soon(
        "b bigger with the others",
        lambda: tile_rects(d)["b.mp4"].width > 210 and not overlapping(tile_rects(d)),
        lambda: tile_rects(d),
    )

    d.act(b, "tiles.lock")
    d.check_soon(
        "b let go of", lambda: grid.tiles.locked == set(), lambda: grid.tiles.locked
    )
