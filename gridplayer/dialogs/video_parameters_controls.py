"""The controls of the Video Parameters window, on all of its cards
alike: a slider with a ring for each video picked, a box with a dash where
they differ, the cards they are on, folded by their headings, and the
scroll area the pages are in.

A slider, a box or a list takes the wheel only once it has the focus, as in
the settings: the wheel over one scrolls the page.
"""

from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from math import log
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QValidator,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.video_picture import PICTURE_MAX, PICTURE_MIN
from gridplayer.params.theme import set_secondary
from gridplayer.utils.own_keys import claims_own_key, is_plain
from gridplayer.utils.qt import translate
from gridplayer.utils.theme.theme_colors import current_colors
from gridplayer.utils.there import there
from gridplayer.utils.time_txt import parse_time_txt, timestamp_txt
from gridplayer.widgets.custom_menu import CustomMenu
from gridplayer.widgets.settings_controls import (
    DISABLED_OPACITY,
    FittedFields,
    ToggleBox,
    field_color,
    fit_fields,
    has_keyboard_focus,
    paint_card,
    theme_color,
    tinted,
)
from gridplayer.widgets.settings_page_scroll_area import PageScrollArea
from gridplayer.widgets.video_block_picture import signed

if TYPE_CHECKING:
    from gridplayer.dialogs.video_parameters_each import EachRows


# no value to show: the videos picked have different ones
MIXED_TEXT = "—"

SLIDER_HEIGHT = 20
SLIDER_HANDLE = 6
SLIDER_RING = 5
SLIDER_PAGE = 10
SLIDER_WHEEL_STEP = 2
# a key's step on a log scale: this share of the way from one end to the other
SLIDER_LOG_STEPS = 100

WINDOW_WIDTH = 400
CARD_PADDING = 12
CARD_SPACING = 8

# the chevron before a card's heading, and the gap after it
CHEVRON = 10
CHEVRON_GAP = 6
# the window's page, at the least
MIN_SCROLL_HEIGHT = 160
# a value box's width, at the least, and its room beside its text
BOX_WIDTH = 52
BOX_ROOM = 14
# the keys a box steps its value by
BOX_KEYS = frozenset(
    {Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown}
)


# the cards, by name, in the order shown: the Playback tab's, the Video
# tab's, then the Audio tab's
PLAYBACK_CARDS = ("jump", "speed", "loop", "source", "stream")
VIDEO_CARDS = ("view", "zoom", "picture", "effects", "deinterlace")
AUDIO_CARDS = ("track", "sound", "audio_effects")
SUBTITLE_CARDS = (
    "subtitle_track",
    "subtitle_delay",
    "subtitle_look",
    "subtitle_effects",
)
CARDS = (*PLAYBACK_CARDS, *VIDEO_CARDS, *AUDIO_CARDS, *SUBTITLE_CARDS)


def card_headings() -> dict[str, str]:
    """Each card's heading, by its name: over the card, on its pill, and in
    Paste and Apply to All."""

    return {
        #: the card of buttons going to another time, file, chapter or bookmark
        "jump": translate("Video Parameters", "Jump"),
        "speed": translate("Video Parameters", "Speed"),
        #: the card of the stretch of a video played over and over
        "loop": translate("Video Parameters", "Loop"),
        #: the card of what a video does once finished, its folder or its list
        "source": translate("Video Parameters", "Source"),
        #: the card of a video over the network: its quality, errors, reloads
        "stream": translate("Video Parameters", "Network Stream"),
        #: the page of a video's shape, turn and crop in its cell
        "view": translate("Video Parameters", "View"),
        #: the page of a video's zoom and position in its cell
        "zoom": translate("Video Parameters", "Zoom and position"),
        #: the page of a video's brightness, contrast and effects
        "picture": translate("Video Parameters", "Picture"),
        #: heading over the switches for invert, grayscale, sepia and the rest
        "effects": translate("Video Parameters", "Effects"),
        "deinterlace": translate("Video Parameters", "Deinterlace"),
        #: the card of a video's audio or subtitle track, its languages and files
        "track": translate("Video Parameters", "Track"),
        #: the card of a video's volume, audio delay, mode and device
        "sound": translate("Video Parameters", "Sound"),
        #: the card of a video's sound evened out, night mode and equalizer
        "audio_effects": translate("Video Parameters", "Effects", "Audio"),
        #: the card of a video's audio or subtitle track, its languages and files
        "subtitle_track": translate("Video Parameters", "Track"),
        #: how far a video's sound or subtitles run behind its picture
        "subtitle_delay": translate("Video Parameters", "Delay"),
        #: the card of how a video's subtitles look: their size, place, color, font
        "subtitle_look": translate("Video Parameters", "Look"),
        #: the card of the outline, shadow and box around a video's subtitles
        "subtitle_effects": translate("Video Parameters", "Effects", "Subtitles"),
    }


