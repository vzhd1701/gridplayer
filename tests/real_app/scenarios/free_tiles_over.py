"""Free Tiles, Tile Overlap: On. A tile dragged onto another goes
over it, in front of it, and pointing there points at it; Send to Back
puts it behind, Undo in front again. Near a tile's edge its frame shows
its outline and the edge lit; while it is sized, dashed where it started
too, none of it once let go, and no overlay shown while it is held. Ctrl+Click puts a tile in front,
Ctrl+Shift+Click behind. Overlap off, a tile over another moves as
it likes until it is clear of it, and then stops at its edge. Closed and
opened again, a tile is where it was, as deep among the others.
"""

from PyQt6.QtCore import Qt

from gridplayer.params.static import TileOverlap
from tests.real_app.support.cells import cell_named
from tests.real_app.support.mouse import drag, keep_videos_from_dragging, mouse
from tests.real_app.support.tiles import (
    is_near,
    open_as_tiles,
    overlapping,
    place_tile,
    tile_point,
    tile_rects,
)


def _order(d) -> list[str]:
    tiles = d.player._managers_inst["grid"].tiles.tiles
    return [d.ctx.video_blocks.by_video_id(i).video_params.uri.name for i in tiles]


def _is_over(d, one, other) -> bool:
    return {one, other} in [set(pair) for pair in overlapping(tile_rects(d))]


