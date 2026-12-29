"""Free Tiles, equal gaps. Off at first: a tile dragged beside two others
only lines up with them. Turned on in Snap To, it snaps to be as far from
them as they are from each other, the gaps marked and said so; not with
Alt. One dragged over a big tile into a corner snaps to the margin another
has in the corner across.
"""

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from gridplayer.params.static import TileSnap
from tests.real_app.support.cells import cell_named
from tests.real_app.support.mouse import drag, keep_videos_from_dragging, mouse
from tests.real_app.support.tiles import (
    is_near,
    open_as_tiles,
    place_tile,
    tile_point,
    tile_rects,
)


def _manager(d):
    return d.player._managers_inst["free_tiles"]


def _gap_marks(d):
    return [mark for mark in _manager(d)._gaps if mark.isVisible()]


def scenario(d):
    keep_videos_from_dragging()
    open_as_tiles(d)
    place_tile(d, "a.mp4", (20, 120, 180, 200))
    place_tile(d, "b.mp4", (210, 120, 370, 200))
    place_tile(d, "c.mp4", (420, 260, 580, 340))

    # off at first: c dragged up beside b, 33 from it, stays so
    drag(d, tile_point(d, 500, 300), tile_point(d, 483, 163), release=False)
    rects = tile_rects(d)
    d.check(
        "not snapped to the gap", is_near(rects["c.mp4"], (403, 120, 563, 200)), rects
    )
    d.check("no gaps marked", not _gap_marks(d), len(_gap_marks(d)))
    QTest.keyClick(d.player.windowHandle(), Qt.Key.Key_Escape)
    d.pump(0.2)
    mouse(d, "release", tile_point(d, 483, 163))
    d.pump(0.2)

    d.act(d.cells[0], "tiles.snap.equal_gaps")
    d.check(
        "Equal Gaps on",
        d.ask("free_tiles.is_snap", TileSnap.EQUAL_GAPS),
        d.ask("free_tiles.is_snap", TileSnap.EQUAL_GAPS),
    )

    # on: 30 from b, as a is
    drag(d, tile_point(d, 500, 300), tile_point(d, 483, 163), release=False)
    rects = tile_rects(d)
    d.check(
        "c snapped to the gap", is_near(rects["c.mp4"], (400, 120, 560, 200)), rects
    )
    d.check("both gaps marked", len(_gap_marks(d)) == 2, len(_gap_marks(d)))
    tag = _manager(d)._tag
    d.check("said so", tag is not None and "Same gap" in tag._text, tag and tag._text)
    d.shot("1_row")
    mouse(d, "release", tile_point(d, 483, 163))
    d.check_soon(
        "marks gone once let go", lambda: not _gap_marks(d), lambda: len(_gap_marks(d))
    )

    # with Alt, moved as the pointer goes
    drag(
        d,
        tile_point(d, 480, 160),
        tile_point(d, 485, 165),
        modifiers=Qt.KeyboardModifier.AltModifier,
        release=False,
    )
    d.check("no marks with Alt", not _gap_marks(d), len(_gap_marks(d)))
    QTest.keyClick(d.player.windowHandle(), Qt.Key.Key_Escape)
    d.pump(0.2)
    mouse(d, "release", tile_point(d, 485, 165))
    d.pump(0.2)

    # over a big one: a in the top left corner, c taken to the bottom right
    a = cell_named(d, "a.mp4")
    d.act(a, "tiles.overlap.on")
    d.pump(0.2)
    page = d.managers.grid.free_page().rect
    width, height = page.width(), page.height()
    place_tile(d, "b.mp4", (0, 0, width, height))
    place_tile(d, "a.mp4", (16, 16, 144, 88))
    place_tile(d, "c.mp4", (300, 150, 428, 222))
    d.managers.tiles.bring_to_front(a.video_id)
    d.managers.tiles.bring_to_front(cell_named(d, "c.mp4").video_id)
    d.pump(0.2)

    # 4 and 3 short of a's margin
    left, top = width - 16 - 128, height - 16 - 72
    end = (364 + left - 300 - 4, 186 + top - 150 - 3)
    drag(d, tile_point(d, 364, 186), tile_point(d, *end), release=False)
    rects = tile_rects(d)
    d.check(
        "c as far in from its corner as a",
        is_near(rects["c.mp4"], (left, top, left + 128, top + 72)),
        rects["c.mp4"],
    )
    d.check("its margins and a's marked", len(_gap_marks(d)) == 4, len(_gap_marks(d)))
    d.shot("2_corner")
    mouse(d, "release", tile_point(d, *end))
    d.pump(0.2)
