"""The controls of the Video Parameters window, its Picture and View tabs
alike: a slider with a ring for each video picked, a box with a dash where
they differ, and the cards they are on."""

from contextlib import contextmanager

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QValidator
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QGridLayout,
    QLabel,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QWidget,
)

from gridplayer.models.video_picture import PICTURE_MAX, PICTURE_MIN
from gridplayer.params.theme import set_secondary
from gridplayer.widgets.settings_controls import fit_fields, paint_card, theme_color
from gridplayer.widgets.video_block_picture import signed

# no value to show: the videos picked have different ones
MIXED_TEXT = "—"

SLIDER_HEIGHT = 20
SLIDER_HANDLE = 6
SLIDER_RING = 5
SLIDER_PAGE = 10
SLIDER_WHEEL_STEP = 2

WINDOW_WIDTH = 400
CARD_PADDING = 12


@contextmanager
def laid_out_unseen(*widgets: QWidget):
    """The window painted only once it is laid out again, from these up.

    A part hidden leaves its card at its old height: the card's layout asks
    its page's only by an event, and the page's the window's, each after a
    paint. For a frame the card's rows spread over the space the part left.
    """

    window = widgets[0].window()
    if not window.updatesEnabled():
        yield
        return

    window.setUpdatesEnabled(False)
    try:
        yield
        for widget in widgets:
            _lay_out_up(widget)
    finally:
        window.setUpdatesEnabled(True)


def _lay_out_up(widget: QWidget):
    """Its layout and those it is in, the innermost first."""

    while widget is not None:
        if widget.layout() is not None:
            widget.layout().activate()
        if widget.isWindow():
            break
        widget = widget.parentWidget()


def show_only(shown: dict[QWidget, bool]):
    """These shown or hidden; the window laid out before it is painted, and
    left alone where none of them changes."""

    changed = {widget: on for widget, on in shown.items() if widget.isHidden() == on}
    if not changed:
        return

    with laid_out_unseen(*changed):
        for widget, on in changed.items():
            widget.setVisible(on)


