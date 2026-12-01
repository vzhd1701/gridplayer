"""The Video Parameters window: beside the player, for the videos picked on
its map of the grid, their picture changed as the sliders move.

It shows and asks; VideoParametersManager does: it tells the window the map
and the values of the videos picked, and acts on what the window says the
viewer did. With several videos picked a slider shows a ring where each is,
and moving it sets them all to one value; an effect on for some of them is
half ticked.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPen,
    QValidator,
)
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.video_picture import (
    ADJUST_FIELDS,
    EFFECT_AMOUNTS,
    EFFECT_FIELDS,
    PICTURE_MAX,
    PICTURE_MIN,
    VideoPicture,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.cell_map import MapBox
from gridplayer.utils.qt import bold, translate
from gridplayer.widgets.cell_map import CellMap
from gridplayer.widgets.settings_controls import fit_fields, paint_card, theme_color
from gridplayer.widgets.video_block_picture import picture_field_name, signed

# no value to show: the videos picked have different ones
MIXED_TEXT = "—"

SLIDER_HEIGHT = 20
SLIDER_HANDLE = 6
SLIDER_RING = 5
SLIDER_PAGE = 10
SLIDER_WHEEL_STEP = 2

WINDOW_WIDTH = 400
CARD_PADDING = 12


@dataclass
class PickedState:
    """What the window shows of the videos picked."""

    title: str = ""
    detail: str = ""
    # each value of the picture, for each video picked
    values: dict[str, list[int]] = field(default_factory=dict)
    # what of the picture a video picked can't have changed: see
    # VideoFrameVLC.unavailable_picture_fields
    unavailable: frozenset = frozenset()
    can_copy: bool = False
    can_paste: bool = False
    can_apply_to_all: bool = False
    can_undo: bool = False
    can_redo: bool = False

    @property
    def has_videos(self) -> bool:
        return any(self.values.values())

    @property
    def count(self) -> int:
        return max((len(values) for values in self.values.values()), default=0)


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
        share = (value - self._minimum) / (self._maximum - self._minimum)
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
    different ones. Typed, it is taken on Enter."""

    def __init__(
        self,
        name: str,
        parent=None,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
    ):
        super().__init__(parent)

        self._is_mixed = False
        # which way from as it is, where there are two ways
        self._is_signed = minimum < 0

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

    def set_values(self, values: list[int]):
        # not while something typed in it waits for Enter
        if self.hasFocus() and self.lineEdit().isModified():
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

        return signed(value) if self._is_signed else str(value)

    def valueFromText(self, text: str) -> int:
        text = text.strip().replace(MIXED_TEXT, "")
        try:
            return int(text.lstrip("+")) if text else self.value()
        except ValueError:
            return self.value()

    def validate(self, text, pos):
        if text.strip() == MIXED_TEXT:
            return QValidator.State.Acceptable, text, pos

        state, _text, _pos = super().validate(text.replace("+", ""), pos)
        return state, text, pos

    def stepBy(self, steps):
        self._is_mixed = False
        super().stepBy(steps)


