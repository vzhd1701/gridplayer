"""Free Tiles and Mosaic: tiles by the file each one plays."""

from PyQt6.QtCore import QPoint

from gridplayer.utils.layout.free_tiles import Rect
from tests.real_app.support.cells import cell_named, open_videos
from tests.real_app.support.grid import tag_word

WIDTH, HEIGHT = 700, 400


def open_as_tiles(d, mode="grid.mode.free_tiles") -> None:
    """The three clips in a window of WIDTH by HEIGHT, made tiles where they are."""

    open_videos(d, *d.media.clips, size=(WIDTH, HEIGHT))
    d.pump(0.5)
    d.act(d.cells[0], mode)
    d.pump(0.3)


def tile_point(d, x, y) -> QPoint:
    """A point of the tiles' page, on the screen."""

    return d.managers.grid.free_page().rect.topLeft() + QPoint(round(x), round(y))


def tile_rects(d) -> dict[str, Rect]:
    page = d.managers.grid.free_page()
    rects = page.tiles.rects(page.rect.width(), page.rect.height())
    return {
        d.ctx.video_blocks.by_video_id(video_id).video_params.uri.name: rect
        for video_id, rect in rects.items()
    }


def place_tile(d, name, rect) -> None:
    page = d.managers.grid.free_page()
    d.managers.grid.set_free_tiles(
        {cell_named(d, name).video_id: Rect(*rect)},
        page.rect.width(),
        page.rect.height(),
    )
    d.pump(0.2)


def is_near(rect, expected, slack=1.5) -> bool:
    return all(abs(a - b) <= slack for a, b in zip(rect, expected, strict=True))


def overlapping(rects) -> list:
    """The pairs of tiles, by name, one over the other."""

    found = list(rects.items())
    return [
        (a, b)
        for i, (a, ra) in enumerate(found)
        for b, rb in found[i + 1 :]
        if ra.overlaps(rb)
    ]


def tile_word(d) -> str | None:
    """What the word beside a tile being dragged says, None where there is none."""

    return tag_word(d.managers.free_tiles._tag)
