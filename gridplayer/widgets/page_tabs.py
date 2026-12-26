"""Tabs for a window's pages: a row of names with icons, the one shown
underlined."""

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QEnterEvent,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPaintEvent,
    QPen,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QHBoxLayout,
    QSizePolicy,
    QWidget,
)

from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.there import there
from gridplayer.widgets.settings_controls import (
    DISABLED_OPACITY,
    has_keyboard_focus,
    theme_color,
    tinted,
)

TAB_HEIGHT = 32
TAB_ICON = 16
# between a tab's icon and its name
TAB_GAP = 6
TAB_SPACING = 16
# a tab's ends, for its line to reach past its name
TAB_PADDING = 2
UNDERLINE = 2


class _Tab(QAbstractButton):
    """A tab's icon and name, bold and underlined while it is shown."""

    def __init__(self, text: str, icon: QIcon) -> None:
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._icon = icon

    def _font(self, is_bold: bool) -> QFont:
        font = QFont(self.font())
        font.setBold(is_bold)
        return font

    def sizeHint(self) -> QSize:
        # as wide as it is bold: the row doesn't move as the tab shown does
        text_width = QFontMetrics(self._font(True)).horizontalAdvance(self.text())
        return QSize(TAB_ICON + TAB_GAP + text_width + 2 * TAB_PADDING, TAB_HEIGHT)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if not self.isEnabled():
            painter.setOpacity(DISABLED_OPACITY)

        is_on = self.isChecked()
        is_lit = is_on or (self.underMouse() and self.isEnabled())
        color = theme_color(self, "text") if is_lit else secondary_text_color()

        top = (self.height() - TAB_ICON) / 2
        painter.drawPixmap(
            QPointF(TAB_PADDING, top), tinted(self, self._icon, TAB_ICON, color)
        )

        painter.setFont(self._font(is_on))
        painter.setPen(color)
        left = TAB_PADDING + TAB_ICON + TAB_GAP
        painter.drawText(
            QRectF(left, 0, self.width() - left, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )

        if is_on:
            painter.fillRect(
                QRectF(0, self.height() - UNDERLINE, self.width(), UNDERLINE), color
            )

        if has_keyboard_focus(self):
            ring = QColor(theme_color(self, "text"))
            ring.setAlphaF(0.4)
            painter.setPen(QPen(ring, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -UNDERLINE - 1.5), 3, 3
            )

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)


class UnderlineTabs(QWidget):
    """The tabs, over a line across the window, the one shown underlined."""

    # another tab shown: its index
    current_changed = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idToggled.connect(self._on_toggled)

        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(TAB_PADDING, 0, TAB_PADDING, 0)
        self._row.setSpacing(TAB_SPACING)
        self._row.addStretch(1)

        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def add_tab(self, text: str, icon: QIcon) -> int:
        index = len(self._group.buttons())
        tab = _Tab(text, icon)
        self._group.addButton(tab, index)
        self._row.insertWidget(index, tab)
        if index == 0:
            tab.setChecked(True)
        return index

    @property
    def buttons(self) -> list[QAbstractButton]:
        return self._group.buttons()

    def _on_toggled(self, index: int, is_on: bool) -> None:
        if is_on:
            self.current_changed.emit(index)

    def current_index(self) -> int:
        return self._group.checkedId()

    def set_current(self, index: int) -> None:
        there(self._group.button(index), "There is no such tab").setChecked(True)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(
            QRectF(0, self.height() - 1, self.width(), 1),
            theme_color(self, "highlight"),
        )