@contextmanager
def laid_out_unseen(*widgets: QWidget) -> Generator[None]:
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
        lay_out_up(widgets)
    finally:
        window.setUpdatesEnabled(True)


def lay_out_up(widgets: Iterable[QWidget]) -> None:
    """Their layouts and those they are in, the innermost first: each once,
    where they share them."""

    found: dict[QWidget, None] = {}
    for start in widgets:
        widget = start
        while widget is not None and widget not in found:
            found[widget] = None
            if widget.isWindow():
                break
            widget = widget.parentWidget()

    for widget in sorted(found, key=_depth, reverse=True):
        layout = widget.layout()
        if layout is not None:
            layout.activate()
        if isinstance(widget, QAbstractScrollArea):
            # its size is its page's, which it isn't the layout of; and it
            # sizes its page only by an event, a paint later: at once
            widget.updateGeometry()
            QApplication.sendEvent(widget, QEvent(QEvent.Type.LayoutRequest))


def _depth(widget: QWidget) -> int:
    depth = 0
    parent = widget.parentWidget()
    while not widget.isWindow() and parent is not None:
        widget, parent = parent, parent.parentWidget()
        depth += 1
    return depth


def come_into_view(widget: QWidget, above: int = 0) -> None:
    """The page it is on scrolled to show it all and what is just above it,
    or as much as fits from there down. Once it is laid out, as show_only
    leaves it."""

    page = widget.parentWidget()
    while page is not None and not isinstance(page, QScrollArea):
        page = page.parentWidget()
    if page is None or not widget.isVisible():
        return

    bar = page.verticalScrollBar()
    top = widget.mapTo(page.widget(), QPoint(0, 0)).y() - above
    bottom = widget.mapTo(page.widget(), QPoint(0, widget.height())).y()
    shown = page.viewport().height()
    if bottom - bar.value() > shown:
        bar.setValue(min(top, bottom - shown))
    elif top < bar.value():
        bar.setValue(top)


class ShowButton(ToggleBox):
    """Shows a part of a card, or hides it (a preview, the equalizer's
    bands): filled in while it is shown, as a button of a row of choices
    is."""

    icon_size = 14

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, QIcon.fromTheme("preview"))
        self.setParent(parent)


def show_only(shown: dict[QWidget, bool]) -> None:
    """These shown or hidden; the window laid out before it is painted, and
    left alone where none of them changes."""

    changed = {widget: on for widget, on in shown.items() if widget.isHidden() == on}
    if not changed:
        return

    with laid_out_unseen(*changed):
        for widget, on in changed.items():
            widget.setVisible(on)


