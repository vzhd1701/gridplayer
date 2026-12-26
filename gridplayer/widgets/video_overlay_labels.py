"""The overlay's texts: the title, the time and the like."""

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPaintEvent, QPen

from gridplayer.widgets.video_overlay_base import OverlayWidget


class OverlayLabel(OverlayWidget):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._label = ""
        # said in its place for a moment, see set_notice
        self._notice = ""

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        label = self.printable_label(self.width(), painter.font())

        self.paint_box(painter)
        painter.setPen(self.text_color)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, label)

    def printable_label(self, width: int, font: QFont) -> str:
        label = self._notice or self.label

        max_width = width - self.padding * 2
        metrics = QFontMetrics(font)

        size = metrics.size(0, label)
        if size.width() > max_width:
            size.setWidth(max_width)
            label = metrics.elidedText(label, Qt.TextElideMode.ElideMiddle, max_width)

        return label

    @property
    def label(self) -> str:
        return self._label

    @label.setter
    def label(self, label_txt: str) -> None:
        self._label = label_txt
        self.update()

    @property
    def notice(self) -> str:
        return self._notice

    def set_notice(self, notice: str) -> None:
        """A notice said in its place, where the cell has no room for one
        of its own: nothing, for its label again."""

        if notice != self._notice:
            self._notice = notice
            self.update()


class OverlayShortLabel(OverlayWidget):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._text = ""
        self._is_visuals_updated = False

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        if not self._is_visuals_updated:
            self.update_visuals()

        self.paint_box(painter)
        painter.setPen(self.text_color)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)

    def update_visuals(self) -> None:
        padding = 10

        metrics = QFontMetrics(self.font())
        size = metrics.size(0, self._text)

        self.setMinimumWidth(size.width() + padding)

        self._is_visuals_updated = True

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, text: str) -> None:
        first_update = self._text == ""

        self._text = text

        self._is_visuals_updated = False

        if first_update:
            self.update_visuals()

        self.update()


class OverlayListWindowTag(OverlayShortLabel):
    """Under the title of the cell the List window is open on, while it is:
    the colours the other way round, for the cell the window plays in to be
    found among the others, and rimmed in the overlay's colour, for the box
    to show over a dark picture as well as a light one."""

    rim_width = 1.5

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._is_visuals_updated:
            self.update_visuals()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        fill = QColor(self.text_color)

        if not self._is_on_chrome:
            fill.setAlphaF(self._fill_alpha)

        # the others' fill, for its rim and its text
        rim = QColor(self.fill_color)
        rim.setAlpha(255)

        self.paint_box(painter, fill=fill)

        pen = QPen(rim)
        pen.setWidthF(self.rim_width)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.box_path(inset=self.rim_width / 2))

        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
