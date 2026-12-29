"""Free Tiles: the grid made tiles where its cells are, moved and sized by
hand with the mouse. A tile dragged by its middle goes with the pointer
and stops at one in the way, sliding along it; that is no click of the
video, nor a drag of it, while a click still is. Sized by a corner it
keeps its shape and its other corner, and stops at a tile in the way, Esc
puts it back, a word by the pointer says what it snapped to. One tight under
another, of another shape than its video's, sized by its side keeps its
shape, with no jump, and grows away from the one above, never over it,
nor moved over it after. Shift frees its shape, and a double click on an
edge stretches it to the page's edge. Arrange Tiles lays them out anew,
and Undo takes that back. A video added goes where there is room. Single
Mode leaves the tiles as they were. The window made wider, they are
scaled together to fill it; with Keep Tile Sizes, they stay as big, in
the middle, the room beside them free to move one to,
which makes the layout the window's shape; made back untouched, the tiles
kept are as they were. Rows First takes the videos in the order the tiles are
read in.
"""

from PyQt6.QtCore import QEvent, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.params.static import GridMode
from tests.real_app.support.cells import cell_named, open_videos
from tests.real_app.support.mouse import (
    drag,
    keep_videos_from_dragging,
    mouse,
    pointer_shape,
)
from tests.real_app.support.tiles import (
    HEIGHT,
    WIDTH,
    is_near,
    overlapping,
    place_tile,
    tile_point,
    tile_rects,
)


def _is_in_middle(rects, width) -> bool:
    """Whether there is as much room left of the tiles as right of them."""

    left = min(r.left for r in rects.values())
    right = width - max(r.right for r in rects.values())
    return abs(left - right) < 2


