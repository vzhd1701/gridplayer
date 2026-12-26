"""A bookmark's marker on the seek bar: its shape, its colours, and which of
them are drawn as one."""

import math
from collections.abc import Iterable, Sequence
from typing import NamedTuple

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF

from gridplayer.models.seek_mark import SeekMark, SeekMarkKind


class MarkerSize(NamedTuple):
    """The size of a bookmark's marker."""

    # how far it reaches either side of its middle
    half_width: float
    # how far down it hangs, to the tip of its point
    height: float
    # how much of that is the point, below its sides
    point: float


# A bookmark is marked by a marker pointing down at its place on the bar, the
# kind a video editor puts on its timeline: amber, or the colour the viewer
# gave it, where chapters are notched in the bar's own contrast colour, and
# rimmed in that colour so that it reads over the video behind it. The
# markers stand on a strip of their own right above the bar rather than on
# it, which leaves a click on the bar to seek exactly where it is, and a
# click on a marker to go exactly to its bookmark.
BOOKMARK_COLOR = "#ffab00"
BOOKMARK_MARKER = MarkerSize(half_width=3, height=9, point=4)

# the strip the markers stand on, their points on its last row
BOOKMARK_STRIP_HEIGHT = 13

# The one under the mouse becomes the hover label's pointer, grown, standing
# where it did with its point on the same row: the label names it where it
# is, and sits as low over it as it does over the bar.
BOOKMARK_TAIL = MarkerSize(half_width=4, height=BOOKMARK_STRIP_HEIGHT - 0.5, point=5)

# How far off a marker's middle the mouse can be and still be over it: half
# the width it grows to, and a pixel to spare.
BOOKMARK_HOVER_PX = BOOKMARK_TAIL.half_width + 1

# A marker standing for bookmarks of different colours is striped with them
# side by side, as many as there is room for across it: a pixel or two each.
BOOKMARK_STRIPES_MAX = 3


def marker_shape(middle_x: float, top: float, size: MarkerSize) -> QPolygonF:
    """A bookmark's marker hanging from top, pointed at its foot."""

    bottom = top + size.height
    sides = bottom - size.point

    return QPolygonF(
        [
            QPointF(middle_x - size.half_width, top),
            QPointF(middle_x + size.half_width, top),
            QPointF(middle_x + size.half_width, sides),
            QPointF(middle_x, bottom),
            QPointF(middle_x - size.half_width, sides),
        ]
    )


def marker_colors(colors: Iterable[str | None]) -> list[QColor]:
    """What a marker is drawn in, given the colours of the bookmarks it
    stands for: each once, first to last; the bookmarks' own for one given
    none."""

    shown = []

    for color in colors:
        color = color or BOOKMARK_COLOR

        if color not in shown:
            shown.append(color)

    if not shown:
        shown.append(BOOKMARK_COLOR)

    return [QColor(color) for color in shown[:BOOKMARK_STRIPES_MAX]]


def bookmark_colors(bookmarks: Iterable[SeekMark]) -> list[QColor]:
    """What the marker of these bookmarks is drawn in."""

    return marker_colors(bookmark.color for bookmark in bookmarks)


def _stripe_edges(left: float, right: float, count: int) -> list[float]:
    """Where stripes side by side across left to right part, on whole pixels;
    of three, the outer two as wide as each other."""

    inner: list[float] = [
        math.floor(left + (right - left) * i / count + 0.5) for i in range(1, count)
    ]

    if count == 3:
        inner[1] = left + right - inner[0]

    return [left - 1, *inner, right + 1]


def _draw_shape(painter: QPainter, shape: QPolygonF | QPainterPath) -> None:
    if isinstance(shape, QPainterPath):
        painter.drawPath(shape)
    else:
        painter.drawPolygon(shape)


def fill_bookmark_marker(
    painter: QPainter,
    shape: QPolygonF | QPainterPath,
    colors: Sequence[QColor | QBrush],
) -> None:
    """A marker's inside in its colours, striped where it has several.

    The stripes part on whole pixels, which keeps them sharp: a part across
    a pixel's middle would blend the two colours into a third.
    """

    painter.save()
    painter.setPen(Qt.PenStyle.NoPen)

    if len(colors) == 1:
        painter.setBrush(colors[0])
        _draw_shape(painter, shape)
        painter.restore()
        return

    bounds = shape.boundingRect()
    edges = _stripe_edges(bounds.left(), bounds.right(), len(colors))

    for color, left, right in zip(colors, edges, edges[1:]):
        painter.save()
        painter.setClipRect(
            QRectF(left, bounds.top() - 1, right - left, bounds.height() + 2),
            Qt.ClipOperation.IntersectClip,
        )
        painter.setBrush(color)
        _draw_shape(painter, shape)
        painter.restore()

    painter.restore()


def draw_bookmark_marker(
    painter: QPainter, shape: QPolygonF, colors: Sequence[QColor], rim: QColor
) -> None:
    """A marker in its colours, rimmed all round in a hairline, so that it
    reads over whatever is behind it."""

    fill_bookmark_marker(painter, shape, colors)

    pen = QPen(rim)
    pen.setCosmetic(True)

    painter.save()
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPolygon(shape)
    painter.restore()


def bookmark_markers(
    marks: Iterable[SeekMark], length: int, bar_width: int
) -> list[tuple[int, list[SeekMark]]]:
    """Where along the bar each marker stands, and the bookmarks it stands for.

    Bookmarks nearer together than a marker is wide share one: stood over one
    another they would read as a smudge, with the one on top hiding the rest.
    Those at the ends are kept whole above the bar, grown under the mouse as
    well.
    """

    if not length:
        return []

    bookmarks = sorted(
        (mark for mark in marks if mark.kind == SeekMarkKind.BOOKMARK),
        key=lambda mark: mark.time_ms,
    )

    edge = BOOKMARK_TAIL.half_width
    min_gap = BOOKMARK_MARKER.half_width * 2

    markers = []

    # Shared or not by how far apart they are exactly, which only grows as
    # the bar does: by whole pixels, two at the edge of sharing one would
    # part and join again pixel after pixel as the window is resized, the
    # pixels each is rounded to coming nearer and farther in turn. Each
    # stands at a whole pixel; one past where the one before it stands by
    # the gap or more lands as far from it or farther.
    group_x = None

    for mark in bookmarks:
        exact_x = bar_width * mark.time_ms / length
        exact_x = min(max(exact_x, edge), bar_width - edge - 1)

        if group_x is not None and exact_x - group_x < min_gap:
            markers[-1][1].append(mark)
            continue

        group_x = exact_x
        markers.append((math.ceil(exact_x), [mark]))

    return markers


def marker_under(
    markers: Sequence[tuple[int, list[SeekMark]]], mouse_x: float
) -> int | None:
    """Which of the markers the mouse is over, the nearest, None for none."""

    near = [
        (abs(x - mouse_x), index)
        for index, (x, _) in enumerate(markers)
        if abs(x - mouse_x) <= BOOKMARK_HOVER_PX
    ]

    return min(near)[1] if near else None
