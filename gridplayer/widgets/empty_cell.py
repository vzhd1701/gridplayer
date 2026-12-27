from typing import Any

from PyQt6.QtCore import QEvent, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QFont,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QResizeEvent,
)
from PyQt6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from gridplayer.params.static import FONT_SIZE_BIG_INFO, INFO_LABEL_MIN_SIZE
from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.utils.theme.canvas import take_canvas_color
from gridplayer.widgets.cell_chrome import (
    TEXT_ALPHA,
    chrome_color,
    chrome_color_on_cell,
    dashed_frame,
    paint_dashed_outline,
)
from gridplayer.widgets.video_overlay_hints import OverlayDropIndicator

# the plus's bars, thicker in a larger cell, thicker than the frame's line
PLUS_BAR_SHARE = 96
PLUS_BAR_MIN = 2.0
PLUS_BAR_MAX = 6.0


class EmptyCell(QWidget):
    is_empty_cell = True
    # in the colour picked for behind the videos, see utils/theme/canvas.py
    is_on_canvas = True

    def __init__(self, message: str | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._message = message

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)

        self._drop_indicator = OverlayDropIndicator(parent=self)
        self._lay.addWidget(self._drop_indicator)

        self._message_label: QLabel | None = None

        if self._message:
            self._message_label = QLabel(
                self._message,
                parent=self.parentWidget(),
            )
            self._message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._message_label.setWordWrap(True)
            self._message_label.setMargin(20)
            font = QFont("Hack", FONT_SIZE_BIG_INFO, QFont.Weight.Bold)
            self._message_label.setFont(font)

            self._lay.addWidget(self._message_label)

        take_canvas_color(self)
        self._apply_colors()

    def set_drop_indicator(self, indicator: DropIndicator) -> None:
        self._drop_indicator.set_indicator(indicator)
        self._sync_message_label()
        if indicator != DropIndicator.NONE:
            self._drop_indicator.raise_()
        self.update()

    def _sync_message_label(self) -> None:
        if not self._message_label:
            return

        fits = (
            self.width() >= INFO_LABEL_MIN_SIZE[0]
            and self.height() >= INFO_LABEL_MIN_SIZE[1]
        )
        self._message_label.setVisible(
            fits and self._drop_indicator.indicator == DropIndicator.NONE
        )

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._update_label_margins()
        self._sync_message_label()

    def _update_label_margins(self) -> None:
        if not self._message_label:
            return
        rect, stroke, _ = dashed_frame(self)
        inset = stroke * 5
        pad = round(rect.left() + inset)
        self._lay.setContentsMargins(pad, pad, pad, pad)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._apply_colors()

    def _apply_colors(self) -> None:
        self._drop_indicator.set_colors(
            chrome_color_on_cell(self),
            self.palette().color(self.backgroundRole()),
        )

        if self._message_label:
            color = chrome_color(self, TEXT_ALPHA)
            self._message_label.setStyleSheet(
                f"color: rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()});"
            )

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        painter = QPainter(self)
        paint_dashed_outline(self, painter)

        if self._drop_indicator.isVisible():
            return

        if self._message:
            return

        rect, _, _ = dashed_frame(self)
        self._paint_plus(painter, rect)

    def _paint_plus(self, painter: QPainter, rect: QRectF) -> None:
        side = min(rect.width(), rect.height())
        plus = max(8.0, side / 4)
        bar = min(max(side / PLUS_BAR_SHARE, PLUS_BAR_MIN), PLUS_BAR_MAX)
        cx, cy = rect.center().x(), rect.center().y()
        cap = bar / 2

        horizontal = QPainterPath()
        horizontal.addRoundedRect(
            QRectF(cx - plus, cy - bar / 2, plus * 2, bar), cap, cap
        )
        vertical = QPainterPath()
        vertical.addRoundedRect(
            QRectF(cx - bar / 2, cy - plus, bar, plus * 2), cap, cap
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillPath(horizontal.united(vertical), chrome_color(self))
