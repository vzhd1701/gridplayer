"""Arrange around a locked tile in the middle, in the real app: the others
go on both sides of it, cut no more than the Crop Limit; Crop Limit Off
keeps their shapes; set from its menu item, it arranges them again."""

from tests.real_app.support.cells import cell_named
from tests.real_app.support.mouse import keep_videos_from_dragging
from tests.real_app.support.tiles import (
    is_near,
    open_as_tiles,
    overlapping,
    place_tile,
    tile_rects,
)

MIDDLE = (250, 100, 450, 300)


def _cut(rect, shape):
    stretch = (rect.width / rect.height) / shape
    return 1 - min(stretch, 1 / stretch)


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d)
    grid = d.player._managers_inst["grid"]
    d.check("crop limit 20% by default", grid._tiled.crop == 20, grid._tiled.crop)

    a, b = cell_named(d, "a.mp4"), cell_named(d, "b.mp4")
    place_tile(d, "a.mp4", MIDDLE)
    place_tile(d, "b.mp4", (0, 0, 100, 60))
    place_tile(d, "c.mp4", (600, 340, 700, 400))
    d.act(a, "tiles.lock")
    d.pump(0.2)
    d.shot("0_before")

    d.act(b, "tiles.arrange")
    d.stays(
        "a stayed",
        lambda: is_near(tile_rects(d)["a.mp4"], MIDDLE),
        0.3,
        lambda: tile_rects(d)["a.mp4"],
    )
    rects = tile_rects(d)
    shapes = {c.video_params.uri.name: c.picture_shape for c in d.cells}
    d.check("none over another", not overlapping(rects), rects)
    sides = {
        name: "left"
        if r.right <= MIDDLE[0] + 1
        else "right"
        if r.left >= MIDDLE[2] - 1
        else "other"
        for name, r in rects.items()
        if name != "a.mp4"
    }
    d.check("one on each side of a", sorted(sides.values()) == ["left", "right"], sides)
    cuts = {n: round(_cut(r, shapes[n]), 3) for n, r in rects.items() if n != "a.mp4"}
    d.check("cut no more than 20%", all(c <= 0.2 + 1e-3 for c in cuts.values()), cuts)
    d.shot("1_arranged_20")

    d.act(b, "tiles.crop.0")

    def cuts():
        others = {n: r for n, r in tile_rects(d).items() if n != "a.mp4"}
        return {n: round(_cut(r, shapes[n]), 3) for n, r in others.items()}

    d.check_soon(
        "Off: arranged again, shapes kept",
        lambda: all(c < 0.01 for c in cuts().values()),
        cuts,
    )
    d.stays(
        "Off: a stayed",
        lambda: is_near(tile_rects(d)["a.mp4"], MIDDLE),
        0.3,
        lambda: tile_rects(d)["a.mp4"],
    )
    rects = tile_rects(d)
    d.shot("2_arranged_off")

    d.act(b, "grid.undo")
    d.check_soon(
        "undone to 20%", lambda: grid._tiled.crop == 20, lambda: grid._tiled.crop
    )
