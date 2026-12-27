"""Each video's own value, in the Video Parameters window: a button at the
end of a number row opens a panel under it, with a slider, a box and a reset
for each video picked, by its number on the map and its name. Shown only
with two or more picked; one row open at a time.

The row's own slider stays as it is: one value for all. The panel's Shift
moves them all by the same amount instead, each stopping at its own end: it
shows how far, "±0" at rest, and springs back to the middle once let go.
An effect's amount has a box beside each video's slider, to turn it on;
the volume a mute button, a muted video's slider dimmed.
"""

from dataclasses import dataclass
from itertools import pairwise

from PyQt6.QtCore import QObject, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QMouseEvent, QPainter, QPaintEvent, QWheelEvent
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import (
    CheckBox,
    MuteButton,
    OneLineLabel,
    PictureSlider,
    PictureValueBox,
    card_reset_button,
    come_into_view,
    show_only,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import bold, translate
from gridplayer.widgets.settings_controls import (
    CARD_RADIUS,
    fit_fields,
    is_dark,
    theme_color,
)

# the column of the button, after a row's reset
BUTTON_COLUMN = 4
# the most videos shown at once, half of one more: the rest scroll, the
# window not made taller by them
SHOWN_VIDEOS = 6
# its slider's row over it, kept in view with it
ROW_ABOVE = 40
# the panel's columns: the video, its slider, its box and its reset
PANEL_COLUMNS = 5

PANEL_PADDING = 8
# the video's number and name
NAME_WIDTH = 96
# the panel's fill, darker or lighter than the card it is on
PANEL_SHADE = 104


class _RowsScroll(QScrollArea):
    """The videos' rows, with the thin bar of the window's style sheet: the
    wheel over them scrolls them alone, and stays with them at their ends,
    where they scroll at all; not on to the page."""

    def __init__(self, rows: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidget(rows)
        self.viewport().setAutoFillBackground(False)
        rows.setAutoFillBackground(False)

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.verticalScrollBar().maximum() > 0:
            super().wheelEvent(event)
            event.accept()
        else:
            event.ignore()


@dataclass(frozen=True)
class EachVideo:
    """A video picked, as its panel row shows it."""

    video_id: object
    number: int
    name: str
    value: int
    minimum: int
    maximum: int
    # an effect's amount: whether the effect is on, None for a value of its own
    is_on: bool | None = None
    # the volume: whether it is muted, None for another value
    is_muted: bool | None = None
    # its player can't change it
    is_unavailable: bool = False


def _is_on(video: EachVideo) -> bool:
    """Its value can be changed: its player can, and an effect is on."""

    return not video.is_unavailable and video.is_on is not False


def _toggle_kind(videos: list[EachVideo]) -> str | None:
    """What is before each slider: an effect's switch, the volume's mute
    button, or nothing."""

    if any(video.is_on is not None for video in videos):
        return "switch"
    if any(video.is_muted is not None for video in videos):
        return "mute"
    return None


class EachButton(QToolButton):
    """Opens and closes a row's panel: Space too, as it takes the focus by
    Tab."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        tip = translate("Video Parameters", "A slider for each picked video")
        self.setIcon(QIcon.fromTheme("params-each"))
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip(tip)
        self.setAccessibleName(
            #: TITLE is a slider's name, as "Brightness"
            translate("Video Parameters", "{title} for each video").format(title=title)
        )


class _ShiftSlider(PictureSlider):
    """Moves them all from where they were as it was pressed, by how far it
    is dragged from there: a click alone moves nothing. Back to the middle
    once let go."""

    pressed = pyqtSignal()
    released = pyqtSignal()

    def __init__(self, name: str, parent: QWidget | None = None, step: int = 1) -> None:
        super().__init__(name, parent, step=step)
        self._pressed_at = 0

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return

        self._is_pressed = True
        self._pressed_at = self._value_at(event.position().x())
        self.pressed.emit()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_pressed:
            offset = self._value_at(event.position().x()) - self._pressed_at
            self._set_by_viewer(offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        was_pressed = self._is_pressed
        super().mouseReleaseEvent(event)
        if was_pressed:
            self.released.emit()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Not back to the middle: it is there."""


class EachPanel(QWidget):
    """A slider for each video picked, and Shift over them."""

    # their values, by video id: one video's, or all of them shifted
    values_set = pyqtSignal(object)
    # an effect turned on or off, or muted or not: by video id
    toggles_set = pyqtSignal(object)

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        default: int = 0,
        unit: str = "",
        is_signed: bool = True,
        step: int = 1,
        decimals: int = 0,
        is_log: bool = False,
        box_type: type[PictureValueBox] = PictureValueBox,
        has_reset: bool = True,
    ) -> None:
        super().__init__(parent)

        self._title = title
        # each video's box: a number, or a time
        self._box_type = box_type
        self._has_reset = has_reset
        self._default = default
        self._unit = unit
        self._is_signed = is_signed
        # a speed: in hundredths, its sliders on a log scale
        self._decimals = decimals
        self._is_log = is_log
        # how far the sliders go, where a box goes further: a delay
        self._slider_range: tuple[int, int] | None = None
        self._step = step

        self._videos: list[EachVideo] = []
        # each video's value as Shift was pressed
        self._base: dict[object, int] | None = None

        self.sliders: dict[object, PictureSlider] = {}
        self.boxes: dict[object, PictureValueBox] = {}
        self.resets: dict[object, QToolButton] = {}
        # before each slider: an effect's switch, or the volume's mute
        self.toggles: dict[object, CheckBox | MuteButton] = {}
        self._toggle_kind: str | None = None
        self._names: dict[object, OneLineLabel] = {}
        self._row_widgets: list[QWidget] = []

        #: a slider moving every picked video's value by the same amount
        shift_title = translate("Video Parameters", "Shift")
        self.shift_label = QLabel(shift_title, self)
        bold(self.shift_label)
        self.shift_slider = _ShiftSlider(shift_title, self, step)
        self.shift_slider.setToolTip(
            translate("Video Parameters", "Move them all by the same amount")
        )
        self.shift_slider.pressed.connect(self._take_base)
        self.shift_slider.released.connect(self._let_go)
        self.shift_slider.value_changed.connect(self._shift)
        self.shift_text = QLabel(self)
        self.shift_text.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self._show_shift(0)

        # in the columns of the rows under it (_align_shift)
        self._top = top = QGridLayout()
        top.setHorizontalSpacing(8)
        top.setColumnMinimumWidth(0, NAME_WIDTH)
        top.setColumnStretch(2, 1)
        top.addWidget(self.shift_label, 0, 0)
        top.addWidget(self.shift_slider, 0, 2)
        top.addWidget(self.shift_text, 0, 3)

        self._rows_widget = QWidget()
        self._rows = QGridLayout(self._rows_widget)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setHorizontalSpacing(8)
        self._rows.setVerticalSpacing(6)
        self._rows.setColumnStretch(2, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(
            PANEL_PADDING, PANEL_PADDING, PANEL_PADDING, PANEL_PADDING
        )
        root.setSpacing(6)
        root.addLayout(top)
        self._scroll = _RowsScroll(self._rows_widget, self)
        root.addWidget(self._scroll)

    # what it shows -------------------------------------------------------

    def set_default(self, default: int) -> None:
        """What a video's reset puts it back to: a new video's volume."""

        self._default = default
        for slider in self.sliders.values():
            slider.set_default(default)

    def set_slider_range(self, slider_range: tuple[int, int]) -> None:
        """How far the sliders go once shown again: a delay's widened for a
        value past their ends. Not while one is held: it would jump under
        the pointer."""

        is_held = self._base is not None or any(
            slider.is_pressed for slider in self.sliders.values()
        )
        if not is_held:
            self._slider_range = slider_range

    def _slider_range_of(self, video: EachVideo) -> tuple[int, int]:
        return self._slider_range or (video.minimum, video.maximum)

    def set_videos(self, videos: list[EachVideo]) -> bool:
        """The videos picked, in the map's order, as they are now. Whether
        its rows were made again, for others."""

        ids = [video.video_id for video in videos]
        is_new = ids != [
            video.video_id for video in self._videos
        ] or self._toggle_kind != _toggle_kind(videos)
        if is_new:
            self._make_rows(videos)

        self._videos = list(videos)

        span = max(
            (high - low for low, high in map(self._slider_range_of, videos)),
            default=0,
        )
        self.shift_slider.set_range(-span, span)
        # back to the middle, not while it is held: set_values waits
        self.shift_slider.set_values([0])

        for video in videos:
            self._show_video(video)

        self.shift_slider.setEnabled(any(_is_on(video) for video in videos))

        return is_new

    def _make_rows(self, videos: list[EachVideo]) -> None:
        for widget in self._row_widgets:
            self._rows.removeWidget(widget)
            # gone at once: deleted only once back in the event loop
            widget.hide()
            widget.deleteLater()
        self._row_widgets.clear()
        for widgets in (
            self.sliders,
            self.boxes,
            self.resets,
            self.toggles,
            self._names,
        ):
            widgets.clear()
        self._toggle_kind = _toggle_kind(videos)

        parent = self._rows_widget
        for row, video in enumerate(videos):
            video_id = video.video_id

            names = QWidget(parent)
            number = QLabel(str(video.number), names)
            bold(number)
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setMinimumWidth(18)
            name = OneLineLabel(names)
            name.set_full_text(video.name)
            set_secondary(name)

            #: NUMBER is the video's on the map, TITLE a slider's name, as "Brightness"
            accessible = translate(
                "Video Parameters", "Video {number}, {title}"
            ).format(number=video.number, title=self._title)

            slider = PictureSlider(
                accessible,
                parent,
                *self._slider_range_of(video),
                self._default,
                self._step,
                is_log=self._is_log,
            )
            slider.value_changed.connect(
                lambda value, v=video_id: self._set_one(v, value)
            )
            box = self._box_type(
                accessible,
                parent,
                video.minimum,
                video.maximum,
                unit=self._unit,
                is_signed=self._is_signed,
                decimals=self._decimals,
            )
            box.setSingleStep(self._step)
            box.valueChanged.connect(lambda value, v=video_id: self._set_one(v, value))

            names_row = QGridLayout(names)
            names_row.setContentsMargins(0, 0, 0, 0)
            names_row.setHorizontalSpacing(6)
            names_row.setColumnStretch(1, 1)
            names_row.addWidget(number, 0, 0)
            names_row.addWidget(name, 0, 1)
            names.setFixedWidth(NAME_WIDTH)

            row_widgets = [names, slider, box]
            self._rows.addWidget(names, row, 0)
            toggle = self._make_toggle(video, accessible)
            if toggle is not None:
                self._rows.addWidget(toggle, row, 1)
                self.toggles[video_id] = toggle
                row_widgets.append(toggle)
            self._rows.addWidget(slider, row, 2)
            self._rows.addWidget(box, row, 3)
            if self._has_reset:
                reset = card_reset_button(
                    parent,
                    translate("Video Parameters", "Reset"),
                    lambda v=video_id: self._set_one(v, self._default),
                )
                self._rows.addWidget(reset, row, 4)
                self.resets[video_id] = reset
                row_widgets.append(reset)

            self.sliders[video_id] = slider
            self.boxes[video_id] = box
            self._names[video_id] = name
            self._row_widgets.extend(row_widgets)

        fit_fields(self._rows_widget)
        self._fit_height(len(videos))
        self._align_shift(len(videos))

    def _make_toggle(
        self, video: EachVideo, accessible: str
    ) -> CheckBox | MuteButton | None:
        video_id = video.video_id
        parent = self._rows_widget

        if self._toggle_kind == "switch":
            switch = CheckBox(parent=parent)
            switch.setAccessibleName(accessible)
            switch.clicked.connect(
                lambda on, v=video_id: self.toggles_set.emit({v: on})
            )
            return switch

        if self._toggle_kind == "mute":
            #: NUMBER is the cell's on the map
            mute_name = translate("Video Parameters", "Mute cell {number}")
            mute = MuteButton(mute_name.format(number=video.number), parent)
            mute.muted_set.connect(
                lambda muted, v=video_id: self.toggles_set.emit({v: muted})
            )
            return mute

        return None

    def _fit_height(self, count: int) -> None:
        """As tall as its rows, up to SHOWN_VIDEOS and half of one more.
        From the controls' sizes: the rows aren't laid out while hidden."""

        if not self.boxes:
            self._scroll.setFixedHeight(0)
            return

        row = max(
            widget.sizeHint().height()
            for widgets in (self.sliders, self.boxes, self.resets, self.toggles)
            for widget in list(widgets.values())[:1]
        )
        spacing = self._rows.verticalSpacing()
        shown = min(count, SHOWN_VIDEOS)
        height = shown * row + (shown - 1) * spacing
        if count > SHOWN_VIDEOS:
            # to say there is more
            height += spacing + row // 2
        self._scroll.setFixedHeight(height)

    def _align_shift(self, count: int) -> None:
        """Shift's slider over the videos' sliders, its amount over their
        boxes."""

        if not self.boxes:
            return

        # its row has nothing in the switch's and the reset's columns, which
        # take no spacing then: theirs is added to their width
        top = self._top
        spacing = self._rows.horizontalSpacing()
        top.setHorizontalSpacing(spacing)

        before = next(iter(self.toggles.values()), None)
        top.setColumnMinimumWidth(
            1, 0 if before is None else before.sizeHint().width() + spacing
        )
        top.setColumnMinimumWidth(3, next(iter(self.boxes.values())).width())

        first_reset = next(iter(self.resets.values()), None)
        reset = 0 if first_reset is None else first_reset.sizeHint().width() + spacing
        if count > SHOWN_VIDEOS:
            reset += self._scroll.verticalScrollBar().sizeHint().width()
        top.setColumnMinimumWidth(4, reset)

    def come_into_view(self) -> None:
        """The page it is on scrolled to show it all, its row with it, or
        as much as fits from its row down."""

        come_into_view(self, ROW_ABOVE)

    def chain_focus(self, button: QWidget) -> None:
        """Tab from its button to Shift, then through each video's slider
        and box, in the map's order; on to what came after the button."""

        chain = [button, self.shift_slider]
        for video_id, slider in self.sliders.items():
            if video_id in self.toggles:
                chain.append(self.toggles[video_id])
            chain.extend((slider, self.boxes[video_id]))

        # each put after the one before it, from the button on
        for first, second in pairwise(chain):
            QWidget.setTabOrder(first, second)

    def _show_video(self, video: EachVideo) -> None:
        video_id = video.video_id
        slider = self.sliders[video_id]
        box = self.boxes[video_id]

        slider.set_range(*self._slider_range_of(video))
        box.set_range(video.minimum, video.maximum)
        slider.set_values([video.value])
        box.set_values([video.value])

        self._names[video_id].set_full_text(video.name)

        tip = (
            translate("Video Parameters", "Not with this video driver")
            if video.is_unavailable
            else ""
        )
        is_on = _is_on(video)
        # nowhere to go: an offset of a video not zoomed in
        can_move = video.minimum < video.maximum
        for widget in (slider, box):
            widget.setEnabled(is_on and can_move)
            # kept up four times a second, its times changing as they play
            if widget.toolTip() != tip:
                widget.setToolTip(tip)

        toggle = self.toggles.get(video_id)
        if isinstance(toggle, MuteButton):
            toggle.set_values([bool(video.is_muted)])
            slider.set_dimmed(bool(video.is_muted))
        elif toggle is not None:
            toggle.setChecked(bool(video.is_on))
            toggle.setEnabled(not video.is_unavailable)
            toggle.setToolTip(tip)

        if video_id in self.resets:
            self.resets[video_id].setEnabled(is_on and video.value != self._default)

    def _show_shift(self, offset: int) -> None:
        if offset:
            text = self._box_type.offset_text(offset, self._unit, self._decimals)
        else:
            text = "±0" + self._unit
        self.shift_text.setText(text)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = theme_color(self, "base")
        fill = base.lighter(PANEL_SHADE) if is_dark(self) else base.darker(PANEL_SHADE)
        painter.setPen(QColor(Qt.GlobalColor.transparent))
        painter.setBrush(fill)
        painter.drawRoundedRect(QRectF(self.rect()), CARD_RADIUS, CARD_RADIUS)

    # what it does --------------------------------------------------------

    def _set_one(self, video_id: object, value: int) -> None:
        self.sliders[video_id].set_values([value])
        self.boxes[video_id].set_values([value])
        self.values_set.emit({video_id: value})

    def _take_base(self) -> None:
        self._base = self._values_now()

    def _values_now(self) -> dict[object, int]:
        """Each video's, of those that can be changed."""

        return {video.video_id: video.value for video in self._videos if _is_on(video)}

    def _shift(self, offset: int) -> None:
        """Each moved by it from where it was, held to its own ends. A key or
        a turn of the wheel moves them once, and Shift springs back."""

        is_once = self._base is None
        base = self._values_now() if self._base is None else self._base

        values = {}
        for video in self._videos:
            if video.video_id not in base:
                continue
            value = base[video.video_id] + offset
            values[video.video_id] = min(max(value, video.minimum), video.maximum)

        if is_once:
            self._let_go()
        else:
            self._show_shift(offset)

        if values:
            self.values_set.emit(values)

    def _let_go(self) -> None:
        self._base = None
        self.shift_slider.set_values([0])
        self._show_shift(0)


class EachRows(QObject):
    """The rows of a page that open a panel each: one open at a time."""

    # a value set for some of the videos picked: its name, and the values
    # by video id
    values_set = pyqtSignal(str, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.buttons: dict[str, EachButton] = {}
        self.panels: dict[str, EachPanel] = {}
        # the videos each would show: given to it only while it is open, a
        # closed one neither made again nor kept up
        self._videos: dict[str, list[EachVideo]] = {}

    def add(
        self,
        card: QGridLayout,
        row: int,
        name: str,
        title: str,
        default: int = 0,
        unit: str = "",
        is_signed: bool = True,
        toggle: str | None = None,
        step: int = 1,
        panel_row: int | None = None,
        decimals: int = 0,
        is_log: bool = False,
        box_type: type[PictureValueBox] = PictureValueBox,
        has_reset: bool = True,
        button_column: int = BUTTON_COLUMN,
    ) -> EachPanel:
        """A button at the end of a row, its panel in the row under it, or
        in panel_row; toggle the name of what is before each slider, an
        effect's switch or the volume's mute."""

        parent = card.parentWidget()

        button = EachButton(title, parent)
        button.hide()
        button.toggled.connect(lambda on: self._toggle(name, on))
        card.addWidget(button, row, button_column)

        panel = EachPanel(
            title,
            parent,
            default,
            unit,
            is_signed,
            step,
            decimals,
            is_log,
            box_type=box_type,
            has_reset=has_reset,
        )
        panel.hide()
        panel.values_set.connect(lambda values: self.values_set.emit(name, values))
        if toggle is not None:
            panel.toggles_set.connect(
                lambda values: self.values_set.emit(toggle, values)
            )
        card.addWidget(
            panel, row + 1 if panel_row is None else panel_row, 0, 1, PANEL_COLUMNS
        )

        self.buttons[name] = button
        self.panels[name] = panel

        return panel

    def show_videos(
        self, name: str, videos: list[EachVideo], is_enabled: bool = True
    ) -> None:
        """Its button shown with two or more picked; its panel, open, as
        they are."""

        button = self.buttons[name]
        panel = self.panels[name]

        self._videos[name] = videos
        is_several = len(videos) > 1
        if (not is_several or not is_enabled) and button.isChecked():
            button.setChecked(False)
        button.setEnabled(is_enabled)

        if is_several and button.isChecked() and panel.set_videos(videos):
            panel.chain_focus(button)

        show_only({button: is_several, panel: is_several and button.isChecked()})

    def _toggle(self, name: str, is_open: bool) -> None:
        if is_open:
            for other, button in self.buttons.items():
                if other != name and button.isChecked():
                    button.blockSignals(True)
                    button.setChecked(False)
                    button.blockSignals(False)
                    self.panels[other].hide()

        if is_open:
            self.panels[name].set_videos(self._videos.get(name, []))
        show_only({self.panels[name]: is_open})
        if is_open:
            self.panels[name].chain_focus(self.buttons[name])
            # laid out by show_only: where it is, known
            self.panels[name].come_into_view()