class OneLineLabel(QLabel):
    """One line, cut short with "…" where it is too long, all of it in its
    tooltip then: a long name doesn't make the window wider."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._full_text = ""

        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full_text(self, text: str) -> None:
        if text != self._full_text:
            self._full_text = text
            self._fit_text()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_text()

    def _fit_text(self) -> None:
        shown = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, self.width()
        )
        self.setText(shown)
        self.setToolTip("" if shown == self._full_text else self._full_text)


class PictureSlider(QWidget):
    """A value from -100 to 100, 0 in the middle as it is: filled from the
    middle to it. Or an effect's amount, filled from the left. With several,
    a ring where each is and no fill. A double click puts it back to 0, or
    to the amount an effect starts with.

    A key moves it by its step, Page Up and Down by ten; a value past its
    ends is shown at the end. Dimmed, it is drawn as greyed out but can
    still be moved: the volume of a video muted.

    On a log scale (is_log), for a speed: its ends above 0, each step along
    it the same share more, filled from its default."""

    # the wheel only once clicked or tabbed to (PageScrollArea)
    TAKES_WHEEL_FOCUSED = True

    # moved by the viewer
    value_changed = pyqtSignal(int)

    def __init__(
        self,
        name: str,
        parent: QWidget | None = None,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        default: int = 0,
        step: int = 1,
        is_log: bool = False,
    ) -> None:
        super().__init__(parent)

        self._minimum = minimum
        self._maximum = maximum
        self._default = default
        self._step = step
        self._is_log = is_log
        self._is_dimmed = False
        # where the fill starts from
        self._origin = self._origin_of(minimum, maximum)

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

    @property
    def is_pressed(self) -> bool:
        return self._is_pressed

    def set_default(self, default: int) -> None:
        """Where a double click puts it; on a log scale, where it is filled
        from."""

        if default == self._default:
            return

        self._default = default
        self._origin = self._origin_of(self._minimum, self._maximum)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(160, SLIDER_HEIGHT)

    def set_range(self, minimum: int, maximum: int) -> None:
        """How far it goes, which may change: a picture's offset goes as far
        as its zoom lets it."""

        if (minimum, maximum) == (self._minimum, self._maximum):
            return

        self._minimum, self._maximum = minimum, maximum
        self._origin = self._origin_of(minimum, maximum)
        self.update()

    def _origin_of(self, minimum: int, maximum: int) -> int:
        if self._is_log:
            return self._default
        return 0 if minimum <= 0 <= maximum else minimum

    def set_dimmed(self, is_dimmed: bool) -> None:
        if is_dimmed != self._is_dimmed:
            self._is_dimmed = is_dimmed
            self.update()

    def set_values(self, values: list[int]) -> None:
        """Those of the videos picked; not while it is being moved."""

        if self._is_pressed or tuple(values) == self._values:
            return

        self._values = tuple(values)
        self._value = values[0] if values else self._default
        self.update()

    def _set_by_viewer(self, value: int, is_exact: bool = False) -> None:
        """is_exact: sent as it is, past its range too (its default: a
        subtitle size Settings has at 400 on a slider to 300)."""

        if not is_exact:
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
        if self._is_log:
            span = log(self._maximum / self._minimum)
            share = log(max(value, self._minimum) / self._minimum) / span
        else:
            span = self._maximum - self._minimum
            share = (value - self._minimum) / span if span else 0.5
        return track.left() + min(max(share, 0.0), 1.0) * track.width()

    def _value_at(self, x: float) -> int:
        track = self._track()
        share = (x - track.left()) / track.width() if track.width() > 0 else 0.5
        if self._is_log:
            share = min(max(share, 0.0), 1.0)
            value = self._minimum * (self._maximum / self._minimum) ** share
            # in steps: as a key moves it
            return round(value / self._step) * self._step
        return round(self._minimum + share * (self._maximum - self._minimum))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        self._is_pressed = True
        self._set_by_viewer(self._value_at(event.position().x()))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_pressed:
            self._set_by_viewer(self._value_at(event.position().x()))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._is_pressed = False

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        self._set_by_viewer(self._default, is_exact=True)

    def wheelEvent(self, event: QWheelEvent) -> None:
        self._wheel_turned += event.angleDelta().y()
        steps = int(self._wheel_turned / 120)
        self._wheel_turned -= steps * 120
        if steps:
            self._set_by_viewer(self._stepped(steps * SLIDER_WHEEL_STEP))
        event.accept()

    def _stepped(self, steps: int) -> int:
        """Its value so many steps on: on a log scale, the same share more
        each, in steps still, a step at least."""

        if not self._is_log:
            return self._value + steps * self._step

        ratio = (self._maximum / self._minimum) ** (steps / SLIDER_LOG_STEPS)
        value = round(self._value * ratio / self._step) * self._step
        if value == self._value:
            value += self._step if steps > 0 else -self._step
        return value

    def _value_by_key(self, event: QKeyEvent) -> int | None:
        """Where a key takes it, None for a key it leaves alone."""

        if not is_plain(event):
            return None

        steps: dict[int, int] = {
            Qt.Key.Key_Left: -1,
            Qt.Key.Key_Down: -1,
            Qt.Key.Key_Right: 1,
            Qt.Key.Key_Up: 1,
            Qt.Key.Key_PageDown: -SLIDER_PAGE,
            Qt.Key.Key_PageUp: SLIDER_PAGE,
        }
        key = event.key()

        if key in steps:
            return self._stepped(steps[key])
        if key == Qt.Key.Key_Home:
            return self._minimum
        if key == Qt.Key.Key_End:
            return self._maximum
        return None

    def event(self, event: QEvent) -> bool:
        """Its keys its own while it has the focus: the player's shortcuts
        on them (Left and Right seek, Page Up and Down go to another file)
        work in the window too, and would take them first."""

        if claims_own_key(event, lambda key: self._value_by_key(key) is not None):
            return True

        return super().event(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        value = self._value_by_key(event)
        if value is None:
            super().keyPressEvent(event)
        else:
            self._set_by_viewer(value)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        text = theme_color(self, "text")
        is_bright = self.isEnabled() and not self._is_dimmed
        faint = QColor(text)
        faint.setAlphaF(0.3 if is_bright else 0.15)
        mid_line = QColor(text)
        mid_line.setAlphaF(0.55 if is_bright else 0.25)
        strong = QColor(text)
        if not is_bright:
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
    shown and may be typed or not. With decimals, the value is in hundredths
    (decimals 2) and shown as the number they make: 125 as "1.25"."""

    def __init__(
        self,
        name: str,
        parent: QWidget | None = None,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        unit: str = "",
        is_signed: bool | None = None,
        decimals: int = 0,
    ) -> None:
        super().__init__(parent)

        self._is_mixed = False
        # a value typed over the dash, not taken yet
        self._is_dash_typed_over = False
        # which way from as it is, where there are two ways
        self._is_signed = minimum < 0 if is_signed is None else is_signed
        self._unit = unit
        self._decimals = decimals

        self.setRange(minimum, maximum)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setKeyboardTracking(False)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._fit_width()
        # the wheel once clicked, not on its way past
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(name)

        # first, before whoever is told of the value
        self.valueChanged.connect(self._took_value)
        self.editingFinished.connect(self._took_typed)
        self.lineEdit().textEdited.connect(self._typed)

    def event(self, event: QEvent) -> bool:
        """Its keys its own while it has the focus, as a slider's: Page Up
        and Down would go to another file, Up and Down too where the player
        has them."""

        if claims_own_key(event, lambda key: key.key() in BOX_KEYS and is_plain(key)):
            return True

        return super().event(event)

    def _fit_width(self) -> None:
        """BOX_WIDTH, or as wide as its widest value, "+60000 ms"."""

        metrics = self.fontMetrics()
        widest = max(
            metrics.horizontalAdvance(self.textFromValue(value))
            for value in (self.minimum(), self.maximum())
        )
        self.setFixedWidth(max(BOX_WIDTH, widest + BOX_ROOM))

    def _took_value(self) -> None:
        self._is_mixed = False
        self._is_dash_typed_over = False

    def _typed(self, text: str) -> None:
        """A value typed over the dash is the box's from then on: Enter would
        put the dash back otherwise, before it is taken. Cleared again, the
        dash stays."""

        if not (self._is_mixed or self._is_dash_typed_over):
            return

        state, _text, _pos = self.validate(text, len(text))
        is_value = state == QValidator.State.Acceptable and text.strip() != MIXED_TEXT
        self._is_mixed = not is_value
        self._is_dash_typed_over = is_value

    def _took_typed(self) -> None:
        """The first video's value typed over the dash: no change of the
        box's value, so none said. Said here, for them all to take it.

        Typed and taken, it follows the slider again (set_values)."""

        is_typed_over = self._is_dash_typed_over or (
            self._is_mixed and self.lineEdit().text().strip() not in ("", MIXED_TEXT)
        )
        if is_typed_over:
            self._is_mixed = False
            self.interpretText()
            self.lineEdit().setText(self.textFromValue(self.value()))
            self.valueChanged.emit(self.value())

        self.lineEdit().setModified(False)

    def _is_typing(self) -> bool:
        """Something typed in it waits for Enter."""

        return self.hasFocus() and self.lineEdit().isModified()

    def set_range(self, minimum: int, maximum: int) -> None:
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

    def set_values(self, values: list[int]) -> None:
        if self._is_typing():
            return

        self.blockSignals(True)
        self._is_mixed = len(set(values)) > 1
        self._is_dash_typed_over = False
        self.setValue(values[0] if values else 0)
        text = self.textFromValue(self.value())
        if self.lineEdit().text() != text:
            self.lineEdit().setText(text)
        self.blockSignals(False)

    @staticmethod
    def offset_text(offset: int, unit: str = "", decimals: int = 0) -> str:
        """How far a Shift over such boxes moves them: "+5%"."""

        return number_text(offset, decimals, is_signed=True) + unit

    def textFromValue(self, value: int) -> str:
        if self._is_mixed:
            return MIXED_TEXT

        return number_text(value, self._decimals, self._is_signed) + self._unit

    def valueFromText(self, text: str) -> int:
        text = text.strip().replace(MIXED_TEXT, "").replace(",", ".")
        if self._unit:
            text = _without_unit(text, self._unit)
        try:
            number = float(text.lstrip("+")) if text else None
        except ValueError:
            number = None
        if number is None:
            return self.value()
        return round(number * 10**self._decimals)

    def validate(self, text: str, pos: int) -> tuple[QValidator.State, str, int]:
        if text.strip() == MIXED_TEXT:
            return QValidator.State.Acceptable, text, pos

        number = text.replace("+", "")
        if self._unit:
            number = _without_unit(number, self._unit)
        if self._decimals:
            return _decimal_state(number, self._decimals), text, pos
        state, _text, _pos = super().validate(number, pos)
        return state, text, pos

    def stepBy(self, steps: int) -> None:
        self._is_mixed = False
        super().stepBy(steps)


