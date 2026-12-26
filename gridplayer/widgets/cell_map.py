"""The grid's map in the Video Parameters window: a box for each cell, where
the cell is, to pick the videos the window is for (see utils/cell_map.py).

A click picks that video alone; Shift-click adds one or takes it away.
Where tiles overlap, a click picks the top one, and another click there
the one under it. A tile wholly under others can't be clicked: the window
lists those apart (Hidden), and one picked or pointed at there is drawn
as an outline over the tiles that hide it. Pointing at a box names its
video, and outlines its cell.

What is drawn is the tiles, not the window: the room around them left out
(Free Tiles in a window grown much wider or taller than they are), at the
window's shape. The map takes their shape, as big as fits in MAP_MAX: a
narrow grid makes a narrow map, with no room either side. A video that
failed has its box hatched, one still loading its box dashed.
"""

from typing import Any

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.cell_map import FAILED, LOADING, MapBox, boxes_at
from gridplayer.utils.qt import translate
from gridplayer.widgets.settings_controls import theme_color

# the most the map takes, and the least, for tiles of an odd shape
MAP_MAX = QSize(160, 96)
MAP_MIN = QSize(48, 40)

# a click this near the last one is on the same spot: the next one down
SAME_SPOT_PX = 3

# a box this small has no room for its number
NUMBER_MIN_PX = 12

DIM_OPACITY = 0.45