class PictureSlider(QWidget):
    """A value from -100 to 100, 0 in the middle as it is: filled from the
    middle to it. Or an effect's amount, filled from the left. With several,
    a ring where each is and no fill. A double click puts it back to 0, or
    to the amount an effect starts with."""

    # moved by the viewer
    value_changed = pyqtSignal(int)

    def __init__(
        self,
        name: str,
        parent=None,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        default: int = 0,
    ):
        super().__init__(parent)

        self._minimum = minimum
        self._maximum = maximum
        self._default = default
        # where the fill starts from
        self._origin = 0 if minimum < 0 < maximum else minimum

        self._value = default
        self._values: tuple[int, ...] = ()
        self._is_pressed = False
        # a touchpad's small turns, added up to a wheel's notch
        self._wheel_turned = 0

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(name)

    @property
    def value(self) -> int:
        return self._value

    @property
    def is_mixed(self) -> bool:
        return len(set(self._values)) > 1

    def sizeHint(self) -> QSize:
        return QSize(160, SLIDER_HEIGHT)

    def set_range(self, minimum: int, maximum: int):
        """How far it goes, which may change: a picture's offset goes as far
        as its zoom lets it."""

        if (minimum, maximum) == (self._minimum, self._maximum):
            return

        self._minimum, self._maximum = minimum, maximum
        self._origin = 0 if minimum <= 0 <= maximum else minimum
        self.update()

    def set_values(self, values: list[int]):
        """Those of the videos picked; not while it is being moved."""

        if self._is_pressed or tuple(values) == self._values:
            return

        self._values = tuple(values)
        self._value = values[0] if values else self._default
        self.update()

    def _set_by_viewer(self, value: int):
        value = min(max(value, self._minimum), self._maximum)

        if value == self._value and not self.is_mixed:
            return

        self._value = value
        self._values = (value,)
        self.update()

        self.value_changed.emit(value)

    def _track(self) -> QRectF:
        margin = SLIDER_HANDLE + 1
        return QRectF(margin, 0, self.width() - 2 * margin, self.height())

    def _x_of(self, value: int) -> float:
        track = self._track()
        span = self._maximum - self._minimum
        share = (value - self._minimum) / span if span else 0.5
        return track.left() + share * track.width()

    def _value_at(self, x: float) -> int:
        track = self._track()
        share = (x - track.left()) / track.width() if track.width() > 0 else 0.5
        return round(self._minimum + share * (self._maximum - self._minimum))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return

        self._is_pressed = True
        self._set_by_viewer(self._value_at(event.position().x()))

    def mouseMoveEvent(self, event):
        if self._is_pressed:
            self._set_by_viewer(self._value_at(event.position().x()))

    def mouseReleaseEvent(self, event):
        self._is_pressed = False

    def mouseDoubleClickEvent(self, event):
        self._set_by_viewer(self._default)

    def wheelEvent(self, event):
        self._wheel_turned += event.angleDelta().y()
        steps = int(self._wheel_turned / 120)
        self._wheel_turned -= steps * 120
        if steps:
            self._set_by_viewer(self._value + steps * SLIDER_WHEEL_STEP)
        event.accept()

    def keyPressEvent(self, event):
        steps = {
            Qt.Key.Key_Left: -1,
            Qt.Key.Key_Down: -1,
            Qt.Key.Key_Right: 1,
            Qt.Key.Key_Up: 1,
            Qt.Key.Key_PageDown: -SLIDER_PAGE,
            Qt.Key.Key_PageUp: SLIDER_PAGE,
        }
        key = Qt.Key(event.key())

        if key in steps:
            self._set_by_viewer(self._value + steps[key])
        elif key == Qt.Key.Key_Home:
            self._set_by_viewer(self._minimum)
        elif key == Qt.Key.Key_End:
            self._set_by_viewer(self._maximum)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        text = theme_color(self, "text")
        faint = QColor(text)
        faint.setAlphaF(0.3 if self.isEnabled() else 0.15)
        mid_line = QColor(text)
        mid_line.setAlphaF(0.55 if self.isEnabled() else 0.25)
        strong = QColor(text)
        if not self.isEnabled():
            strong.setAlphaF(0.35)

        track = self._track()
        y = track.center().y()
        middle = self._x_of(self._origin)

        painter.setPen(QPen(faint, 2))
        painter.drawLine(QPointF(track.left(), y), QPointF(track.right(), y))

        if self._origin > self._minimum:
            painter.setPen(QPen(mid_line, 1))
            painter.drawLine(QPointF(middle, y - 5), QPointF(middle, y + 5))

        if self.is_mixed:
            painter.setPen(QPen(strong, 1.5))
            painter.setBrush(theme_color(self, "base"))
            for value in sorted(set(self._values)):
                painter.drawEllipse(
                    QPointF(self._x_of(value), y), SLIDER_RING, SLIDER_RING
                )
        else:
            x = self._x_of(self._value)
            painter.setPen(QPen(strong, 2))
            painter.drawLine(QPointF(middle, y), QPointF(x, y))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(strong)
            painter.drawEllipse(QPointF(x, y), SLIDER_HANDLE, SLIDER_HANDLE)

        if self.hasFocus():
            focus = QColor(text)
            focus.setAlphaF(0.4)
            painter.setPen(QPen(focus, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3
            )


class PictureValueBox(QSpinBox):
    """The value as a number, signed; a dash where the videos picked have
    different ones. Typed, it is taken on Enter. A unit after it, "%", is
    shown and may be typed or not."""

    def __init__(
        self,
        name: str,
        parent=None,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        unit: str = "",
        is_signed: bool | None = None,
    ):
        super().__init__(parent)

        self._is_mixed = False
        # which way from as it is, where there are two ways
        self._is_signed = minimum < 0 if is_signed is None else is_signed
        self._unit = unit

        self.setRange(minimum, maximum)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setFixedWidth(52)
        self.setAccessibleName(name)

        # first, before whoever is told of the value
        self.valueChanged.connect(self._took_value)
        self.editingFinished.connect(self._took_typed)

    def _took_value(self):
        self._is_mixed = False

    def _took_typed(self):
        """The first video's value typed over the dash: no change of the
        box's value, so none said. Said here, for them all to take it.

        Typed and taken, it follows the slider again (set_values)."""

        if self._is_mixed and self.lineEdit().text().strip() not in ("", MIXED_TEXT):
            self._is_mixed = False
            self.interpretText()
            self.lineEdit().setText(self.textFromValue(self.value()))
            self.valueChanged.emit(self.value())

        self.lineEdit().setModified(False)

    def _is_typing(self) -> bool:
        """Something typed in it waits for Enter."""

        return self.hasFocus() and self.lineEdit().isModified()

    def set_range(self, minimum: int, maximum: int):
        """How far it goes, as the videos picked let it: not while
        something typed in it waits for Enter."""

        if self._is_typing() or (minimum, maximum) == (
            self.minimum(),
            self.maximum(),
        ):
            return

        self.blockSignals(True)
        self.setRange(minimum, maximum)
        self.blockSignals(False)

    def set_values(self, values: list[int]):
        if self._is_typing():
            return

        self.blockSignals(True)
        self._is_mixed = len(set(values)) > 1
        self.setValue(values[0] if values else 0)
        text = self.textFromValue(self.value())
        if self.lineEdit().text() != text:
            self.lineEdit().setText(text)
        self.blockSignals(False)

    def textFromValue(self, value: int) -> str:
        if self._is_mixed:
            return MIXED_TEXT

        number = signed(value) if self._is_signed else str(value)
        return number + self._unit

    def valueFromText(self, text: str) -> int:
        text = text.strip().replace(MIXED_TEXT, "")
        if self._unit:
            text = text.replace(self._unit, "").strip()
        try:
            return int(text.lstrip("+")) if text else self.value()
        except ValueError:
            return self.value()

    def validate(self, text, pos):
        if text.strip() == MIXED_TEXT:
            return QValidator.State.Acceptable, text, pos

        number = text.replace("+", "")
        if self._unit:
            number = number.replace(self._unit, "")
        state, _text, _pos = super().validate(number, pos)
        return state, text, pos

    def stepBy(self, steps):
        self._is_mixed = False
        super().stepBy(steps)


class Card(QWidget):
    """A section of the window, as a card of the settings is."""

    def paintEvent(self, event):
        paint_card(self)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            fit_fields(self)
        super().changeEvent(event)


def new_card(parent: QWidget, heading: str | None) -> tuple[Card, QGridLayout]:
    """A card of rows: a label, then its controls in the columns after it;
    under a heading, where it has one."""

    card_widget = Card(parent)
    card = QGridLayout(card_widget)
    card.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
    card.setHorizontalSpacing(10)
    card.setVerticalSpacing(8)
    card.setColumnStretch(1, 1)

    if heading is not None:
        label = QLabel(heading, card_widget)
        set_secondary(label)
        card.addWidget(label, 0, 0, 1, 3)

    return card_widget, card


def card_reset_button(parent, tip: str, on_click) -> QToolButton:
    """A reset: of a value, in its row, or of a card, in its heading's."""

    button = QToolButton(parent)
    button.setIcon(QIcon.fromTheme("reset"))
    button.setAutoRaise(True)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.clicked.connect(lambda _checked: on_click())
    return button


def heading_reset(card: QGridLayout, tip: str, on_click) -> QToolButton:
    """A reset of all of a card, at the end of its heading's row."""

    button = card_reset_button(card.parentWidget(), tip, on_click)
    card.addWidget(button, 0, 3)
    return button


def show_check(box: QCheckBox, values: list[bool]):
    """Ticked for the videos picked: half ticked where they differ."""

    is_mixed = len(set(values)) > 1
    box.setTristate(is_mixed)
    if is_mixed:
        box.setCheckState(Qt.CheckState.PartiallyChecked)
    else:
        box.setChecked(any(values))


def take_check(box: QCheckBox) -> bool:
    """A click on it: half ticked, it turns on for all of them."""

    is_on = box.checkState() != Qt.CheckState.Unchecked
    box.setTristate(False)
    box.setChecked(is_on)
    return is_on