def time_box_width(box: QWidget) -> int:
    """As wide as a time to the millisecond of hours, "0:00:00.000"."""

    return box.fontMetrics().horizontalAdvance("0:00:00.000") + BOX_ROOM


class TimeValueBox(PictureValueBox):
    """A time to the millisecond, "1:05.250", up to a video's length; typed
    so, or as seconds, "65". A unit, a sign or decimals given are not its."""

    def __init__(
        self,
        name: str,
        parent: QWidget | None = None,
        minimum: int = 0,
        maximum: int = 0,
        **_number: object,
    ) -> None:
        super().__init__(name, parent, 0, maximum, is_signed=False)

    @staticmethod
    def offset_text(offset: int, unit: str = "", decimals: int = 0) -> str:
        return time_shift_text(offset)

    def _fit_width(self) -> None:
        self.setFixedWidth(max(BOX_WIDTH, time_box_width(self)))

    def textFromValue(self, value: int) -> str:
        if self._is_mixed:
            return MIXED_TEXT

        return timestamp_txt(value, self.maximum(), is_precise=True)

    def valueFromText(self, text: str) -> int:
        time_ms = parse_time_txt(text.replace(MIXED_TEXT, ""))
        if time_ms is None:
            return self.value()
        return min(time_ms, self.maximum())

    def validate(self, text: str, pos: int) -> tuple[QValidator.State, str, int]:
        if text.strip() == MIXED_TEXT or parse_time_txt(text) is not None:
            return QValidator.State.Acceptable, text, pos
        if all(char.isdigit() or char in ":., " for char in text):
            return QValidator.State.Intermediate, text, pos
        return QValidator.State.Invalid, text, pos


