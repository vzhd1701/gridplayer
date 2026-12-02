"""Tabs for a window's pages in two levels: a row of names with icons, the
one shown underlined, over a row of pills for the pages within it, as the
links to a settings page's sections look (section_links.py)."""

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QIcon, QPainter
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QHBoxLayout,
    QSizePolicy,
    QWidget,
)

from gridplayer.params.theme import secondary_text_color
from gridplayer.widgets.section_links import LINK_SPACING, Pill
from gridplayer.widgets.settings_controls import (
    DISABLED_OPACITY,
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

    def __init__(self, text: str, icon: QIcon):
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

    def sizeHint(self):
        # as wide as it is bold: the row doesn't move as the tab shown does
        text_width = QFontMetrics(self._font(True)).horizontalAdvance(self.text())
        return QSize(TAB_ICON + TAB_GAP + text_width + 2 * TAB_PADDING, TAB_HEIGHT)

    def paintEvent(self, event):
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

        if self.hasFocus():
            painter.setPen(theme_color(self, "text"))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 3.5, -0.5, -UNDERLINE - 1.5), 3, 3
            )

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class _Choice(QWidget):
    """One of some buttons on: the page shown."""

    current_changed = pyqtSignal(int)

    def __init__(self, spacing: int, parent=None):
        super().__init__(parent)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idToggled.connect(self._on_toggled)

        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(spacing)
        self._row.addStretch(1)

        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def _add(self, button: QAbstractButton) -> int:
        index = len(self._group.buttons())
        self._group.addButton(button, index)
        self._row.insertWidget(index, button)

        if index == 0:
            button.setChecked(True)

        return index

    @property
    def buttons(self) -> list[QAbstractButton]:
        return self._group.buttons()

    def count(self) -> int:
        return len(self._group.buttons())

    def current_index(self) -> int:
        return self._group.checkedId()

    def set_current_index(self, index: int):
        button = self._group.button(index)
        if button is not None:
            button.setChecked(True)

    def _on_toggled(self, index: int, is_checked: bool):
        if is_checked:
            self.current_changed.emit(index)


class UnderlineTabs(_Choice):
    """The tabs, over a line across the window."""

    def __init__(self, parent=None):
        super().__init__(TAB_SPACING, parent)

        self._row.setContentsMargins(TAB_PADDING, 0, TAB_PADDING, 0)

    def add_tab(self, text: str, icon: QIcon) -> int:
        return self._add(_Tab(text, icon))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(
            QRectF(0, self.height() - 1, self.width(), 1),
            theme_color(self, "highlight"),
        )


class PagePills(_Choice):
    """The pages within a tab, the one shown filled in."""

    def __init__(self, parent=None):
        super().__init__(LINK_SPACING, parent)

    def add_page(self, text: str, icon: QIcon) -> int:
        return self._add(Pill(text, icon))
