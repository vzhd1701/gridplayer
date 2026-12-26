"""The spinner in the middle of a cell whose video is waiting: for more of a
stream, or for a seek to land (see BufferingControl). A white arc going round
on a small dark disc, seen on snow as on a night scene; no cover over the
rest of the picture. Shown with the overlay's controls out of sight too, as
the line and the marks are."""

from typing import Any

from PyQt6.QtCore import QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QHideEvent, QPainter, QPaintEvent, QPen, QShowEvent
from PyQt6.QtWidgets import QWidget

from gridplayer.widgets.video_overlay_hints import DISC_OPACITY

# the disc's width, of the cell's shorter side, and within these
SPINNER_SHARE = 0.22
SPINNER_MIN_PX = 26
SPINNER_MAX_PX = 48

# the arc's ring, of the disc's width
RING_SHARE = 0.6

# a turn in 0.9 s, a step at 20 frames a second: over a hardware video each
# step sends the overlay's window again, its spinner's part of it
TURN_MS = 900
STEP_MS = 50

# the arc going round, of the ring's 360 degrees
ARC_DEGREES = 100


class OverlaySpinner(QWidget):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._angle = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(STEP_MS)
        self._timer.timeout.connect(self._step)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def spinner_rect(self) -> QRect:
        side = round(min(self.width(), self.height()) * SPINNER_SHARE)
        side = min(max(side, SPINNER_MIN_PX), SPINNER_MAX_PX)

        rect = QRect(0, 0, side, side)
        rect.moveCenter(self.rect().center())
        return rect

    def _step(self) -> None:
        self._angle = (self._angle + 360 * STEP_MS / TURN_MS) % 360

        self.update(self.spinner_rect())

    def paintEvent(self, event: QPaintEvent) -> None:
        disc = QRectF(self.spinner_rect())
        width = max(2.0, disc.width() / 14)

        ring = QRectF(0, 0, disc.width() * RING_SHARE, disc.height() * RING_SHARE)
        ring.moveCenter(disc.center())

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        fill = QColor(0, 0, 0)
        fill.setAlphaF(DISC_OPACITY)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawEllipse(disc)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = QPen(QColor(255, 255, 255), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        # Qt's angles go anticlockwise in 16ths of a degree
        start = round(-self._angle * 16)
        painter.drawArc(ring, start, -ARC_DEGREES * 16)
