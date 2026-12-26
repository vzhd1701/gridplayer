from abc import ABC, abstractmethod
from typing import Any

from PyQt6.QtCore import QEvent, QPropertyAnimation, QRect, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPaintEvent,
)
from PyQt6.QtWidgets import QWIDGETSIZE_MAX

from gridplayer.utils.qt import QABC
from gridplayer.widgets.video_overlay_base import OverlayWidget, mixed_color
from gridplayer.widgets.video_overlay_icons import (
    DrawSign,
    draw_cell_size,
    draw_cross,
    draw_fill_space,
    draw_fit_video,
    draw_grow,
    draw_list,
    draw_lock,
    draw_next,
    draw_pause,
    draw_play,
    draw_previous,
    draw_shrink,
    draw_sliders,
    draw_spin_circle,
    draw_volume_off,
    draw_volume_on,
)


class OverlayButton(OverlayWidget, metaclass=QABC):
    clicked = pyqtSignal()

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setMouseTracking(True)

        self.setMinimumWidth(self.minimumHeight())
        self.setMaximumSize(self.minimumWidth(), self.minimumHeight())

        self._is_off = False
        # not to be had now: drawn dim, and a click does nothing
        self._is_available = True
        # what it opened is open: drawn as under the mouse
        self._is_down = False

    @abstractmethod
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...

    @abstractmethod
    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        color_bg, color_fg = self.colors()

        self.paint_box(painter, fill=color_bg)

        self.draw_icon(painter, color_fg, color_bg)

    def colors(self) -> tuple[QColor, QColor]:
        """Its box's fill and what is drawn on it, the other way round under
        the mouse; dim, where it is not to be had."""

        if not self._is_available:
            # solid, part the way to the fill: a see-through one would show
            # where the icon's lines cross
            text, fill = self.text_color, self.fill_color
            dim = mixed_color(text, fill, 0.6)
            dim.setAlphaF(text.alphaF())
            return fill, dim

        if self._is_down or self.is_under_pointer():
            return self.hover_fill_color, self.hover_text_color

        return self.fill_color, self.text_color

    def is_under_pointer(self) -> bool:
        # where the pointer is, not where Qt last saw it come in: a button
        # that moves with its cell, the pointer still, gets no leave
        return self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def draw_icon(self, painter: QPainter, color_fg: QColor, color_bg: QColor) -> None:
        if self._is_off:
            self.icon_off(self.rect(), painter, color_fg, color_bg)
        else:
            self.icon(self.rect(), painter, color_fg, color_bg)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()

        event.ignore()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.update()

        event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Consume to avoid parent event"""

        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
        else:
            event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._is_available:
            self.clicked.emit()

        event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Consume to avoid parent event"""
        self.mousePressEvent(event)

        event.accept()

    @property
    def is_off(self) -> bool:
        return self._is_off

    @is_off.setter
    def is_off(self, is_off: bool) -> None:
        self._is_off = is_off
        self.update()

    @property
    def is_down(self) -> bool:
        return self._is_down

    @is_down.setter
    def is_down(self, is_down: bool) -> None:
        if is_down != self._is_down:
            self._is_down = is_down
            self.update()

    @property
    def is_available(self) -> bool:
        return self._is_available

    @is_available.setter
    def is_available(self, is_available: bool) -> None:
        if is_available != self._is_available:
            self._is_available = is_available
            self.update()


class OverlayButtonDynamic(OverlayButton, ABC):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_in_progress = False
        self._icon_spin = 0

        self._animation = QPropertyAnimation(self, b"icon_spin")
        self._animation.setDuration(500)
        self._animation.setStartValue(0)
        self._animation.setEndValue(360)
        self._animation.setLoopCount(-1)

    @pyqtProperty(int)
    def icon_spin(self) -> int:
        return self._icon_spin

    @icon_spin.setter
    def icon_spin(self, icon_spin: int) -> None:
        self._icon_spin = icon_spin
        self.update()

    def draw_icon(self, painter: QPainter, color_fg: QColor, color_bg: QColor) -> None:
        if self._is_in_progress:
            draw_spin_circle(self.rect(), painter, color_fg, color_bg, self._icon_spin)
        else:
            super().draw_icon(painter, color_fg, color_bg)

    @property
    def is_in_progress(self) -> bool:
        return self._is_in_progress

    @is_in_progress.setter
    def is_in_progress(self, is_in_progress: bool) -> None:
        self._is_in_progress = is_in_progress

        if is_in_progress:
            self._animation.start()
        else:
            self._animation.stop()

        self.update()

    @OverlayButton.is_off.setter
    def is_off(self, is_off: bool) -> None:
        self.is_in_progress = False

        OverlayButton.is_off.fset(self, is_off)


class OverlayExitButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_cross(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayParametersButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_sliders(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayCellBiggerButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_grow(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayCellSmallerButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_shrink(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayCellSizeButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_cell_size(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayFillSpaceButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_fill_space(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayFitVideoButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_fit_video(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayLockTileButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_lock(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayPreviousButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_previous(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayNextButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_next(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayPlayPauseButton(OverlayButtonDynamic):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_play(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_pause(rect, painter, color_fg, color_bg)


class OverlayVolumeButton(OverlayButton):
    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_volume_on(rect, painter, color_fg, color_bg)

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None:
        return draw_volume_off(rect, painter, color_fg, color_bg)


class OverlayTextButton(OverlayButton):
    """A button that says what it does, where an icon alone would not: the
    actions of a stopped cell, one still loading, or failed.

    Its sign, where it has one, drawn as the icon buttons draw theirs, the
    same size in the same place: Play, then Stop while it loads, then the
    video's pause, one after the other where the others were."""

    margin = 7
    gap = 6

    # how far in the icon buttons' icons end, from their right edge
    sign_inset = 5

    def __init__(
        self, text: str = "", sign: DrawSign | None = None, **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)

        self._text = text
        self._sign = sign

        # as wide as what it says, where the others are square
        self.setMaximumWidth(QWIDGETSIZE_MAX)
        self._fit()

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, text: str) -> None:
        self._text = text

        self._fit()
        self.update()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.FontChange:
            self._fit()

        super().changeEvent(event)

    def _sign_rect(self) -> QRect:
        side = self.minimumHeight()

        return QRect(0, 0, side, side)

    def _text_left(self) -> int:
        if self._sign is None:
            return self.margin

        return self.minimumHeight() - self.sign_inset + self.gap

    def _fit(self) -> None:
        text_width = QFontMetrics(self.font()).horizontalAdvance(self._text)

        self.setFixedWidth(self._text_left() + text_width + self.margin)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)

        color_bg, color_fg = self.colors()

        self.paint_box(painter, fill=color_bg)

        if self._sign is not None:
            painter.save()
            self._sign(self._sign_rect(), painter, color_fg, color_bg)
            painter.restore()

        painter.setPen(color_fg)
        painter.drawText(
            self.rect().adjusted(self._text_left(), 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )

    def icon(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...

    def icon_off(
        self, rect: QRect, painter: QPainter, color_fg: QColor, color_bg: QColor
    ) -> None: ...


class OverlayListPlaceButton(OverlayTextButton):
    """Which item of its list a cell plays, "3/12", after the list's sign:
    clicked, the List window on the list.

    The number in the labels' contrast, to be read as theirs is; the sign
    in the buttons', for it to be seen as one of them.
    """

    # around the sign and the number, and between them
    margin = 6
    gap = 5

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(sign=draw_list, **kwargs)

    def _sign_rect(self) -> QRect:
        # as tall as the other buttons' icons are, a little wider
        height = self.minimumHeight() - 10
        width = round(height * 1.2)

        return QRect(self.margin, (self.minimumHeight() - height) // 2, width, height)

    def _text_left(self) -> int:
        return self._sign_rect().right() + 1 + self.gap

    def _fit(self) -> None:
        # the sign alone while the list is still being read
        if not self._text:
            self.setFixedWidth(self.margin + self._sign_rect().width() + self.margin)
            return

        super()._fit()