def time_shift_text(offset: int) -> str:
    """How far Shift moves the times: "+0:05.000", "-1:00.000"."""

    sign = "+" if offset > 0 else "-"
    return sign + timestamp_txt(abs(offset), abs(offset), is_precise=True)


def number_text(value: int, decimals: int = 0, is_signed: bool = False) -> str:
    """A box's value as shown: signed, where it goes both ways; in
    hundredths, as the number they make, its zeros after the point left
    out: 125 as "1.25", 200 as "2"."""

    if not decimals:
        return signed(value) if is_signed else str(value)

    text = f"{value / 10**decimals:.{decimals}f}".rstrip("0").rstrip(".")
    return f"+{text}" if is_signed and value > 0 else text


def _decimal_state(text: str, decimals: int) -> QValidator.State:
    """A number with decimals typed, as far as typed: as many after the
    point as there are decimals."""

    # a comma as a point, as typed where it is the decimal one
    text = text.strip().replace(",", ".")
    whole, _point, fraction = text.partition(".")
    if not text or text == ".":
        return QValidator.State.Intermediate
    if not (whole + fraction).isdigit() or len(fraction) > decimals:
        return QValidator.State.Invalid
    return QValidator.State.Acceptable


def _without_unit(text: str, unit: str) -> str:
    """The number of a box's text: its unit after it, whole or as far as
    typed, with or without a space, taken off."""

    return text.rstrip(unit + " ")


# the box of a CheckBox, its corners and the room before its text
CHECK_SIZE = 16
CHECK_RADIUS = 4
CHECK_GAP = 8
# room around it for its focus ring
CHECK_RING = 2