class _OneLineLabel(QLabel):
    """One line, cut short with "…" where it is too long, all of it in its
    tooltip then: a long name doesn't make the window wider."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self._full_text = ""

        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full_text(self, text: str):
        if text != self._full_text:
            self._full_text = text
            self._fit_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_text()

    def _fit_text(self):
        shown = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, self.width()
        )
        self.setText(shown)
        self.setToolTip("" if shown == self._full_text else self._full_text)


class _Card(QWidget):
    """A section of the window, as a card of the settings is."""

    def paintEvent(self, event):
        paint_card(self)

    def changeEvent(self, event):
        if event.type() == QEvent.Type.PaletteChange:
            fit_fields(self)
        super().changeEvent(event)


class VideoParametersWindow(QWidget):
    # a box of the map clicked: the video's id, and whether Shift was held
    map_clicked = pyqtSignal(object, bool)
    # the video whose box is pointed at, None for none
    map_pointed = pyqtSignal(object)
    pick_all_asked = pyqtSignal()
    # one value of the picture set for the videos picked: its name, and it
    value_set = pyqtSignal(str, int)
    # an effect turned on or off for the videos picked
    effect_set = pyqtSignal(str, bool)
    copy_asked = pyqtSignal()
    paste_asked = pyqtSignal()
    apply_to_all_asked = pyqtSignal()
    reset_asked = pyqtSignal()
    undo_asked = pyqtSignal()
    redo_asked = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Tool)

        self.setWindowTitle(translate("Video Parameters", "Parameters"))

        self.map = CellMap(self)
        self.map.clicked.connect(self.map_clicked)
        self.map.pointed.connect(self.map_pointed)

        self.title = _OneLineLabel(self)
        bold(self.title)

        self.detail = _OneLineLabel(self)

        self.hint = QLabel(
            translate(
                "Video Parameters", "Click a box to pick a video. Shift-click for more."
            ),
            self,
        )
        self.hint.setWordWrap(True)
        set_secondary(self.hint)

        self.pick_all_button = QPushButton(
            translate("Video Parameters", "Pick All"), self
        )
        self.pick_all_button.setToolTip(
            translate("Video Parameters", "Pick every video (Ctrl+A)")
        )
        self.pick_all_button.setAutoDefault(False)
        self.pick_all_button.clicked.connect(self.pick_all_asked)

        about = QVBoxLayout()
        about.setSpacing(4)
        about.addWidget(self.title)
        about.addWidget(self.detail)
        about.addWidget(self.hint)
        about.addWidget(self.pick_all_button, 0, Qt.AlignmentFlag.AlignLeft)
        about.addStretch(1)

        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self.map, 0, Qt.AlignmentFlag.AlignTop)
        top.addLayout(about, 1)

        self.sliders: dict[str, PictureSlider] = {}
        self.boxes: dict[str, PictureValueBox] = {}
        self.resets: dict[str, QToolButton] = {}
        self.labels: dict[str, QLabel] = {}
        # what each value's reset puts it back to
        self._defaults: dict[str, int] = {}

        self.adjust_card, card = self._card(
            #: heading over the brightness, contrast, saturation, hue and gamma sliders
            translate("Video Parameters", "Adjust")
        )

        for row, name in enumerate(ADJUST_FIELDS, start=1):
            label = QLabel(picture_field_name(name), self.adjust_card)
            label.setBuddy(self._value_row(card, row, name))
            card.addWidget(label, row, 0)
            self.labels[name] = label

        self.mixed_note = QLabel(
            translate(
                "Video Parameters",
                "A ring for each video picked. Move it to give them all one value.",
            ),
            self.adjust_card,
        )
        self.mixed_note.setWordWrap(True)
        set_secondary(self.mixed_note)
        card.addWidget(self.mixed_note, len(ADJUST_FIELDS) + 1, 0, 1, 4)

        fit_fields(self.adjust_card)

        self.effects_card = self._effects_card()

        # the sliders of both cards in one column
        names = [*self.labels.values(), *self.switches.values()]
        name_width = max(widget.sizeHint().width() for widget in names)
        for card_widget in (self.adjust_card, self.effects_card):
            card_widget.layout().setColumnMinimumWidth(0, name_width)

        self.copy_button = self._tool_button(
            "copy",
            translate("Video Parameters", "Copy this picture's settings"),
            self.copy_asked,
        )
        self.paste_button = self._tool_button(
            "paste",
            translate("Video Parameters", "Give the picked videos the settings copied"),
            self.paste_asked,
        )
        self.apply_to_all_button = self._button(
            translate("Video Parameters", "Apply to All"),
            translate("Video Parameters", "Give every video these settings"),
            self.apply_to_all_asked,
        )
        self.reset_button = self._button(
            translate("Video Parameters", "Reset"),
            translate(
                "Video Parameters", "Put the picked videos' pictures back as they were"
            ),
            self.reset_asked,
        )

        self.undo_button = self._tool_button(
            "grid-undo",
            translate("Video Parameters", "Undo (Ctrl+Z)"),
            self.undo_asked,
        )
        self.redo_button = self._tool_button(
            "grid-redo",
            translate("Video Parameters", "Redo (Ctrl+Shift+Z)"),
            self.redo_asked,
        )

        buttons = QHBoxLayout()
        buttons.addWidget(self.copy_button)
        buttons.addWidget(self.paste_button)
        buttons.addWidget(self.apply_to_all_button)
        buttons.addStretch(1)
        buttons.addWidget(self.undo_button)
        buttons.addWidget(self.redo_button)
        buttons.addWidget(self.reset_button)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)
        root.addLayout(top)
        root.addWidget(self.adjust_card)
        root.addWidget(self.effects_card)
        root.addLayout(buttons)
        root.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        self.setMinimumWidth(WINDOW_WIDTH)

        self.show_picked(PickedState())

    def _effects_card(self) -> QWidget:
        """A switch for each effect, and the amount of those that have one."""

        self.switches: dict[str, QCheckBox] = {}
        defaults = VideoPicture()

        card_widget, card = self._card(
            #: heading over the switches for invert, grayscale, sepia and the rest
            translate("Video Parameters", "Effects")
        )

        for row, name in enumerate(EFFECT_FIELDS, start=1):
            title = picture_field_name(name)

            switch = QCheckBox(title, card_widget)
            switch.clicked.connect(lambda _checked, n=name: self._on_switch(n))
            card.addWidget(switch, row, 0)
            self.switches[name] = switch

            if name not in EFFECT_AMOUNTS:
                continue

            amount, minimum, maximum = EFFECT_AMOUNTS[name]
            self._value_row(
                card, row, amount, minimum, maximum, getattr(defaults, amount)
            )

        fit_fields(card_widget)

        return card_widget

    def _card(self, heading: str) -> tuple[QWidget, QGridLayout]:
        """A card of label, slider and box rows, under a heading."""

        card_widget = _Card(self)
        card = QGridLayout(card_widget)
        card.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        card.setHorizontalSpacing(10)
        card.setVerticalSpacing(8)
        card.setColumnStretch(1, 1)

        label = QLabel(heading, card_widget)
        set_secondary(label)
        card.addWidget(label, 0, 0, 1, 4)

        return card_widget, card

    def _value_row(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        minimum: int = PICTURE_MIN,
        maximum: int = PICTURE_MAX,
        default: int = 0,
    ) -> PictureSlider:
        """A value's slider, box and reset button, in the columns after its
        label."""

        title = picture_field_name(name)
        parent = card.parentWidget()

        slider = PictureSlider(title, parent, minimum, maximum, default)
        box = PictureValueBox(title, parent, minimum, maximum)

        reset = QToolButton(parent)
        reset.setIcon(QIcon.fromTheme("reset"))
        reset.setAutoRaise(True)
        reset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        reset.setToolTip(translate("Video Parameters", "Reset"))
        reset.setAccessibleName(translate("Video Parameters", "Reset"))
        reset.setEnabled(False)

        slider.value_changed.connect(lambda value, n=name: self._take_value(n, value))
        box.valueChanged.connect(lambda value, n=name: self._take_value(n, value))
        reset.clicked.connect(lambda _checked, n=name: self._take_value(n, default))

        card.addWidget(slider, row, 1)
        card.addWidget(box, row, 2)
        card.addWidget(reset, row, 3)

        self.sliders[name] = slider
        self.boxes[name] = box
        self.resets[name] = reset
        self._defaults[name] = default

        return slider

    def _tool_button(self, icon: str, tip: str, signal) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(QIcon.fromTheme(icon))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.clicked.connect(signal)
        return button

    def _button(self, text: str, tip: str, signal) -> QPushButton:
        button = QPushButton(text, self)
        button.setToolTip(tip)
        button.setAutoDefault(False)
        button.clicked.connect(signal)
        return button

    def show_map(self, boxes: list[MapBox], aspect: float, names: dict, picked: set):
        self.map.set_map(boxes, aspect, names, picked)
        self.pick_all_button.setEnabled(bool(boxes) and len(picked) < len(boxes))

    def show_picked(self, state: PickedState):
        self.title.set_full_text(state.title)
        self.detail.set_full_text(state.detail)
        self.detail.setVisible(bool(state.detail))

        is_any_mixed = False

        for name in ADJUST_FIELDS:
            values = state.values.get(name, [])
            self.sliders[name].set_values(values)
            self.boxes[name].set_values(values)
            is_mixed = len(set(values)) > 1
            is_any_mixed = is_any_mixed or is_mixed
            # a changed one stands out
            set_secondary(self.labels[name], not is_mixed and not any(values))
            self._show_available(
                name in state.unavailable,
                self.labels[name],
                self.sliders[name],
                self.boxes[name],
            )
            self._sync_reset(name, values)

        for name in EFFECT_FIELDS:
            is_any_mixed = self._show_effect(name, state) or is_any_mixed

        self.adjust_card.setEnabled(state.has_videos)
        self.effects_card.setEnabled(state.has_videos)
        self.mixed_note.setVisible(is_any_mixed)

        self.copy_button.setEnabled(state.can_copy)
        self._show_why_one(state.count > 1)
        self.paste_button.setEnabled(state.can_paste)
        self.apply_to_all_button.setEnabled(state.can_apply_to_all)
        self.reset_button.setEnabled(state.has_videos)
        self.undo_button.setEnabled(state.can_undo)
        self.redo_button.setEnabled(state.can_redo)

    def _show_why_one(self, is_several: bool):
        """With several picked, Copy and Apply to All greyed out, and why."""

        if is_several:
            copy_tip = translate(
                "Video Parameters", "Pick one video to copy its settings"
            )
            apply_tip = translate(
                "Video Parameters", "Pick one video to give its settings to all"
            )
        else:
            copy_tip = translate("Video Parameters", "Copy this picture's settings")
            apply_tip = translate("Video Parameters", "Give every video these settings")

        self.copy_button.setToolTip(copy_tip)
        self.apply_to_all_button.setToolTip(apply_tip)

    def _show_effect(self, name: str, state: PickedState) -> bool:
        """Whether the videos picked differ in it."""

        values = state.values.get(name, [])
        is_mixed = len(set(values)) > 1
        is_unavailable = name in state.unavailable

        switch = self.switches[name]
        switch.setTristate(is_mixed)
        if is_mixed:
            switch.setCheckState(Qt.CheckState.PartiallyChecked)
        else:
            switch.setChecked(any(values))

        if name not in EFFECT_AMOUNTS:
            self._show_available(is_unavailable, switch)
            return is_mixed

        amount = EFFECT_AMOUNTS[name][0]
        amounts = state.values.get(amount, [])
        slider = self.sliders[amount]
        box = self.boxes[amount]

        slider.set_values(amounts)
        box.set_values(amounts)

        self._show_available(is_unavailable, switch, slider, box)
        # the amount of an effect off is kept, greyed out
        is_on = any(values) and not is_unavailable
        slider.setEnabled(is_on)
        box.setEnabled(is_on)
        self._sync_reset(amount, amounts)

        return is_mixed or len(set(amounts)) > 1

    @staticmethod
    def _show_available(is_unavailable: bool, *widgets):
        tip = (
            translate("Video Parameters", "Not with this video driver")
            if is_unavailable
            else ""
        )

        for widget in widgets:
            widget.setEnabled(not is_unavailable)
            widget.setToolTip(tip)

    def _on_switch(self, name: str):
        """Half ticked, a click turns it on for all of them."""

        switch = self.switches[name]
        is_on = switch.checkState() != Qt.CheckState.Unchecked
        switch.setTristate(False)
        switch.setChecked(is_on)

        self.effect_set.emit(name, is_on)

    def _take_value(self, name: str, value: int):
        """Set by its slider, its box or its reset: the others follow."""

        self.sliders[name].set_values([value])
        self.boxes[name].set_values([value])
        self._sync_reset(name, [value])
        self.value_set.emit(name, value)

    def _sync_reset(self, name: str, values: list[int]):
        """Its reset can be clicked where a video picked has it changed."""

        is_changed = any(value != self._defaults[name] for value in values)
        self.resets[name].setEnabled(self.sliders[name].isEnabled() and is_changed)

    def _own_key(self, event: QKeyEvent):
        """What a key does in the window, None for one it leaves alone.

        Not shortcuts: with a tool window of the player active, Qt keeps the
        player's shortcuts working, and one of them on the same key (Ctrl+Z
        is Undo Grid Change) would take it. A key the window has is claimed
        as it is pressed instead, before shortcuts are looked for (event).
        """

        if event.key() == Qt.Key.Key_Escape:
            return self.close
        if event.matches(QKeySequence.StandardKey.SelectAll):
            return self.pick_all_asked.emit
        if event.matches(QKeySequence.StandardKey.Undo):
            return self.undo_asked.emit
        # on Windows, Redo is Ctrl+Y alone
        if event.matches(QKeySequence.StandardKey.Redo) or QKeySequence(
            event.keyCombination()
        ) == QKeySequence("Ctrl+Shift+Z"):
            return self.redo_asked.emit
        return None

    def event(self, event):
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and self._own_key(event) is not None
        ):
            event.accept()
            return True

        return super().event(event)

    def keyPressEvent(self, event):
        action = self._own_key(event)
        if action is None:
            super().keyPressEvent(event)
            return

        action()

    def closeEvent(self, event):
        self.closed.emit()
        super().closeEvent(event)
