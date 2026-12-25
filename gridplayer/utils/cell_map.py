"""The map of the grid in the Video Parameters window: a box for each cell,
where the cell is in the player window, at its size and shape, shrunk.

One rule for every grid mode, as the cells' places are what it is drawn
from: a grid, big cells, Mosaic, Fit Shapes, Show Big's strip, Free Tiles
overlapping in their stacking order. In Single Mode the others are out of
sight, so the map lays them all out as an even grid in their order, the
one shown framed and the rest dimmed: any can still be picked.

Plain numbers here, from 0 to 1 across the window, for it to be worked out
and tested apart from any widget.
"""

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass

# a box never smaller than this, of the map's width or height, to be hit
MIN_BOX = 0.07

# the even grid's gap between boxes, of the map
GRID_GAP = 0.012

# the states a video can be in: the map marks the last two, the line beside it
# names each
PLAYING = "playing"
PAUSED = "paused"
STOPPED = "stopped"
LOADING = "loading"
FAILED = "failed"

Rect = tuple[float, float, float, float]


@dataclass(frozen=True)
class CellPlace:
    """A cell as the player has it: its video's id, its number (first to
    last in the grid, from 1), and where it is in the window, in pixels;
    None for one out of sight."""

    video_id: object
    number: int
    rect: tuple[int, int, int, int] | None


@dataclass(frozen=True)
class MapBox:
    video_id: object
    number: int
    # x, y, width, height, from 0 to 1 across the map
    rect: Rect
    # out of sight behind the one shown in Single Mode
    is_dim: bool = False
    # the one shown in Single Mode
    is_shown: bool = False
    # a tile wholly under others: not on the map, listed apart (Hidden)
    is_under: bool = False


def map_boxes(
    places: list[CellPlace], window: tuple[int, int]
) -> tuple[list[MapBox], float]:
    """The boxes, back to front as the cells are stacked (places come in
    that order), and the map's height for a width of 1.

    window is the size of the player's window, in pixels."""

    width, height = window
    aspect = height / width if width > 0 and height > 0 else 9 / 16

    rects = [place.rect for place in places if place.rect is not None]

    if not places:
        return [], aspect

    if len(rects) < len(places):
        shown = [place for place in places if place.rect is not None]
        return _even_grid(places, shown), aspect

    boxes = []
    for index, (place, (x, y, w, h)) in enumerate(zip(places, rects, strict=True)):
        rect = _at_least((x / width, y / height, w / width, h / height))

        boxes.append(
            MapBox(
                place.video_id,
                place.number,
                rect,
                is_under=_is_covered((x, y, w, h), rects[index + 1 :]),
            )
        )

    return boxes, aspect


def _even_grid(places: list[CellPlace], shown: list[CellPlace]) -> list[MapBox]:
    """All of them in an even grid by number: the one in sight framed."""

    in_sight = {place.video_id for place in shown}
    ordered = sorted(places, key=lambda place: place.number)

    columns = math.ceil(math.sqrt(len(ordered)))
    rows = math.ceil(len(ordered) / columns)

    boxes = []
    for index, place in enumerate(ordered):
        row, column = divmod(index, columns)
        rect = (
            column / columns + GRID_GAP,
            row / rows + GRID_GAP,
            1 / columns - 2 * GRID_GAP,
            1 / rows - 2 * GRID_GAP,
        )
        is_shown = place.video_id in in_sight
        boxes.append(
            MapBox(
                place.video_id,
                place.number,
                rect,
                is_dim=not is_shown,
                is_shown=is_shown,
            )
        )

    return boxes


def _at_least(rect: Rect) -> Rect:
    """Grown about its middle to the smallest box that can be hit, kept
    inside the map."""

    x, y, w, h = rect

    if w < MIN_BOX:
        x, w = x + (w - MIN_BOX) / 2, MIN_BOX
    if h < MIN_BOX:
        y, h = y + (h - MIN_BOX) / 2, MIN_BOX

    x = min(max(x, 0.0), 1 - w)
    y = min(max(y, 0.0), 1 - h)

    return x, y, w, h


def _is_covered(rect: Rect, above: Sequence[Rect]) -> bool:
    """Whether the cells above cover all of it, to the pixel."""

    x, y, w, h = rect
    if w <= 0 or h <= 0:
        return False

    # cut into the pieces the edges of those above make, and every piece
    # inside one of them
    xs = sorted(
        {x, x + w, *(v for r in above for v in (r[0], r[0] + r[2]) if x < v < x + w)}
    )
    ys = sorted(
        {y, y + h, *(v for r in above for v in (r[1], r[1] + r[3]) if y < v < y + h)}
    )

    for left, right in itertools.pairwise(xs):
        for top, bottom in itertools.pairwise(ys):
            mid_x, mid_y = (left + right) / 2, (top + bottom) / 2
            if not any(
                r[0] <= mid_x <= r[0] + r[2] and r[1] <= mid_y <= r[1] + r[3]
                for r in above
            ):
                return False

    return True


def boxes_at(boxes: list[MapBox], point: tuple[float, float]) -> list[MapBox]:
    """The boxes over a point of the map, top first; those under others
    are not on the map."""

    px, py = point

    return [
        box
        for box in reversed(boxes)
        if not box.is_under
        and box.rect[0] <= px <= box.rect[0] + box.rect[2]
        and box.rect[1] <= py <= box.rect[1] + box.rect[3]
    ]