class CheckBox(QCheckBox):
    """A checkbox of the window, drawn as its other controls are: a round
    cornered box filled with the text colour and a check when on, a dash
    when on for some of the videos picked, an outline when off. Its ring
    only for the keyboard."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)

        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        # painted again as the pointer comes and goes
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:
        width = CHECK_SIZE + 2 * CHECK_RING
        height = CHECK_SIZE + 2 * CHECK_RING
        if self.text():
            metrics = self.fontMetrics()
            width += CHECK_GAP + metrics.horizontalAdvance(self.text())
            height = max(height, metrics.height())
        return QSize(width, height)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(DISABLED_OPACITY)

        text_color = theme_color(self, "text")
        box = QRectF(
            CHECK_RING, (self.height() - CHECK_SIZE) / 2, CHECK_SIZE, CHECK_SIZE
        )
        state = self.checkState()

        if state == Qt.CheckState.Unchecked:
            edge = QColor(current_colors()["border"])
            if self.underMouse() and self.isEnabled():
                edge = text_color
            painter.setPen(QPen(edge, 1.5))
            painter.setBrush(field_color(self))
            painter.drawRoundedRect(
                box.adjusted(0.75, 0.75, -0.75, -0.75), CHECK_RADIUS, CHECK_RADIUS
            )
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(text_color)
            painter.drawRoundedRect(box, CHECK_RADIUS, CHECK_RADIUS)

            mark = QPen(theme_color(self, "base"), 2)
            mark.setCapStyle(Qt.PenCapStyle.RoundCap)
            mark.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(mark)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            left, top = box.left(), box.top()
            if state == Qt.CheckState.Checked:
                path = QPainterPath(QPointF(left + 3.8, top + 8.3))
                path.lineTo(left + 6.5, top + 11)
                path.lineTo(left + 12.1, top + 5)
                painter.drawPath(path)
            else:
                painter.drawLine(
                    QPointF(left + 4.5, top + 8), QPointF(left + 11.5, top + 8)
                )

        if has_keyboard_focus(self):
            ring = QColor(text_color)
            ring.setAlphaF(0.5)
            painter.setPen(QPen(ring, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                box.adjusted(-1.5, -1.5, 1.5, 1.5),
                CHECK_RADIUS + 1.5,
                CHECK_RADIUS + 1.5,
            )

        if self.text():
            painter.setPen(self.palette().color(self.foregroundRole()))
            left = box.right() + CHECK_GAP
            painter.drawText(
                QRectF(left, 0, self.width() - left, self.height()),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self.text(),
            )


class FoldHeading(QAbstractButton):
    """A card's heading: a click on it, anywhere along its row, or Space,
    folds the card to it. Checked, folded. Lit as the pointer is over it, as
    the tabs are, to say so."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setText(text)
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(text)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        # painted again as the pointer comes and goes
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        set_secondary(self)

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        width = CHEVRON + CHEVRON_GAP + metrics.horizontalAdvance(self.text()) + 2
        return QSize(width, max(metrics.height(), CHEVRON) + 2)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse() and self.isEnabled():
            color = theme_color(self, "text")
        else:
            color = self.palette().color(self.foregroundRole())

        middle = self.height() / 2
        half = CHEVRON / 2
        quarter = CHEVRON / 4
        chevron = QPainterPath()
        if self.isChecked():
            # folded: pointing at the heading
            chevron.moveTo(half - quarter, middle - half + 1)
            chevron.lineTo(half + quarter, middle)
            chevron.lineTo(half - quarter, middle + half - 1)
        else:
            chevron.moveTo(1, middle - quarter)
            chevron.lineTo(half, middle + quarter)
            chevron.lineTo(CHEVRON - 1, middle - quarter)
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(chevron)

        text = QRectF(self.rect()).adjusted(CHEVRON + CHEVRON_GAP, 0, 0, 0)
        painter.drawText(
            text,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )

        if has_keyboard_focus(self):
            focus = QColor(color)
            focus.setAlphaF(0.5)
            painter.setPen(QPen(focus, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            # around its words, not the row
            ring = QRectF(
                0, 0, min(self.sizeHint().width(), self.width()), self.height()
            )
            painter.drawRoundedRect(ring.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)


class Card(FittedFields, QWidget):
    """A section of the window, as a card of the settings is: its rows
    under a heading that folds it, where it has one, with a reset of all of
    it at the end of the heading's row.

    Its rows: a label, then its controls in the columns after it (grid)."""

    def __init__(
        self, parent: QWidget | None = None, heading: str | None = None
    ) -> None:
        super().__init__(parent)

        root = QVBoxLayout(self)
        root.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        root.setSpacing(CARD_SPACING)

        self.heading: FoldHeading | None = None
        self._heading_row: QHBoxLayout | None = None
        # how many marks follow the heading, before its buttons
        self._marks = 0
        if heading is not None:
            self.heading = FoldHeading(heading, self)
            self.heading.toggled.connect(self._on_fold)
            self._heading_row = QHBoxLayout()
            self._heading_row.setContentsMargins(0, 0, 0, 0)
            # the whole row up to its reset: easy to hit
            self._heading_row.addWidget(self.heading, 1)
            root.addLayout(self._heading_row)

        self.body = QWidget(self)
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(CARD_SPACING)
        self.grid.setColumnStretch(1, 1)
        root.addWidget(self.body)

    @property
    def is_folded(self) -> bool:
        return self.heading is not None and self.heading.isChecked()

    def set_folded(self, is_folded: bool) -> None:
        if self.heading is not None:
            self.heading.setChecked(is_folded)

    def add_heading_button(self, button: QWidget) -> None:
        there(self._heading_row, "The card has no heading").addWidget(button)

    def add_heading_mark(self, mark: QWidget) -> None:
        """Right after the heading, before its buttons."""

        self._marks += 1
        row = there(self._heading_row, "The card has no heading")
        row.insertWidget(self._marks, mark)

    def _on_fold(self, is_folded: bool) -> None:
        show_only({self.body: not is_folded})

    def paintEvent(self, event: QPaintEvent) -> None:
        paint_card(self)


class SyncChip(QToolButton):
    """In a card's heading, one of the Sync menu's switches of what the card
    sets, all the videos following one: filled while on. A click turns it
    on or off; one with more than two settings (Seek) opens them instead."""

    # the menu to fill, as it opens
    menu_wanted = pyqtSignal(QMenu)
    # one of its menu's settings picked
    switched = pyqtSignal()

    _ARROW = 7
    _LEFT = 5
    # between the icon and the text
    _GAP = 4

    def __init__(self, parent: QWidget, text: str, has_menu: bool = False) -> None:
        super().__init__(parent)

        self._is_on = False
        self._has_menu = has_menu

        self.setText(text)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setIconSize(QSize(14, 14))

        if has_menu:
            self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = CustomMenu(parent=self)
            menu.aboutToShow.connect(self._fill)
            menu.triggered.connect(lambda _action: self.switched.emit())
            self.setMenu(menu)
        else:
            self.setCheckable(True)

        self._set_style()

    @property
    def is_on(self) -> bool:
        return self._is_on

    def show_on(self, is_on: bool, synced_tip: str) -> None:
        """On, with what is synced; or off."""

        tip = synced_tip if is_on else not_synced_tip()
        if self.toolTip() != tip:
            self.setToolTip(tip)
            self.setAccessibleDescription(tip)

        if self.isCheckable() and self.isChecked() != is_on:
            self.blockSignals(True)
            self.setChecked(is_on)
            self.blockSignals(False)

        if is_on != self._is_on:
            self._is_on = is_on
            self._set_style()

    def _fill(self) -> None:
        menu = there(self.menu(), "The switch has no menu")
        menu.clear()
        # the submenus of the last time it opened
        for child in menu.findChildren(
            QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            child.deleteLater()
        self.menu_wanted.emit(menu)

    def _colors(self) -> tuple[str, str, str]:
        """Its text, its fill and its edge."""

        colors = current_colors()
        if self._is_on:
            # the light and the dark of it the other way round
            return colors["window"], colors["text_secondary"], colors["text_secondary"]
        return colors["text_secondary"], "transparent", colors["border"]

    def _set_style(self) -> None:
        colors = current_colors()
        text, fill, edge = self._colors()
        hover = colors["text"] if self._is_on else colors["highlight"]
        style = (
            "QToolButton {"
            f" color: {text}; background: {fill};"
            f" border: 1px solid {edge}; border-radius: 9px;"
            f" padding: 0px {self._right_padding()}px 0px {self._LEFT}px; }}"
            f" QToolButton:hover {{ background: {hover}; border-color: {hover}; }}"
            " QToolButton::menu-indicator { image: none; width: 0px; }"
        )
        # set, it changes the palette: once, not again for that
        if style != self.styleSheet():
            self.setStyleSheet(style)
        # in its text's colour: the theme's is the other one's while filled
        self.setIcon(
            QIcon(
                tinted(
                    self, QIcon.fromTheme("sync"), self.iconSize().width(), QColor(text)
                )
            )
        )

    def _right_padding(self) -> int:
        # room for the arrow, where it has one
        return self._ARROW + 13 if self._has_menu else self._LEFT + 2

    def sizeHint(self) -> QSize:
        """As wide as what is in it: Qt's guess leaves room at its end."""

        width = (
            2  # the edges
            + self._LEFT
            + self.iconSize().width()
            + self._GAP
            + self.fontMetrics().horizontalAdvance(self.text())
            + self._right_padding()
        )
        return QSize(width, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)

        if not self._has_menu:
            return

        # a small arrow down at its end: it opens a menu
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(self._colors()[0]), 1.3))
        size = self._ARROW
        right = self.width() - 8
        top = (self.height() - size / 2) / 2
        painter.drawPolyline(
            [
                QPointF(right - size, top),
                QPointF(right - size / 2, top + size / 2),
                QPointF(right, top),
            ]
        )
        painter.end()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        if event.type() == QEvent.Type.PaletteChange:
            self._set_style()


def not_synced_tip() -> str:
    return translate("Video Parameters", "Not synced: each video is its own.")


def new_card(parent: QWidget, heading: str | None) -> tuple[Card, QGridLayout]:
    """A card, and the grid of its rows."""

    card_widget = Card(parent, heading)
    return card_widget, card_widget.grid


class PagesScroll(PageScrollArea):
    """The window's page, scrolled as the settings' are (the wheel too): as
    tall as the window makes it.

    Its bar is a thin handle of the settings' kind (the theme's style sheet),
    in room kept for it at the right whether it is shown or not, so the
    cards stay where they are as it comes and goes."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setContentsMargins(0, 0, 0, 0)
        self.viewport().setAutoFillBackground(False)
        # the controls on its pages are Tab's stops, not it
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.verticalScrollBar().rangeChanged.connect(self._keep_bar_room)

    def setWidget(self, widget: QWidget) -> None:
        widget.setAutoFillBackground(False)
        super().setWidget(widget)
        self._keep_bar_room()

    def _bar_width(self) -> int:
        return self.verticalScrollBar().sizeHint().width()

    def _keep_bar_room(self, *_range: int) -> None:
        """Its page's right margin the bar's room while it is hidden."""

        page = self.widget()
        layout = None if page is None else page.layout()
        if layout is None:
            return

        is_bar = self.verticalScrollBar().maximum() > 0
        right = 0 if is_bar else self._bar_width()
        margins = layout.contentsMargins()
        if margins.right() != right:
            layout.setContentsMargins(0, 0, right, 0)

    def sizeHint(self) -> QSize:
        page = self.widget()
        if page is None:
            return QSize(self._bar_width(), 0)

        hint = page.sizeHint()
        layout = page.layout()
        right = 0 if layout is None else layout.contentsMargins().right()
        return QSize(hint.width() - right + self._bar_width(), hint.height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self.sizeHint().width(), MIN_SCROLL_HEIGHT)


class CardsPage(QWidget):
    """A page of cards, its labels in one column."""

    # a card's reset: its key
    card_reset = pyqtSignal(str)
    # a Sync switch clicked: its key
    sync_toggled = pyqtSignal(str)
    # a Sync switch's settings asked for: its key, and the menu to put them
    # in; one of them picked
    sync_menu = pyqtSignal(str, QMenu)
    sync_switched = pyqtSignal()

    def __init__(self, each: "EachRows", parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # the window's rows that open a slider for each video: one open of
        # all of them (an EachRows)
        self.each = each

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(12)

        self._labels: list[QLabel] = []
        self._cards: list[Card] = []
        # as wide as it is with all its rows shown, as they are once made:
        # the window is made that wide, for a row shown later to fit
        self._width_all_shown = 0
        # each card's reset, by its key
        self.card_resets: dict[str, QToolButton] = {}

    def _card(
        self, heading: str, reset: str | None = None, reset_tip: str = ""
    ) -> tuple[Card, QGridLayout]:
        card_widget, card = new_card(self, heading)
        if reset is not None:
            self.card_resets[reset] = heading_reset(
                card_widget, reset_tip, lambda: self.card_reset.emit(reset)
            )

        self._root.addWidget(card_widget)
        self._cards.append(card_widget)

        return card_widget, card

    def _sync_chip(
        self, card_widget: Card, key: str, text: str, has_menu: bool = False
    ) -> "SyncChip":
        chip = SyncChip(card_widget, text, has_menu)
        if has_menu:
            chip.menu_wanted.connect(lambda menu: self.sync_menu.emit(key, menu))
            chip.switched.connect(self.sync_switched)
        else:
            chip.clicked.connect(lambda: self.sync_toggled.emit(key))
        card_widget.add_heading_mark(chip)
        return chip

    def _label(
        self,
        card: QGridLayout,
        row: int,
        text: str,
        buddy: QWidget,
        alignment: Qt.AlignmentFlag | None = None,
    ) -> QLabel:
        label = QLabel(text, card.parentWidget())
        label.setBuddy(buddy)
        if alignment is None:
            card.addWidget(label, row, 0)
        else:
            card.addWidget(label, row, 0, alignment)
        self._labels.append(label)
        return label

    @property
    def cards(self) -> list[Card]:
        return list(self._cards)

    def _note(self, card: QGridLayout, row: int) -> QLabel:
        """A line under a row: why it is greyed out."""

        note = QLabel(card.parentWidget())
        note.setWordWrap(True)
        set_secondary(note)
        note.hide()
        card.addWidget(note, row, 1, 1, 4)
        return note

    def _show_note(self, note: QLabel, is_shown: bool, text: str) -> None:
        if is_shown and note.text() != text:
            note.setText(text)
        show_only({note: is_shown})

    def _align_labels(self) -> None:
        """The controls of all the cards in one column; called once they are
        made, before any row is hidden."""

        width = max(label.sizeHint().width() for label in self._labels)
        for card in self._cards:
            card.grid.setColumnMinimumWidth(0, width)
            fit_fields(card)

        self._width_all_shown = super().sizeHint().width()

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        return QSize(max(hint.width(), self._width_all_shown), hint.height())


def card_reset_button(
    parent: QWidget | None, tip: str, on_click: Callable[[], object]
) -> QToolButton:
    """A reset: of a value, in its row, or of a card, in its heading's."""

    button = QToolButton(parent)
    button.setIcon(QIcon.fromTheme("reset"))
    button.setAutoRaise(True)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setToolTip(tip)
    button.setAccessibleName(tip)
    button.clicked.connect(lambda _checked: on_click())
    return button


def heading_reset(card: Card, tip: str, on_click: Callable[[], object]) -> QToolButton:
    """A reset of all of a card, at the end of its heading's row."""

    button = card_reset_button(card, tip, on_click)
    card.add_heading_button(button)
    return button


def show_check(box: QCheckBox, values: list[bool]) -> None:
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


class MuteButton(QToolButton):
    """Mutes the videos it is for, or unmutes them: a speaker, crossed out
    while they are muted, with a dash where only some of them are. A click
    with some muted mutes them all, as a half ticked box ticks."""

    # clicked: whether they are to be muted
    muted_set = pyqtSignal(bool)

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._is_mixed = False
        # (mixed, muted) as shown: told the values each refresh, it changes
        # its icon only when they do
        self._shown: tuple[bool, bool] | None = None

        self.setCheckable(True)
        self.setAccessibleName(name)
        self.clicked.connect(self._on_click)
        self._show()

    def set_values(self, values: list[bool]) -> None:
        self._is_mixed = len(set(values)) > 1

        self.blockSignals(True)
        self.setChecked(bool(values) and all(values))
        self.blockSignals(False)
        self._show()

    def _on_click(self, is_checked: bool) -> None:
        is_muted = True if self._is_mixed else is_checked

        self._is_mixed = False
        self.setChecked(is_muted)
        self._show()
        self.muted_set.emit(is_muted)

    def _show(self) -> None:
        shown = (self._is_mixed, self.isChecked())
        if shown == self._shown:
            return
        self._shown = shown

        if self._is_mixed:
            icon = "params-mute-some"
            tip = translate("Video Parameters", "Some are muted. Click to mute all.")
        elif self.isChecked():
            icon = "volume-mute"
            tip = translate("Video Parameters", "Unmute")
        else:
            icon = "audio"
            tip = translate("Video Parameters", "Mute")

        self.setIcon(QIcon.fromTheme(icon))
        self.setToolTip(tip)
