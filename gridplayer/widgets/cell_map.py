"""The grid's map in the Video Parameters window: a box for each cell, where
the cell is, to pick the videos the window is for (see utils/cell_map.py).

A click picks that video alone; Shift-click adds one or takes it away.
Where tiles overlap, a click picks the top one, and another click there
the one under it. A tile wholly under others gets a box of its own below
the map. Pointing at a box names its video, and outlines its cell.
"""

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.cell_map import MapBox, boxes_at
from gridplayer.utils.qt import translate
from gridplayer.widgets.settings_controls import theme_color

MAP_WIDTH = 150
MAP_MIN_HEIGHT = 60
MAP_MAX_HEIGHT = 160

# the row of boxes under the map, for tiles wholly under others
CHIP_SIZE = QSize(22, 18)
CHIP_GAP = 4
CHIPS_TOP_GAP = 6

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

    def __init__(self, parent=None):
        super().__init__(parent)

        self._boxes: list[MapBox] = []
        self._aspect = 9 / 16
        self._names: dict = {}
        self._picked: set = set()

        self._pointed = None
        # the last click: where, and the box it picked
        self._last_click: tuple[QPointF, object] | None = None

        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(translate("Video Parameters", "Grid map"))

    def set_map(self, boxes: list[MapBox], aspect: float, names: dict, picked: set):
        """names: what each video is called, by its id. Told again and
        again while the window is open: painted only when it changed."""

        if (boxes, aspect, names, set(picked)) == (
            self._boxes,
            self._aspect,
            self._names,
            self._picked,
        ):
            return

        is_resized = aspect != self._aspect or self._has_chips() != any(
            box.is_under for box in boxes
        )

        self._boxes = boxes
        self._aspect = aspect
        self._names = names
        self._picked = set(picked)

        if is_resized:
            self.updateGeometry()

        self.update()

    def sizeHint(self) -> QSize:
        height = self._map_height()

        if self._has_chips():
            height += CHIPS_TOP_GAP + CHIP_SIZE.height()

        return QSize(MAP_WIDTH, height)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _map_height(self) -> int:
        height = round(MAP_WIDTH * self._aspect)
        return min(max(height, MAP_MIN_HEIGHT), MAP_MAX_HEIGHT)

    def _has_chips(self) -> bool:
        return any(box.is_under for box in self._boxes)

    def _map_rect(self) -> QRectF:
        return QRectF(0, 0, MAP_WIDTH, self._map_height())

    def _box_rect(self, box: MapBox) -> QRectF:
        area = self._map_rect()
        x, y, w, h = box.rect
        return QRectF(
            area.left() + x * area.width(),
            area.top() + y * area.height(),
            w * area.width(),
            h * area.height(),
        ).adjusted(1.5, 1.5, -1.5, -1.5)

    def _chips(self) -> list[tuple[MapBox, QRectF]]:
        top = self._map_height() + CHIPS_TOP_GAP
        left = self._chips_label_width()

        chips = []
        for box in (box for box in self._boxes if box.is_under):
            chips.append(
                (box, QRectF(left, top, CHIP_SIZE.width(), CHIP_SIZE.height()))
            )
            left += CHIP_SIZE.width() + CHIP_GAP

        return chips

    def _chips_label(self) -> str:
        #: under the grid's map, before the boxes of tiles hidden whole
        return translate("Video Parameters", "Under others:")

    def _chips_label_width(self) -> int:
        return self.fontMetrics().horizontalAdvance(self._chips_label()) + CHIP_GAP

    def _boxes_under(self, pos: QPointF) -> list[MapBox]:
        """Top first."""

        for box, rect in self._chips():
            if rect.contains(pos):
                return [box]

        area = self._map_rect()
        if not area.contains(pos):
            return []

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

    def mousePressEvent(self, event):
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

    def mouseMoveEvent(self, event):
        box = self._top_box_at(event.position())
        self._point(box)

    def leaveEvent(self, event):
        self._point(None)
        super().leaveEvent(event)

    def _point(self, box: MapBox | None):
        video_id = None if box is None else box.video_id

        if video_id == self._pointed:
            return

        self._pointed = video_id

        if box is None:
            self.setToolTip("")
        else:
            name = self._names.get(video_id, "")
            self.setToolTip(f"{box.number} · {name}" if name else str(box.number))

        self.update()
        self.pointed.emit(video_id)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        colors = self._colors()

        for box in self._boxes:
            if not box.is_under:
                self._paint_box(painter, box, self._box_rect(box), colors)

        chips = self._chips()
        if chips:
            painter.setOpacity(1)
            painter.setPen(colors["text_secondary"])
            label_rect = QRectF(
                0, chips[0][1].top(), self._chips_label_width(), CHIP_SIZE.height()
            )
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._chips_label(),
            )
            for box, rect in chips:
                self._paint_box(painter, box, rect, colors)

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

    def _paint_box(self, painter: QPainter, box: MapBox, rect: QRectF, colors):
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

        pen = QPen(border)
        pen.setWidthF(2 if box.is_shown else 1)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, 2, 2)

        painter.setPen(number)
        is_roomy = min(rect.width(), rect.height()) >= NUMBER_MIN_PX
        painter.drawText(
            rect, Qt.AlignmentFlag.AlignCenter, str(box.number) if is_roomy else "·"
        )

        painter.setOpacity(1)
