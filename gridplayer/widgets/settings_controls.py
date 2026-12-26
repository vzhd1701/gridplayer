"""The settings pages' own controls: a switch for what is on or off, a
row of buttons for a choice short enough to show all of it, and buttons
that stay pressed for some of a few."""

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QEnterEvent,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPalette,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

if TYPE_CHECKING:
    _Card = QWidget
else:
    # put before the card's own class in the bases: a plain one as the app runs
    _Card = object

# the round corners of a card of settings, and of a list or a table's box
CARD_RADIUS = 6

# a button that is only an icon, as small as the icon lets it be
ICON_BUTTON_SIZE = QSize(24, 24)
# an icon beside a note
NOTE_ICON_PX = 16
# between a list's box and the list in it, for its square corners to be
# clear of the round ones
BOX_PADDING = 3

# how much lighter than a card a field on it is, in the dark theme
FIELD_LIGHTER = 128

SWITCH_SIZE = QSize(36, 20)
SWITCH_KNOB_MARGIN = 3
# room around the track for the ring that shows the keyboard is on it
FOCUS_MARGIN = 2

# how the switch and the buttons look while greyed out
DISABLED_OPACITY = 0.4

SEGMENT_PADDING = 10
SEGMENTS_HEIGHT = 24
SEGMENTS_RADIUS = 4
# a segment's icon, in place of its text
SEGMENT_ICON = 16

# between the buttons of ToggleChips, and between their lines
CHIPS_SPACING = 6


# the theme's colours, by the names gridplayer.params.theme gives them,
# as it put them in the palette
_ROLES = {
    "text": QPalette.ColorRole.Text,
    "base": QPalette.ColorRole.Base,
    "window": QPalette.ColorRole.Window,
    "button": QPalette.ColorRole.Button,
    "highlight": QPalette.ColorRole.Highlight,
}


def theme_color(widget: QWidget, name: str) -> QColor:
    """Read off the palette at each paint, as the theme put it there, rather
    than worked out from the settings and the system again: the two can
    differ until the theme is applied.

    Always the active colours: a greyed-out control fades as a whole.
    """

    return widget.palette().color(QPalette.ColorGroup.Active, _ROLES[name])


def has_keyboard_focus(widget: QWidget) -> bool:
    """Whether a control shows its focus ring: it has the focus, and the
    keyboard gave it (Tab, or a label's shortcut), not a click, code or the
    window opening. Qt keeps how the focus last moved on the window."""

    return widget.hasFocus() and widget.window().testAttribute(
        Qt.WidgetAttribute.WA_KeyboardFocusChange
    )


def is_dark(widget: QWidget) -> bool:
    return theme_color(widget, "base").lightness() < 128


def field_color(widget: QWidget) -> QColor:
    """What a field on a card is filled with: the card's colour, a shade
    lighter in the dark theme (fit_fields)."""

    fill = theme_color(widget, "base")
    if is_dark(widget):
        fill = fill.lighter(FIELD_LIGHTER)
    return fill


def tinted(widget: QWidget, icon: QIcon, size: int, color: QColor) -> QPixmap:
    """An icon all in one colour, as text beside it would be, sharp on the
    widget's screen."""

    ratio = widget.devicePixelRatioF()
    side = round(size * ratio)
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    painter.drawPixmap(pixmap.rect(), icon.pixmap(QSize(side, side)))
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), color)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


class Icon(QWidget):
    """An icon of the theme, drawn as the theme is now, light or dark."""

    def __init__(self, name: str, size: int) -> None:
        super().__init__()
        self._icon = QIcon.fromTheme(name)
        self.setFixedSize(size, size)

    def set_icon(self, name: str) -> None:
        self._icon = QIcon.fromTheme(name)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        self._icon.paint(QPainter(self), self.rect())


def icon_button(icon: str, tooltip: str = "") -> QPushButton:
    """An icon alone, with what it does in its tooltip and its accessible
    name, which stays when the tooltip says why it's greyed out. Not the
    dialog's default once clicked: Enter is still OK."""

    button = QPushButton(QIcon.fromTheme(icon), "")
    button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setFixedSize(ICON_BUTTON_SIZE)
    button.setAutoDefault(False)
    return button