def scenario(d):
    # a drag of a video, which would hold the tile still until let go
    video_drags = keep_videos_from_dragging()

    open_videos(d, *d.media.clips, size=(WIDTH, HEIGHT))
    d.wait_until(lambda: not any(c.video_params.is_paused for c in d.cells), "playing")
    d.pump(0.5)

    # the cells made tiles, nothing moving
    cells = {c.video_params.uri.name: c.geometry() for c in d.cells}
    d.act(d.cells[0], "grid.mode.free_tiles")
    d.pump(0.3)
    d.check("Free Tiles", d.managers.grid.is_free())
    now = {c.video_params.uri.name: c.geometry() for c in d.cells}
    d.check("each tile where its cell was", now == cells, (now, cells))

    # laid out by hand, to know where they are
    place_tile(d, "a.mp4", (20, 20, 260, 155))
    place_tile(d, "b.mp4", (300, 20, 540, 155))
    place_tile(d, "c.mp4", (20, 200, 260, 335))
    d.shot("1_tiles")

    # tight under a, wider than its video: sized by its side, no jump, and
    # down, away from a; moved up after, it stops at a
    place_tile(d, "a.mp4", (20, 20, 290, 155))
    place_tile(d, "c.mp4", (20, 155, 380, 290))
    drag(d, tile_point(d, 379, 222), tile_point(d, 440, 222))
    c_rect = tile_rects(d)["c.mp4"]
    d.check(
        "c sized by its side kept its shape and grew away from a",
        is_near(c_rect, (20, 155, 440, 312.5)),
        c_rect,
    )
    drag(d, tile_point(d, 200, 240), tile_point(d, 200, 100))
    c_rect = tile_rects(d)["c.mp4"]
    d.check("c moved up stopped at a", is_near(c_rect, (20, 155, 440, 312.5)), c_rect)
    d.check("no tile over another", not overlapping(tile_rects(d)), tile_rects(d))
    place_tile(d, "a.mp4", (20, 20, 260, 155))
    place_tile(d, "c.mp4", (20, 200, 260, 335))

    # the pointer turns on an edge, not in the middle
    mouse(d, "move", tile_point(d, 21, 90))
    d.check(
        "a resize pointer on the left edge",
        pointer_shape() == Qt.CursorShape.SizeHorCursor,
        pointer_shape(),
    )
    mouse(d, "move", tile_point(d, 140, 90))
    d.check("none in the middle", pointer_shape() is None, pointer_shape())

    # b dragged by its middle to where c is: flush against a, slid down
    b = cell_named(d, "b.mp4")
    drag(d, tile_point(d, 420, 87), tile_point(d, 160, 300))
    rects = tile_rects(d)
    d.check(
        "b stopped at a and slid down past c",
        is_near(rects["b.mp4"], (260, 233, 500, 368)),
        rects["b.mp4"],
    )
    d.check("no tile over another", not overlapping(rects), overlapping(rects))
    d.check("the drag no click of b", not b.video_params.is_paused)
    d.check("nor a drag of the video", not video_drags, len(video_drags))
    d.shot("2_moved")

    # a click is still one
    c = cell_named(d, "c.mp4")
    mouse(d, "move", tile_point(d, 140, 270))
    mouse(d, "press", tile_point(d, 140, 270))
    mouse(d, "release", tile_point(d, 140, 270))
    d.wait_until(lambda: c.video_params.is_paused, "a click pauses c", timeout=3)
    d.run(c, "active_block.do", "set_pause", False)

    # a sized by its corner, the pointer going over c below it: its shape
    # and its top left corner kept, its bottom on c
    drag(d, tile_point(d, 259, 154), tile_point(d, 400, 300))
    a = tile_rects(d)["a.mp4"]
    d.check("a stopped at c, its shape kept", is_near(a, (20, 20, 340, 200)), a)

    # Esc puts it back, with nothing to undo
    undo = d.player._managers_inst["grid"]._history._undo
    undo_before = len(undo)
    drag(d, tile_point(d, 339, 199), tile_point(d, 200, 120), release=False)
    QTest.keyClick(d.player.windowHandle(), Qt.Key.Key_Escape)
    d.pump(0.1)
    mouse(d, "release", tile_point(d, 200, 120))
    a = tile_rects(d)["a.mp4"]
    d.check("Esc put a back", is_near(a, (20, 20, 340, 200)), a)
    d.check("nothing to undo from Esc", len(undo) == undo_before, len(undo))

    # snapped to the page's edge: lines and a word say so; Esc
    drag(d, tile_point(d, 140, 270), tile_point(d, 124, 270), release=False)
    tag = d.player._managers_inst["free_tiles"]._tag
    said = tag._text if tag is not None and tag.isVisible() else None
    # its top at the page's middle too, as it was, and on a's bottom
    d.check(
        "c at the page's edge, and it says so",
        said == "Page middle, Page edge, Touching",
        said,
    )
    d.shot("3_snapped")
    QTest.keyClick(d.player.windowHandle(), Qt.Key.Key_Escape)
    d.pump(0.1)
    mouse(d, "release", tile_point(d, 124, 270))
    d.check("no word once let go", not tag.isVisible())
    c_rect = tile_rects(d)["c.mp4"]
    d.check("Esc put c back", is_near(c_rect, (20, 200, 260, 335)), c_rect)

    # the application left while it is held (Alt+Tab): let go of there,
    # nothing of it left over the other windows, one change to undo
    drag(d, tile_point(d, 140, 270), tile_point(d, 124, 270), release=False)
    manager = d.player._managers_inst["free_tiles"]
    QApplication.sendEvent(
        QApplication.instance(), QEvent(QEvent.Type.ApplicationDeactivate)
    )
    d.pump(0.1)
    frame = manager._frame
    left_shown = [
        w
        for w in (*manager._guides, tag, *frame._outline, *frame._lit, *frame._dashed)
        if w.isVisible()
    ]
    d.check("let go of on leaving", manager._drag is None)
    d.check("nothing shown once left", not left_shown, left_shown)
    mouse(d, "release", tile_point(d, 124, 270))
    d.act(d.cells[0], "grid.undo")
    d.pump(0.3)
    c_rect = tile_rects(d)["c.mp4"]
    d.check("undone, c back", is_near(c_rect, (20, 200, 260, 335)), c_rect)

    # Shift: any shape
    drag(
        d,
        tile_point(d, 140, 334),
        tile_point(d, 140, 380),
        modifiers=Qt.KeyboardModifier.ShiftModifier,
    )
    c_rect = tile_rects(d)["c.mp4"]
    d.check("c made taller, as wide", is_near(c_rect, (20, 200, 260, 380)), c_rect)

    # a double click on b's right edge: to the page's edge
    mouse(d, "move", tile_point(d, 499, 300))
    mouse(d, "double", tile_point(d, 499, 300))
    d.pump(0.2)
    b_rect = tile_rects(d)["b.mp4"]
    d.check(
        "b stretched to the page's edge", is_near(b_rect, (260, 233, 700, 368)), b_rect
    )
    d.shot("3_sized")

    # undone, one step back; Arrange, and undone
    by_hand = tile_rects(d)
    d.act(d.cells[0], "tiles.arrange")
    d.pump(0.3)
    rects = tile_rects(d)
    d.check("arranged: none over another", not overlapping(rects), rects)
    d.check("arranged anew", rects != by_hand, rects)
    d.shot("4_arranged")
    d.act(d.cells[0], "grid.undo")
    d.pump(0.3)
    d.check("Arrange undone", tile_rects(d) == by_hand, tile_rects(d))

    # a video added: where there is room
    d.open(d.media.clips[0])
    d.wait_until(lambda: len(d.cells) == 4, "four cells")
    d.pump(0.5)
    rects = d.managers.grid.free_page().tiles.rects(
        d.managers.grid.free_page().rect.width(),
        d.managers.grid.free_page().rect.height(),
    )
    d.check(
        "four tiles, none over another",
        len(rects) == 4 and not overlapping(rects),
        rects,
    )
    d.shot("5_added")

    # Single Mode and back: the tiles as they were
    tiles = dict(d.managers.grid.free_page().tiles.tiles)
    d.act(d.cells[0], "single_mode.toggle")
    d.pump(0.5)
    d.check("Single Mode", d.managers.single_mode.is_on)
    d.act(d.cells[0], "single_mode.toggle")
    d.pump(0.5)
    d.check("the tiles as they were", d.managers.grid.free_page().tiles.tiles == tiles)

    # the window made wider, Scale to Fit: the tiles scaled together to fill
    # it, from top to bottom; made back, as they are kept, fitted
    free = d.player._managers_inst["grid"].tiles
    stored = dict(free.tiles)
    page_shape = free.page_shape
    d.player.resize(WIDTH + 300, HEIGHT)
    d.pump(0.5)
    page = d.managers.grid.free_page()
    d.check("the page is all of the area", page.rect == d.managers.grid.grid_area())
    rects = tile_rects(d)
    top = min(r.top for r in rects.values())
    bottom = max(r.bottom for r in rects.values())
    d.check(
        "wider: fitted top to bottom",
        top < 1 and bottom > page.rect.height() - 1,
        rects,
    )
    d.shot("6_wider_fitted")
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.5)
    d.check(
        "made back: kept as they were",
        free.tiles == stored and free.page_shape == page_shape,
    )

    # Keep Tile Sizes, wider: the tiles as big, in the middle, the room
    # beside them free; made back, as before
    d.act(d.cells[0], "tiles.window_resize.keep")
    d.pump(0.3)
    stored = dict(free.tiles)
    page_shape = free.page_shape
    rects = tile_rects(d)
    sizes = {name: (r.width, r.height) for name, r in rects.items()}
    d.player.resize(WIDTH + 300, HEIGHT)
    d.pump(0.5)
    page = d.managers.grid.free_page()
    rects = tile_rects(d)
    d.check(
        "wider: the tiles as big",
        all(is_near((r.width, r.height), sizes[n]) for n, r in rects.items()),
        rects,
    )
    d.check("in the middle", _is_in_middle(rects, page.rect.width()), rects)
    d.shot("6_wider")
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.5)
    d.check(
        "made back: as they were",
        free.tiles == stored and free.page_shape == page_shape,
    )

    # wider again, the rightmost tile moved into the room beside
    d.player.resize(WIDTH + 300, HEIGHT)
    d.pump(0.5)
    name, rect = max(tile_rects(d).items(), key=lambda item: item[1].right)
    middle = tile_point(d, rect.center_x, rect.center_y)
    drag(d, middle, middle + QPoint(400, 0), steps=16)
    moved = tile_rects(d)[name]
    width = d.managers.grid.free_page().rect.width()
    d.check("moved into the room beside", moved.right > width - 2, (moved, width))
    area = d.managers.grid.grid_area()
    d.check(
        "the layout now the window's shape",
        abs(free.page_shape - area.width() / area.height()) < 0.01,
        (free.page_shape, page_shape),
    )
    d.shot("7_moved_beside")
    d.player.resize(WIDTH, HEIGHT)
    d.pump(0.5)

    # back to Rows First: in the order the tiles are read in
    order = d.managers.grid.free_page().tiles.order()
    d.run(d.cells[0], "grid.set_mode", GridMode.AUTO_ROWS)
    d.pump(0.3)
    d.check("not Free Tiles", not d.managers.grid.is_free())
    d.check(
        "the videos in reading order",
        d.managers.grid.layout_order() == order,
        (d.managers.grid.layout_order(), order),
    )