def _shown(lines) -> int:
    return sum(1 for line in lines if line.isVisible())


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d)
    place_tile(d, "a.mp4", (20, 20, 260, 155))
    place_tile(d, "b.mp4", (300, 20, 540, 155))
    place_tile(d, "c.mp4", (20, 200, 260, 335))

    a, b = cell_named(d, "a.mp4"), cell_named(d, "b.mp4")
    actions = d.managers.actions.by_id
    actions["tiles.bring_to_front"].adapt()
    d.check("no stacking with Stop", actions["tiles.bring_to_front"].is_skipped)

    d.act(a, "tiles.overlap.on")
    d.check_soon(
        "Tile Overlap on",
        lambda: d.managers.tiles.overlap() == TileOverlap.ON,
        lambda: d.managers.tiles.overlap(),
    )
    actions["tiles.bring_to_front"].adapt()
    d.check("stacking in the menu", not actions["tiles.bring_to_front"].is_skipped)

    # near a's right edge: its frame, the edge lit
    frame = d.player._managers_inst["free_tiles"]._frame
    mouse(d, "move", tile_point(d, 259, 90))
    d.check_soon(
        "outline shown",
        lambda: _shown(frame._outline) == 4,
        lambda: _shown(frame._outline),
    )
    d.check_soon(
        "its edge lit", lambda: _shown(frame._lit) == 1, lambda: _shown(frame._lit)
    )
    d.stays("nothing dashed yet", lambda: _shown(frame._dashed) == 0, 0.1)

    # b sized by its left edge over a: dashed where it started while held
    place_tile(d, "b.mp4", (300, 20, 540, 155))
    d.managers.tiles.set_overlap(TileOverlap.ON)
    # the pointer stopped on it a moment: its overlay up, as it is to be after
    mouse(d, "move", tile_point(d, 301, 90))
    d.wait_until(lambda: b.overlay_control.is_up, "b's overlay up", timeout=5)
    drag(d, tile_point(d, 301, 90), tile_point(d, 200, 90), release=False)
    d.check("dashed while sized", _shown(frame._dashed) == 4, _shown(frame._dashed))
    shown = [c.video_params.uri.name for c in d.cells if c.overlay.is_shown]
    d.check("no overlay shown while sized", not shown, shown)
    d.shot("1_sizing_over")
    mouse(d, "release", tile_point(d, 200, 90))
    d.stays(
        "b over a",
        lambda: _is_over(d, "a.mp4", "b.mp4"),
        0.2,
        lambda: tile_rects(d)["b.mp4"],
    )
    d.check(
        "b in front of a",
        _order(d).index("b.mp4") > _order(d).index("a.mp4"),
        _order(d),
    )
    d.check_soon("no dashes once let go", lambda: _shown(frame._dashed) == 0)
    d.check_soon("its overlay back once let go", lambda: b.overlay.is_shown)

    # a dragged by its middle over b: in front of it, pointed at there
    drag(d, tile_point(d, 100, 90), tile_point(d, 160, 110))
    rects = tile_rects(d)
    d.check("a over b", _is_over(d, "a.mp4", "b.mp4"), rects)
    d.check("a in front", _order(d)[-1] == "a.mp4", _order(d))
    both = rects["a.mp4"].right - 5, rects["a.mp4"].center_y
    point = tile_point(d, *both)
    d.check("a pointed at", d.managers.grid.get_cell_at(point) is a)
    d.shot("2_over")

    # Send to Back, and undone
    d.act(a, "tiles.send_to_back")
    d.check_soon("a behind", lambda: _order(d)[0] == "a.mp4", lambda: _order(d))
    d.check_soon("b pointed at", lambda: d.managers.grid.get_cell_at(point) is b)
    d.shot("3_behind")
    d.act(a, "grid.undo")
    d.check_soon(
        "a in front again", lambda: _order(d)[-1] == "a.mp4", lambda: _order(d)
    )

    # Ctrl+Click on b's own part puts it in front, Ctrl+Shift+Click behind
    place_tile(d, "a.mp4", (20, 20, 260, 155))
    place_tile(d, "b.mp4", (200, 60, 440, 195))
    d.act(a, "tiles.bring_to_front")
    d.pump(0.2)
    own = tile_point(d, 400, 150)
    mouse(d, "move", own)
    mouse(d, "press", own, Qt.KeyboardModifier.ControlModifier)
    mouse(d, "release", own, Qt.KeyboardModifier.ControlModifier)
    d.check_soon(
        "Ctrl+Click put b in front", lambda: _order(d)[-1] == "b.mp4", lambda: _order(d)
    )
    d.stays("b still playing", lambda: not b.video_params.is_paused, 0.2)
    modifiers = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
    mouse(d, "press", own, modifiers)
    mouse(d, "release", own, modifiers)
    d.check_soon(
        "Ctrl+Shift+Click put b behind",
        lambda: _order(d)[0] == "b.mp4",
        lambda: _order(d),
    )

    # Stop: b, behind a, moves as it likes until it is clear of it, then
    # stops at its edge
    place_tile(d, "a.mp4", (20, 20, 260, 155))
    place_tile(d, "b.mp4", (200, 60, 440, 195))
    d.managers.tiles.set_overlap(TileOverlap.OFF)
    drag(d, tile_point(d, 400, 150), tile_point(d, 650, 150), steps=16)
    b_rect = tile_rects(d)["b.mp4"]
    d.check("b clear of a", not overlapping(tile_rects(d)), tile_rects(d))
    drag(d, tile_point(d, 650, 150), tile_point(d, 300, 150), steps=16)
    b_rect = tile_rects(d)["b.mp4"]
    d.check(
        "b stopped at a",
        not overlapping(tile_rects(d)) and is_near((b_rect.left,), (260,)),
        b_rect,
    )

    # closed over another and opened again: where it was, as deep
    d.managers.tiles.set_overlap(TileOverlap.ON)
    place_tile(d, "b.mp4", (200, 60, 440, 195))
    d.act(b, "tiles.send_to_back")
    d.pump(0.2)
    rect, order = tile_rects(d)["b.mp4"], _order(d)
    d.act(b, "video.close")
    d.wait_until(lambda: len(d.cells) == 2, "b closed")
    d.act(d.cells[0], "video.reopen_closed")
    d.wait_until(lambda: len(d.cells) == 3, "b opened again")
    d.stays(
        "b back where it was, as deep",
        lambda: is_near(tile_rects(d)["b.mp4"], rect) and _order(d) == order,
        0.3,
        lambda: (tile_rects(d)["b.mp4"], _order(d)),
    )