def paint_card(widget: QWidget) -> QPainter:
    """The widget as a card: round corners, on the base colour. The painter,
    for what else goes on it."""

    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(theme_color(widget, "highlight"))
    painter.setBrush(theme_color(widget, "base"))
    painter.drawRoundedRect(
        QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
        CARD_RADIUS,
        CARD_RADIUS,
    )
    return painter


def fit_fields(card: QWidget) -> None:
    """The fields on a card a shade lighter than it in the dark theme,
    where they are filled with the card's own colour and their edge is
    barely darker than it. Again on each change of theme."""

    fill = field_color(card)

    for field in card.findChildren((QLineEdit, QAbstractSpinBox)):
        palette = field.palette()
        palette.setColor(QPalette.ColorRole.Base, fill)
        field.setPalette(palette)


class FittedFields(_Card):
    """For a card (a QWidget) whose fields fit_fields fills: again on each
    change of theme, and once more after it. The theme sets its style sheet
    after its palette, and the style sheet puts back the palette a field had
    as it was last polished: the old theme's fill."""

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.PaletteChange:
            fit_fields(self)
            QTimer.singleShot(0, self._fit_fields)
        super().changeEvent(event)

    def _fit_fields(self) -> None:
        fit_fields(self)


class RoundedBox(QWidget):
    """A list or a table in a box with round corners, as a card of settings
    has, in place of its own square frame."""

    def __init__(self, view: QFrame) -> None:
        super().__init__()

        view.setFrameShape(QFrame.Shape.NoFrame)
        self.setSizePolicy(view.sizePolicy())
        # by name in the theme's style sheet, which gives a table's header
        # no edges of its own, only a line under it
        self.setObjectName("rounded_box")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(BOX_PADDING, BOX_PADDING, BOX_PADDING, BOX_PADDING)
        lay.addWidget(view)

    def paintEvent(self, event: QPaintEvent) -> None:
        paint_card(self)