class CellMap(QWidget):
    # a video picked: its id, and whether Shift was held
    clicked = pyqtSignal(object, bool)
    # the video whose box the mouse is over, None for none
    pointed = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._boxes: list[MapBox] = []
        self._aspect = 9 / 16
        self._names: dict[Any, str] = {}
        self._picked: set[Any] = set()
        # the boxes of videos failed or loading: their states, by id
        self._states: dict[Any, str] = {}
        # the tiles' bounds, as shares of the player's window; the map's
        # size for them; and where the window is on it: see _window_on_map
        self._bounds = (0.0, 0.0, 1.0, 1.0)
        self._area = self._map_rect()
        self._window = self._window_on_map()

        self._pointed: object = None
        # a tile under others pointed at in the window's list of them
        self._pointed_hidden: object = None
        # the last click: where, and the box it picked
        self._last_click: tuple[QPointF, object] | None = None

        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(translate("Video Parameters", "Grid map"))

    def set_map(
        self,
        boxes: list[MapBox],
        aspect: float,
        names: dict[Any, str],
        picked: set[Any],
        states: dict[Any, str] | None = None,
    ) -> None:
        """names: what each video is called, by its id; states: FAILED or
        LOADING, by id, for those that are. Told again and again while the
        window is open: painted only when it changed."""

        states = states or {}

        if (boxes, aspect, names, set(picked), states) == (
            self._boxes,
            self._aspect,
            self._names,
            self._picked,
            self._states,
        ):
            return

        was_area = self._area

        self._boxes = boxes
        self._aspect = aspect
        self._names = names
        self._picked = set(picked)
        self._states = dict(states)
        self._bounds = self._tiles_bounds()
        self._area = self._map_rect()
        self._window = self._window_on_map()

        if self._area != was_area:
            self.updateGeometry()

        self.update()

    def sizeHint(self) -> QSize:
        return self._area.size().toSize()

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _tiles_bounds(self) -> tuple[float, float, float, float]:
        shown = [box.rect for box in self._boxes if not box.is_under]
        if not shown:
            return 0.0, 0.0, 1.0, 1.0

        return (
            min(x for x, _y, _w, _h in shown),
            min(y for _x, y, _w, _h in shown),
            max(x + w for x, _y, w, _h in shown),
            max(y + h for _x, y, _w, h in shown),
        )

    def _tiles_size(self) -> tuple[float, float]:
        """The tiles' bounds in widths of the window, across and down."""

        left, top, right, bottom = self._bounds
        return max(right - left, 1e-6), max((bottom - top) * self._aspect, 1e-6)

    def _map_rect(self) -> QRectF:
        """As big as fits in MAP_MAX at the tiles' shape, and no smaller
        than MAP_MIN."""

        across, down = self._tiles_size()
        scale = min(MAP_MAX.width() / across, MAP_MAX.height() / down)
        return QRectF(
            0,
            0,
            max(round(across * scale), MAP_MIN.width()),
            max(round(down * scale), MAP_MIN.height()),
        )

    def _window_on_map(self) -> QRectF:
        """The player's window as it is laid on the map, maybe bigger than
        the map: the tiles' bounds fitted to it, at the window's shape."""

        left, top, _right, _bottom = self._bounds
        across, down = self._tiles_size()

        area = self._area
        scale = min(area.width() / across, area.height() / down)
        tiles_left = area.left() + (area.width() - across * scale) / 2
        tiles_top = area.top() + (area.height() - down * scale) / 2

        return QRectF(
            tiles_left - left * scale,
            tiles_top - top * scale * self._aspect,
            scale,
            scale * self._aspect,
        )

    def _box_rect(self, box: MapBox) -> QRectF:
        area = self._window
        x, y, w, h = box.rect
        return QRectF(
            area.left() + x * area.width(),
            area.top() + y * area.height(),
            w * area.width(),
            h * area.height(),
        ).adjusted(1.5, 1.5, -1.5, -1.5)

    def _boxes_under(self, pos: QPointF) -> list[MapBox]:
        """Top first."""

        if not self._area.contains(pos):
            return []

        area = self._window
        point = (
            (pos.x() - area.left()) / area.width(),
            (pos.y() - area.top()) / area.height(),
        )
        return boxes_at(self._boxes, point)

    def _box_at(self, pos: QPointF) -> MapBox | None:
        under = self._boxes_under(pos)
        if not under:
            return None

        # the same spot again: the one under the one picked there last
        last = self._last_click
        if last is not None and (pos - last[0]).manhattanLength() <= SAME_SPOT_PX:
            ids = [box.video_id for box in under]
            if last[1] in ids:
                return under[(ids.index(last[1]) + 1) % len(under)]

        return under[0]

    def _top_box_at(self, pos: QPointF) -> MapBox | None:
        under = self._boxes_under(pos)
        return under[0] if under else None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        pos = event.position()
        box = self._box_at(pos)

        if box is None:
            self._last_click = None
            return

        self._last_click = (pos, box.video_id)

        is_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self.clicked.emit(box.video_id, is_shift)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        box = self._top_box_at(event.position())
        self._point(box)

    def leaveEvent(self, event: QEvent) -> None:
        self._point(None)
        super().leaveEvent(event)

    def hidden(self) -> list[tuple[object, str]]:
        """The tiles wholly under others, by their numbers: each video's id
        and its number and name."""

        under = sorted(
            (box for box in self._boxes if box.is_under), key=lambda box: box.number
        )
        return [(box.video_id, self._label(box)) for box in under]

    def is_picked(self, video_id: object) -> bool:
        return video_id in self._picked

    def point_hidden(self, video_id: object) -> None:
        """A tile under others pointed at, where they are listed: outlined
        on the map; None for none."""

        if video_id != self._pointed_hidden:
            self._pointed_hidden = video_id
            self.update()

    def _label(self, box: MapBox) -> str:
        name = self._names.get(box.video_id, "")
        return f"{box.number} · {name}" if name else str(box.number)

    def _point(self, box: MapBox | None) -> None:
        video_id = None if box is None else box.video_id

        if video_id == self._pointed:
            return

        self._pointed = video_id

        self.setToolTip("" if box is None else self._label(box))

        self.update()
        self.pointed.emit(video_id)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        colors = self._colors()

        for box in self._boxes:
            if not box.is_under:
                self._paint_box(painter, box, self._box_rect(box), colors)

        # those under others, picked or pointed at: over the rest
        for box in self._boxes:
            if box.is_under and (
                box.video_id in self._picked or box.video_id == self._pointed_hidden
            ):
                self._paint_outline(painter, box, colors)

    def _paint_outline(
        self, painter: QPainter, box: MapBox, colors: dict[str, QColor]
    ) -> None:
        rect = self._box_rect(box)

        pen = QPen(colors["text"])
        pen.setWidthF(1.5)
        pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 2, 2)

        # on a patch of its own, over the number of the tile over it
        self._paint_number(painter, box, rect, colors["text"], colors["base"])

    def _colors(self) -> dict[str, QColor]:
        text = theme_color(self, "text")
        edge = QColor(text)
        edge.setAlphaF(0.45)
        return {
            "base": theme_color(self, "base"),
            "highlight": theme_color(self, "highlight"),
            "text": text,
            "text_secondary": secondary_text_color(),
            "edge": edge,
        }

    def _paint_box(
        self, painter: QPainter, box: MapBox, rect: QRectF, colors: dict[str, QColor]
    ) -> None:
        is_picked = box.video_id in self._picked
        is_pointed = box.video_id == self._pointed

        if is_picked:
            fill, border, number = (
                colors["text_secondary"],
                colors["text"],
                colors["base"],
            )
        elif is_pointed:
            fill, border, number = colors["highlight"], colors["text"], colors["text"]
        else:
            fill, border, number = (
                colors["base"],
                colors["edge"],
                colors["text_secondary"],
            )

        painter.setOpacity(
            DIM_OPACITY if box.is_dim and not (is_picked or is_pointed) else 1
        )

        state = self._states.get(box.video_id)

        pen = QPen(border)
        pen.setWidthF(2 if box.is_shown else 1)
        if state == LOADING:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 2, 2)

        if state == FAILED:
            hatch = QColor(colors["base"] if is_picked else colors["edge"])
            if is_picked:
                hatch.setAlphaF(0.5)
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(hatch, Qt.BrushStyle.BDiagPattern))
            painter.drawRoundedRect(rect, 2, 2)
            painter.restore()

        self._paint_number(painter, box, rect, number)

        painter.setOpacity(1)

    def _paint_number(
        self,
        painter: QPainter,
        box: MapBox,
        rect: QRectF,
        color: QColor,
        patch: QColor | None = None,
    ) -> None:
        """In the middle of its box, a dot where there is no room; on a
        patch of that colour, if any."""

        if min(rect.width(), rect.height()) < NUMBER_MIN_PX:
            if patch is None:
                painter.setPen(color)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "·")
            return

        number = str(box.number)

        if patch is not None:
            around = QRectF(self.fontMetrics().boundingRect(number))
            around = around.adjusted(-3, -1, 3, 1)
            around.moveCenter(rect.center())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(patch)
            painter.drawRoundedRect(around, 2, 2)

        painter.setPen(color)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, number)