class Switch(QCheckBox):
    """A checkbox drawn as a switch: dark when on, light grey when off.

    Its label is a ToggleLabel of its own, to the left of the row.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # by the keyboard, not by a click, so the ring shows only for keys
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return SWITCH_SIZE + QSize(2 * FOCUS_MARGIN, 2 * FOCUS_MARGIN)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        if not self.isEnabled():
            painter.setOpacity(DISABLED_OPACITY)

        track = QRectF(
            (self.width() - SWITCH_SIZE.width()) / 2,
            (self.height() - SWITCH_SIZE.height()) / 2,
            SWITCH_SIZE.width(),
            SWITCH_SIZE.height(),
        )
        radius = track.height() / 2

        if self.hasFocus():
            painter.setPen(theme_color(self, "text"))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            ring = track.adjusted(-1.5, -1.5, 1.5, 1.5)
            painter.drawRoundedRect(ring, radius + 1.5, radius + 1.5)

        is_on = self.isChecked()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme_color(self, "text" if is_on else "highlight"))
        painter.drawRoundedRect(track, radius, radius)

        knob = track.height() - 2 * SWITCH_KNOB_MARGIN
        if is_on:
            left = track.right() - SWITCH_KNOB_MARGIN - knob
            fill = "base"
        else:
            left = track.left() + SWITCH_KNOB_MARGIN
            # light on the grey either way: dark on dark would be lost
            fill = "text" if is_dark(self) else "base"
        painter.setBrush(theme_color(self, fill))
        painter.drawEllipse(QRectF(left, track.top() + SWITCH_KNOB_MARGIN, knob, knob))


class ToggleLabel(QLabel):
    """A switch's label: clicking it flips the switch, as a checkbox's own
    text would."""

    def __init__(self, text: str, switch: Switch) -> None:
        super().__init__(text)
        self._switch = switch

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.pos())
            and self._switch.isEnabled()
        ):
            self._switch.click()
        super().mouseReleaseEvent(event)


class FlowLayout(QLayout):
    """Left to right, onto the next line where the line is full."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 0) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item: QLayoutItem | None) -> None:
        if item is not None:
            self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._lay_out(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._lay_out(rect, move=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _lay_out(self, rect: QRect, move: bool) -> int:
        x, y, line_height = rect.x(), rect.y(), 0

        for item in self._items:
            # a hidden one takes no room, nor the spacing after it
            if item.isEmpty():
                continue
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_height > 0:
                x = rect.x()
                y += line_height + self._spacing
                line_height = 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line_height = max(line_height, hint.height())

        return y + line_height - rect.y()


class ToggleBox(QAbstractButton):
    """A name in a box, filled while it is on, as the part of a
    SegmentedChoice picked is."""

    padding = SEGMENT_PADDING
    box_height = SEGMENTS_HEIGHT
    # None for round ends, a pill
    radius: float | None = SEGMENTS_RADIUS
    # the box while off
    off_color = "button"
    # an icon before the name, in the name's colour
    icon_size = 12
    icon_gap = 5

    def __init__(self, text: str, icon: QIcon | None = None) -> None:
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self._icon = icon

    def _icon_width(self) -> int:
        return 0 if self._icon is None else self.icon_size + self.icon_gap

    def sizeHint(self) -> QSize:
        width = self.fontMetrics().horizontalAdvance(self.text())
        # a little less room before an icon than after the name: the icon's
        # own edge is blank
        padding = 2 * self.padding - (3 if self._icon is not None else 0)
        return QSize(width + self._icon_width() + padding, self.box_height)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        is_enabled = self.isEnabled()
        if not is_enabled:
            painter.setOpacity(DISABLED_OPACITY)

        is_on = self.isChecked()
        if is_on:
            painter.setPen(theme_color(self, "text"))
            painter.setBrush(theme_color(self, "text"))
        else:
            is_hovered = self.underMouse() and is_enabled
            painter.setPen(theme_color(self, "highlight"))
            painter.setBrush(
                theme_color(self, "highlight" if is_hovered else self.off_color)
            )
        if self.hasFocus():
            painter.setPen(theme_color(self, "text"))

        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = box.height() / 2 if self.radius is None else self.radius
        painter.drawRoundedRect(box, radius, radius)

        color = theme_color(self, "base" if is_on else "text")
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        left = (self.width() - text_width - self._icon_width()) / 2

        if self._icon is not None:
            top = (self.height() - self.icon_size) / 2
            painter.drawPixmap(
                QPointF(left, top), tinted(self, self._icon, self.icon_size, color)
            )
            left += self._icon_width()

        painter.setPen(color)
        painter.drawText(
            QRectF(left, 0, text_width + 1, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )

    def enterEvent(self, event: QEnterEvent) -> None:
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.update()
        super().leaveEvent(event)


class ToggleChips(QWidget):
    """Some of a few short items, each a button that stays pressed while it
    is on, onto the next line where the line is full."""

    changed = pyqtSignal()

    def __init__(
        self,
        parent: QWidget | None = None,
        chip_class: Callable[[str], ToggleBox] | None = None,
        spacing: int = CHIPS_SPACING,
    ) -> None:
        super().__init__(parent)

        # each chip, by its value
        self.chips: dict[Any, ToggleBox] = {}
        self._chip_class = ToggleBox if chip_class is None else chip_class
        self._flow = FlowLayout(self, spacing)

    def set_choices(self, choices: Mapping[Any, str]) -> None:
        """value -> text"""

        for value, text in choices.items():
            chip = self._chip_class(text)
            chip.toggled.connect(lambda *_: self.changed.emit())
            self.chips[value] = chip
            self._flow.addWidget(chip)

    def set_picked(self, picked: frozenset) -> None:
        for value, chip in self.chips.items():
            chip.blockSignals(True)
            chip.setChecked(value in picked)
            chip.blockSignals(False)

    def picked(self) -> frozenset:
        return frozenset(v for v, chip in self.chips.items() if chip.isChecked())


class SegmentedChoice(QWidget):
    """A choice of a few short items, side by side as one row of buttons:
    each its text, or its icon, the text then the tip over it.

    Answers what a settings form asks of a QComboBox, so the two can stand
    in for each other.
    """

    currentIndexChanged = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._items: list[tuple[str, Any]] = []
        self._icons: list[QIcon | None] = []
        self._current = -1
        self._hovered = -1

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    # what a combo answers

    def addItem(
        self, text: str, data: object = None, icon: QIcon | None = None
    ) -> None:
        self._items.append((text, data))
        self._icons.append(icon)
        if self._current < 0:
            self._current = 0
            self.currentIndexChanged.emit(0)
        self.updateGeometry()
        self.update()

    def clear(self) -> None:
        self._items = []
        self._icons = []
        self._current = -1
        self.updateGeometry()
        self.update()

    def count(self) -> int:
        return len(self._items)

    def itemText(self, index: int) -> str:
        return self._items[index][0]

    def itemData(self, index: int) -> Any:
        return self._items[index][1]

    def findData(self, data: object) -> int:
        for index, (_, item_data) in enumerate(self._items):
            if item_data == data:
                return index
        return -1

    def currentIndex(self) -> int:
        return self._current

    def currentData(self) -> Any:
        return self._items[self._current][1] if self._current >= 0 else None

    def currentText(self) -> str:
        return self._items[self._current][0] if self._current >= 0 else ""

    def setCurrentIndex(self, index: int) -> None:
        if not -1 <= index < len(self._items) or index == self._current:
            return
        self._current = index
        self.update()
        self.currentIndexChanged.emit(index)

    # drawn

    def _widths(self) -> list[int]:
        metrics = self.fontMetrics()
        return [
            (SEGMENT_ICON if icon is not None else metrics.horizontalAdvance(text))
            + 2 * SEGMENT_PADDING
            for (text, _), icon in zip(self._items, self._icons, strict=True)
        ]

    def _segments(self) -> list[QRectF]:
        segments, left = [], 0.5
        for width in self._widths():
            segments.append(QRectF(left, 0.5, width, self.height() - 1))
            left += width
        return segments

    def sizeHint(self) -> QSize:
        return QSize(sum(self._widths()) + 1, SEGMENTS_HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _segment_at(self, pos: QPoint) -> int:
        for index, segment in enumerate(self._segments()):
            if segment.left() <= pos.x() < segment.right():
                return index
        return -1

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        is_enabled = self.isEnabled()
        if not is_enabled:
            painter.setOpacity(DISABLED_OPACITY)

        segments = self._segments()
        if not segments:
            return

        outline = QRectF(segments[0].topLeft(), segments[-1].bottomRight())
        shape = QPainterPath()
        shape.addRoundedRect(outline, SEGMENTS_RADIUS, SEGMENTS_RADIUS)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme_color(self, "button"))
        painter.drawPath(shape)

        painter.save()
        painter.setClipPath(shape)
        for index, segment in enumerate(segments):
            if index == self._current:
                painter.fillRect(segment, theme_color(self, "text"))
            elif index == self._hovered and is_enabled:
                painter.fillRect(segment, theme_color(self, "highlight"))
        painter.restore()

        painter.setPen(theme_color(self, "highlight"))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(shape)
        for segment in segments[1:]:
            painter.drawLine(segment.topLeft(), segment.bottomLeft())

        if self.hasFocus():
            painter.setPen(theme_color(self, "text"))
            painter.drawRoundedRect(
                outline.adjusted(1, 1, -1, -1), SEGMENTS_RADIUS, SEGMENTS_RADIUS
            )

        for index, (segment, (text, _), icon) in enumerate(
            zip(segments, self._items, self._icons, strict=True)
        ):
            is_current = index == self._current
            color = theme_color(self, "base" if is_current else "text")
            if icon is not None:
                place = QRectF(0, 0, SEGMENT_ICON, SEGMENT_ICON)
                place.moveCenter(segment.center())
                painter.drawPixmap(
                    place.topLeft(), tinted(self, icon, SEGMENT_ICON, color)
                )
                continue
            painter.setPen(color)
            painter.drawText(segment, Qt.AlignmentFlag.AlignCenter, text)

    # picked

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._segment_at(event.pos())
            if index >= 0:
                self.setCurrentIndex(index)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        hovered = self._segment_at(event.pos())
        if hovered != self._hovered:
            self._hovered = hovered
            if hovered >= 0 and self._icons[hovered] is not None:
                # an icon's text, the tip over it
                self.setToolTip(self._items[hovered][0])
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self._hovered = -1
        self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        steps: dict[int, int] = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}
        if event.key() in steps and self._items:
            index = self._current + steps[event.key()]
            self.setCurrentIndex(max(0, min(index, len(self._items) - 1)))
            return
        super().keyPressEvent(event)
