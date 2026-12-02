"""The View and Zoom pages of the Video Parameters window: how the picked
videos' pictures are shown in their cells. On View, the track shown, how it
fits its cell, its shape, turn and crop; on Zoom, its zoom and where it
stands. Changed as it is set, for all the videos picked.

Crop's margins and the offset are in the pixels of each video's frame, as
the menu's steps are: with several videos picked, a box gives them all the
same number, each held within its own frame. The previews are drawn for the
first video picked.
"""

from dataclasses import dataclass, field

from PyQt6.QtCore import QEvent, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    Card,
    CheckBox,
    PictureSlider,
    PictureValueBox,
    card_reset_button,
    heading_reset,
    new_card,
    show_check,
    show_only,
    take_check,
)
from gridplayer.dialogs.video_parameters_each import EachRows, EachVideo
from gridplayer.params.settings_fields.choices import cell_view_modes, transforms
from gridplayer.params.static import (
    ASPECT_RATIO_PRESETS,
    CROP_RATIO_PRESETS,
    MAX_SCALE,
    MIN_SCALE,
    NO_CROP_RATIO,
    OWN_ASPECT_RATIO,
    VideoAnchor,
    VideoCellViewMode,
    VideoCrop,
    VideoShift,
    VideoTransform,
)
from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate
from gridplayer.widgets.settings_controls import (
    SegmentedChoice,
    ToggleBox,
    fit_fields,
)

# the choices of the shape and the crop that aren't a shape: as the video
# is, its list's (an empty one, as the model has it), none, or its margins
OWN_CHOICE = OWN_ASPECT_RATIO
LIST_CHOICE = ""
OFF_CHOICE = NO_CROP_RATIO
CUSTOM_CHOICE = "custom"

# the video track's choice of none: the picture off
NO_TRACK = -1

# zoom, in percent
ZOOM_MIN = round(MIN_SCALE * 100)
ZOOM_MAX = round(MAX_SCALE * 100)

# a frame whose size isn't known yet: as far as a margin goes
MARGIN_FALLBACK = 9999

# the margins set as one where linked: "across" and "down"
PAIR_MARGINS = {"across": ("left", "right"), "down": ("top", "bottom")}
MARGIN_PAIRS = {
    margin: pair for pair, margins in PAIR_MARGINS.items() for margin in margins
}

PREVIEW_HEIGHT = 96
CROP_PREVIEW_WIDTH = 176

# where each alignment's button is, row and column, as it is in the cell
ANCHOR_CELLS = {
    VideoAnchor.TOP_LEFT: (0, 0),
    VideoAnchor.TOP: (0, 1),
    VideoAnchor.TOP_RIGHT: (0, 2),
    VideoAnchor.LEFT: (1, 0),
    VideoAnchor.CENTER: (1, 1),
    VideoAnchor.RIGHT: (1, 2),
    VideoAnchor.BOTTOM_LEFT: (2, 0),
    VideoAnchor.BOTTOM: (2, 1),
    VideoAnchor.BOTTOM_RIGHT: (2, 2),
}

ANCHOR_ICON_SIZE = 20

# the turns offered, clockwise
TURNS = (0, 90, 180, 270)
# the flips of the picture as it is shown, once turned
FLIP_ACROSS = "across"
FLIP_UP_DOWN = "up_down"

# each transform as a turn, then a flip of the picture so turned, as the
# drivers make them (see utils/screenshots.py)
TRANSFORM_PARTS = {
    VideoTransform.NONE: (0, None),
    VideoTransform.ROTATE_90: (90, None),
    VideoTransform.ROTATE_180: (180, None),
    VideoTransform.ROTATE_270: (270, None),
    VideoTransform.HFLIP: (0, FLIP_ACROSS),
    VideoTransform.VFLIP: (0, FLIP_UP_DOWN),
    VideoTransform.TRANSPOSE: (90, FLIP_ACROSS),
    VideoTransform.ANTITRANSPOSE: (90, FLIP_UP_DOWN),
}
_TRANSFORMS = {parts: transform for transform, parts in TRANSFORM_PARTS.items()}

# the ways to fit a cell, in the order offered
VIEW_MODES = (VideoCellViewMode.FIT, VideoCellViewMode.FILL, VideoCellViewMode.STRETCH)


def transform_of(turn: int, flip: str | None) -> VideoTransform:
    """The transform of a turn, then a flip of what is turned."""

    turn %= 360

    if flip is not None and turn >= 180:
        # flipped one way after half a turn is flipped the other way
        turn -= 180
        flip = FLIP_UP_DOWN if flip == FLIP_ACROSS else FLIP_ACROSS

    return _TRANSFORMS[(turn, flip)]


def turned(transform: VideoTransform, turn: int) -> VideoTransform:
    """Turned so, flipped as it was."""

    return transform_of(turn, TRANSFORM_PARTS[transform][1])


def flipped_parts(turn: int, was: str | None, flip: str) -> tuple[int, str | None]:
    """Flipped that way once more: back, where it was flipped so; turned
    half round, where it was flipped the other way."""

    if was is None:
        return turn, flip
    if was == flip:
        return turn, None
    return (turn + 180) % 360, None


def flipped(transform: VideoTransform, flip: str) -> VideoTransform:
    return transform_of(*flipped_parts(*TRANSFORM_PARTS[transform], flip))


@dataclass
class CropFrame:
    """The first video's frame, for the crop's preview: its size, how wide
    and tall a pixel of it is on screen, and its margins."""

    size: tuple[int, int]
    pixel_shape: tuple[float, float]
    crop: VideoCrop


@dataclass
class ViewPicked:
    """What the View and Zoom pages show of the videos picked, each list one
    value for each video."""

    # the videos picked, by id: a choice of Custom stays while it is them
    key: tuple = ()
    # the one video's tracks, (id, name) each; none with several picked
    tracks: list[tuple[int, str]] = field(default_factory=list)
    track: list[int] = field(default_factory=list)
    view_mode: list[VideoCellViewMode] = field(default_factory=list)
    # OWN_CHOICE, LIST_CHOICE or a shape
    aspect: list[str] = field(default_factory=list)
    # LIST_CHOICE offered with this name: "16:9 (list)"; empty, not offered
    aspect_list_title: str = ""
    # OFF_CHOICE, LIST_CHOICE, CUSTOM_CHOICE or a shape
    crop: list[str] = field(default_factory=list)
    crop_list_title: str = ""
    # each margin, by its name: left, top, right, bottom
    margins: dict[str, list[int]] = field(default_factory=dict)
    # how far a margin goes, across and down: the smallest frame's
    margin_limits: tuple[int, int] = (MARGIN_FALLBACK, MARGIN_FALLBACK)
    transform: list[VideoTransform] = field(default_factory=list)
    zoom: list[int] = field(default_factory=list)
    zoom_to_cursor: list[bool] = field(default_factory=list)
    anchor: list[VideoAnchor] = field(default_factory=list)
    # the offset, "x" and "y", and how far each goes for any of them, and
    # for each video
    shift: dict[str, list[int]] = field(default_factory=dict)
    shift_ranges: dict[str, tuple[int, int]] = field(default_factory=dict)
    shift_each_ranges: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    # each video's number on the map and its name
    labels: list[tuple[int, str]] = field(default_factory=list)
    past_edges: list[bool] = field(default_factory=list)
    # the first video's, for the previews
    crop_frame: CropFrame | None = None
    # its cell's size, and where all of its picture is in it
    pane: tuple[int, int] = (0, 0)
    picture: tuple[float, float, float, float] | None = None


def _each_videos(picked: ViewPicked, values: list, ranges: list) -> list:
    """Each video's value, with how far it goes."""

    return [
        EachVideo(video_id, number, name, value, *value_range)
        for video_id, (number, name), value, value_range in zip(
            picked.key, picked.labels, values, ranges, strict=False
        )
    ]


def anchor_names() -> dict:
    """What the menu calls each alignment."""

    return {
        VideoAnchor.CENTER: translate("Alignment", "Center"),
        VideoAnchor.TOP: translate("Alignment", "Top"),
        VideoAnchor.BOTTOM: translate("Alignment", "Bottom"),
        VideoAnchor.LEFT: translate("Alignment", "Left"),
        VideoAnchor.RIGHT: translate("Alignment", "Right"),
        VideoAnchor.TOP_LEFT: translate("Alignment", "Top Left"),
        VideoAnchor.TOP_RIGHT: translate("Alignment", "Top Right"),
        VideoAnchor.BOTTOM_LEFT: translate("Alignment", "Bottom Left"),
        VideoAnchor.BOTTOM_RIGHT: translate("Alignment", "Bottom Right"),
    }


def crop_sizes(frame: CropFrame) -> tuple[tuple[int, int], tuple[int, int]]:
    """The picture's size on screen, whole and cropped."""

    width, height = frame.size
    unit_x, unit_y = frame.pixel_shape
    crop = frame.crop

    whole = (round(width * unit_x), round(height * unit_y))
    cropped = (
        round(max(width - crop.Left - crop.Right, 0) * unit_x),
        round(max(height - crop.Top - crop.Bottom, 0) * unit_y),
    )

    return whole, cropped


def _one(values: list):
    """The value they all have, None where they differ or there are none."""

    return values[0] if values and len(set(values)) == 1 else None


class ChoiceBox(QComboBox):
    """One of a few choices, each with a key; empty where the videos picked
    have different ones. Only a choice the viewer makes is said."""

    chosen = pyqtSignal(object)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)

        self._keys: list = []

        self.setPlaceholderText(MIXED_TEXT)
        self.setAccessibleName(name)
        # not by the wheel: picked from, it keeps the focus, and the page
        # scrolled later over it would change it; a slider wants the wheel,
        # a list hardly ever
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.activated.connect(lambda index: self.chosen.emit(self._keys[index]))

    def wheelEvent(self, event):
        # the page's, to scroll
        event.ignore()

    def set_choices(self, choices: list[tuple]):
        """(key, text) for each: not changed while its list is open."""

        if self.view().isVisible():
            return

        if [key for key, _text in choices] == self._keys and all(
            self.itemText(n) == text for n, (_key, text) in enumerate(choices)
        ):
            return

        self.blockSignals(True)
        self.clear()
        self._keys = [key for key, _text in choices]
        for _key, text in choices:
            self.addItem(text)
        self.blockSignals(False)

    def set_values(self, values: list):
        if self.view().isVisible():
            return

        is_one = len(set(values)) == 1 and values[0] in self._keys
        index = self._keys.index(values[0]) if is_one else -1

        if index != self.currentIndex():
            self.blockSignals(True)
            self.setCurrentIndex(index)
            self.blockSignals(False)


class Choices(SegmentedChoice):
    """A row of buttons for a few choices, each with a key; none on where
    the videos picked have different ones. Only a choice the viewer makes
    is said."""

    chosen = pyqtSignal(object)

    def __init__(self, name: str, choices: list[tuple], parent=None):
        super().__init__(parent)

        self._keys = [key for key, _text in choices]
        for key, text in choices:
            self.addItem(text, key)

        self.setAccessibleName(name)
        self.set_values([])
        self.currentIndexChanged.connect(self._on_index)

    def set_values(self, values: list):
        one = _one(values)
        index = self._keys.index(one) if one in self._keys else -1

        self.blockSignals(True)
        self.setCurrentIndex(index)
        self.blockSignals(False)

    def _on_index(self, index: int):
        if index >= 0:
            self.chosen.emit(self._keys[index])


class _PreviewButton(ToggleBox):
    """Shows a preview, or hides it: filled in while it is shown, as a
    button of a row of choices is."""

    icon_size = 14

    def __init__(self, parent=None):
        super().__init__(
            #: a button that shows or hides a small picture of the change
            translate("Video Parameters", "Preview"),
            QIcon.fromTheme("preview"),
        )
        self.setParent(parent)


class CropPreview(QWidget):
    """The frame, shaded where it is cut away."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setFixedSize(CROP_PREVIEW_WIDTH, PREVIEW_HEIGHT)

        self.frame_size = (0, 0)
        self.edges = (0.0, 0.0, 0.0, 0.0)

    def set_crop(self, frame: CropFrame | None):
        if frame is None:
            frame_size, edges = (0, 0), (0.0, 0.0, 0.0, 0.0)
        else:
            frame_size = crop_sizes(frame)[0]
            unit_x, unit_y = frame.pixel_shape
            crop = frame.crop
            # each margin on the side it is named for, a frame pixel just
            # isn't always square
            edges = (
                crop.Left * unit_x,
                crop.Top * unit_y,
                crop.Right * unit_x,
                crop.Bottom * unit_y,
            )

        if (frame_size, edges) != (self.frame_size, self.edges):
            self.frame_size, self.edges = frame_size, edges
            self.update()

    def paintEvent(self, _event):
        frame_w, frame_h = self.frame_size
        if not frame_w or not frame_h:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        margin = 2
        scale = min(
            (self.width() - margin * 2) / frame_w,
            (self.height() - margin * 2) / frame_h,
        )
        if scale <= 0:
            return

        width, height = frame_w * scale, frame_h * scale
        x0 = margin
        y0 = (self.height() - height) / 2

        painter.setPen(QPen(self.palette().mid(), 1))
        painter.setBrush(self.palette().base())
        painter.drawRect(QRectF(x0, y0, width, height))

        left, top, right, bottom = (
            min(edge * scale, whole)
            for edge, whole in zip(self.edges, (width, height, width, height))
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 130))
        if left > 0:
            painter.drawRect(QRectF(x0, y0, left, height))
        if right > 0:
            painter.drawRect(QRectF(x0 + width - right, y0, right, height))
        if top > 0:
            painter.drawRect(QRectF(x0, y0, width, top))
        if bottom > 0:
            painter.drawRect(QRectF(x0, y0 + height - bottom, width, bottom))

        kept_w = max(width - left - right, 0)
        kept_h = max(height - top - bottom, 0)
        if kept_w > 0 and kept_h > 0:
            painter.setPen(QPen(self.palette().text(), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(x0 + left, y0 + top, kept_w, kept_h))


class PositionPreview(QWidget):
    """The cell, and all of the picture where it is."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setFixedHeight(PREVIEW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self.pane = (0, 0)
        self.picture: QRectF | None = None

    def set_layout(self, pane: tuple[int, int], picture):
        picture = QRectF(*picture) if picture is not None else None

        if (pane, picture) != (self.pane, self.picture):
            self.pane, self.picture = pane, picture
            self.update()

    def paintEvent(self, _event):
        pane_w, pane_h = self.pane
        if pane_w <= 0 or pane_h <= 0:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        margin = 4
        pane = QRectF(0, 0, pane_w, pane_h)
        picture = self.picture

        # all of both, the picture being bigger than the cell or out of it
        drawn = pane.united(picture) if picture is not None else pane

        scale = min(
            (self.width() - margin * 2) / drawn.width(),
            (self.height() - margin * 2) / drawn.height(),
        )
        if scale <= 0:
            return

        x0 = (self.width() - drawn.width() * scale) / 2 - drawn.x() * scale
        y0 = (self.height() - drawn.height() * scale) / 2 - drawn.y() * scale

        def on_canvas(rect: QRectF) -> QRectF:
            return QRectF(
                x0 + rect.x() * scale,
                y0 + rect.y() * scale,
                rect.width() * scale,
                rect.height() * scale,
            )

        pane_rect = on_canvas(pane)

        # black where the picture leaves the cell, as it is on screen
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Qt.GlobalColor.black))
        painter.drawRect(pane_rect)

        if picture is not None:
            picture_rect = on_canvas(picture)

            painter.setPen(QPen(self.palette().mid(), 1))
            painter.setBrush(self.palette().base())
            painter.drawRect(picture_rect)

            # shaded where it is past the cell, not on show
            past = QPainterPath()
            past.addRect(picture_rect)
            inside = QPainterPath()
            inside.addRect(pane_rect)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 130))
            painter.drawPath(past.subtracted(inside))

        painter.setPen(QPen(self.palette().text(), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(pane_rect)


def anchor_pixmap(anchor: VideoAnchor, color: QColor) -> QPixmap:
    """A cell with a picture against the side or corner it is aligned to."""

    size = ANCHOR_ICON_SIZE

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    painter.setPen(QPen(color, 1))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(0.5, 0.5, size - 1, size - 1))

    # small enough for its three places each way to be well apart
    row, col = ANCHOR_CELLS[anchor]
    inset = 2.5
    picture_w, picture_h = size * 0.4, size * 0.3
    room_w = size - 2 * inset - picture_w
    room_h = size - 2 * inset - picture_h

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawRect(
        QRectF(
            inset + room_w * col / 2,
            inset + room_h * row / 2,
            picture_w,
            picture_h,
        )
    )

    painter.end()

    return pixmap


class _Page(QWidget):
    """A page of cards, its labels in one column."""

    # one thing set for the videos picked: its name, and its value
    #   track: a track's id; view_mode, transform, anchor: one of them
    #   aspect, crop: a choice's key; turn: degrees; flip: FLIP_*
    #   left, top, right, bottom, x, y: pixels; zoom: percent
    #   across, down: pixels, both margins of the pair
    #   shift: a VideoShift
    #   past_edges, zoom_to_cursor: a bool
    view_set = pyqtSignal(str, object)
    # a card's reset: its key
    card_reset = pyqtSignal(str)

    def __init__(self, each: EachRows, parent=None):
        super().__init__(parent)

        # the window's rows that open a slider for each video: one open of
        # all of them
        self.each = each

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(12)

        self._labels: list[QLabel] = []
        self._cards: list[Card] = []
        # each card's reset, by its key
        self.card_resets: dict[str, QToolButton] = {}

        # what was shown last: shown again as a preview is switched
        self._picked = ViewPicked()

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

    def _label(
        self,
        card: QGridLayout,
        row: int,
        text: str,
        buddy: QWidget,
        alignment: Qt.AlignmentFlag | None = None,
    ):
        label = QLabel(text, card.parentWidget())
        label.setBuddy(buddy)
        if alignment is None:
            card.addWidget(label, row, 0)
        else:
            card.addWidget(label, row, 0, alignment)
        self._labels.append(label)

    @property
    def cards(self) -> list[Card]:
        return list(self._cards)

    def _align_labels(self):
        """The controls of all the cards in one column."""

        width = max(label.sizeHint().width() for label in self._labels)
        for card in self._cards:
            card.grid.setColumnMinimumWidth(0, width)
            fit_fields(card)

    def _on_check(self, box: QCheckBox, name: str):
        self.view_set.emit(name, take_check(box))

    def show_picked(self, picked: ViewPicked | None):
        """None where no video picked shows a picture."""

        self.setEnabled(picked is not None)
        self._picked = ViewPicked() if picked is None else picked
        self._show(self._picked)

    def _show(self, picked: ViewPicked):
        raise NotImplementedError


class ViewPage(_Page):
    """The View page: the track, the fit, the shape, the turn and the crop."""

    def __init__(self, each: EachRows, parent=None):
        super().__init__(each, parent)

        # the videos Custom was chosen for: their margins shown, none set yet
        self._custom_for: tuple | None = None
        # the turn and flip shown last, where they make the transform shown:
        # flipped across after half a turn is shown so, rather than as the
        # same flipped up and down unturned
        self._turn_shown: tuple[int, str | None] | None = None

        self._view_card()
        self._align_labels()

    def _view_card(self):
        """The track shown, how it fits its cell, and its shape."""

        card_widget, card = self._card(
            #: the page of a video's shape, turn and crop in its cell
            translate("Video Parameters", "View"),
            "view",
            translate("Video Parameters", "Reset the view"),
        )

        self.track_box = ChoiceBox(
            #: the video track shown
            translate("Video Parameters", "Track"),
            card_widget,
        )
        self.track_box.chosen.connect(lambda key: self.view_set.emit("track", key))
        # a track's long name cut short: it doesn't make the window wider
        self.track_box.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.track_box.setMinimumContentsLength(12)
        self._label(card, 1, self.track_box.accessibleName(), self.track_box)
        card.addWidget(self.track_box, 1, 1, 1, 3)

        names = cell_view_modes()
        self.view_mode_choice = Choices(
            #: how a video fits its cell: Fit, Fill or Stretch
            translate("Video Parameters", "View mode"),
            [(mode, names[mode]) for mode in VIEW_MODES],
            card_widget,
        )
        self.view_mode_choice.chosen.connect(
            lambda mode: self.view_set.emit("view_mode", mode)
        )
        self._label(
            card, 2, self.view_mode_choice.accessibleName(), self.view_mode_choice
        )
        card.addWidget(self.view_mode_choice, 2, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self._shape_rows(card_widget, card)

    def _shape_rows(self, card_widget: QWidget, card: QGridLayout):
        """Its aspect ratio, turn and crop, under the view mode."""

        self.aspect_box = ChoiceBox(
            translate("Video Parameters", "Aspect ratio"), card_widget
        )
        self.aspect_box.chosen.connect(lambda key: self.view_set.emit("aspect", key))
        self._label(card, 3, self.aspect_box.accessibleName(), self.aspect_box)
        card.addWidget(self.aspect_box, 3, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.turn_choice = Choices(
            #: how far a video is turned: 0°, 90°, 180° or 270°
            translate("Video Parameters", "Turn"),
            [(turn, f"{turn}°") for turn in TURNS],
            card_widget,
        )
        self.turn_choice.chosen.connect(self._on_turn)

        names = transforms()
        self.flip_buttons: dict[str, QToolButton] = {}
        for flip, icon, transform in (
            (FLIP_ACROSS, "flip-horizontal", VideoTransform.HFLIP),
            (FLIP_UP_DOWN, "flip-vertical", VideoTransform.VFLIP),
        ):
            button = QToolButton(card_widget)
            button.setCheckable(True)
            button.setIcon(QIcon.fromTheme(icon))
            button.setToolTip(names[transform])
            button.setAccessibleName(names[transform])
            button.clicked.connect(lambda _checked, f=flip: self._on_flip(f))
            self.flip_buttons[flip] = button

        turn_row = QHBoxLayout()
        turn_row.setSpacing(6)
        turn_row.addWidget(self.turn_choice)
        turn_row.addSpacing(4)
        for button in self.flip_buttons.values():
            turn_row.addWidget(button)
        turn_row.addStretch(1)

        self._label(card, 4, self.turn_choice.accessibleName(), self.turn_choice)
        card.addLayout(turn_row, 4, 1, 1, 3)

        self.crop_box = ChoiceBox(translate("Video Parameters", "Crop"), card_widget)
        self.crop_box.chosen.connect(self._on_crop)
        self._label(card, 5, self.crop_box.accessibleName(), self.crop_box)
        card.addWidget(self.crop_box, 5, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.custom_crop = QWidget(card_widget)
        custom = QGridLayout(self.custom_crop)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.setHorizontalSpacing(6)
        custom.setVerticalSpacing(6)

        self.margin_boxes: dict[str, PictureValueBox] = {}
        for name, title, row, col in (
            ("left", translate("Video Parameters", "Left"), 0, 0),
            ("right", translate("Video Parameters", "Right"), 0, 2),
            ("top", translate("Video Parameters", "Top"), 1, 0),
            ("bottom", translate("Video Parameters", "Bottom"), 1, 2),
        ):
            box = PictureValueBox(title, self.custom_crop, 0, MARGIN_FALLBACK)
            box.setToolTip(translate("Video Parameters", "Pixels of the video"))
            box.valueChanged.connect(lambda value, n=name: self._on_margin(n, value))

            label = QLabel(title, self.custom_crop)
            label.setBuddy(box)
            custom.addWidget(label, row, col)
            custom.addWidget(box, row, col + 1)
            self.margin_boxes[name] = box

        # a pair linked: both sides the same, as one is set
        self.link_buttons: dict[str, QToolButton] = {}
        for row, pair, tip in (
            (0, "across", translate("Video Parameters", "Left and right the same")),
            (1, "down", translate("Video Parameters", "Top and bottom the same")),
        ):
            button = QToolButton(self.custom_crop)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setIcon(QIcon.fromTheme("crop-link"))
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.toggled.connect(lambda is_on, p=pair: self._on_link(p, is_on))
            custom.addWidget(button, row, 4)
            self.link_buttons[pair] = button

        # room between the two sides
        custom.setColumnMinimumWidth(1, 0)
        custom.setColumnStretch(5, 1)

        self.crop_preview_button = _PreviewButton(self.custom_crop)
        self.crop_preview_button.toggled.connect(lambda _on: self._show(self._picked))
        custom.addWidget(self.crop_preview_button, 0, 6, Qt.AlignmentFlag.AlignRight)

        self.crop_preview = CropPreview(self.custom_crop)
        self.crop_size = QLabel(self.custom_crop)
        self.crop_size.setWordWrap(True)
        set_secondary(self.crop_size)

        preview = QHBoxLayout()
        preview.setSpacing(10)
        preview.addWidget(self.crop_preview)
        preview.addWidget(self.crop_size, 1)
        custom.addLayout(preview, 2, 0, 1, 7)

        card.addWidget(self.custom_crop, 6, 1, 1, 3)

    # what it shows -----------------------------------------------------

    def _show(self, picked: ViewPicked):
        self._show_video(picked)
        self._show_turn(picked)
        self._show_shape(picked)

    def _show_video(self, picked: ViewPicked):
        tracks = [
            *picked.tracks,
            #: the video track's choice of none: no picture, the sound alone
            (NO_TRACK, translate("Video Parameters", "Off")),
        ]
        self.track_box.set_choices(tracks if picked.tracks else [])
        self.track_box.set_values(picked.track if picked.tracks else [])
        # the tracks of one video: another's are others
        self.track_box.setEnabled(bool(picked.tracks))
        self.track_box.setToolTip(
            ""
            if picked.tracks or not picked.track
            else translate("Video Parameters", "Pick one video to choose its track")
        )

        self.view_mode_choice.set_values(picked.view_mode)

    def _show_turn(self, picked: ViewPicked):
        transform = _one(picked.transform)

        if transform is None:
            parts = [TRANSFORM_PARTS[t] for t in picked.transform]
            turn = _one([turn for turn, _flip in parts])
            flips = {flip for _turn, flip in parts}
            self._turn_shown = None
        elif (
            self._turn_shown is not None
            and transform_of(*self._turn_shown) == transform
        ):
            turn, flip = self._turn_shown
            flips = {flip}
        else:
            turn, flip = TRANSFORM_PARTS[transform]
            flips = {flip}
            self._turn_shown = None

        self.turn_choice.set_values([] if turn is None else [turn])
        for flip, button in self.flip_buttons.items():
            button.setChecked(flips == {flip})

    def _show_shape(self, picked: ViewPicked):
        aspects = [(OWN_CHOICE, translate("Aspect Ratio", "Default"))]
        if picked.aspect_list_title:
            aspects.append((LIST_CHOICE, picked.aspect_list_title))
        aspects += [(ratio, ratio) for ratio in ASPECT_RATIO_PRESETS]
        self.aspect_box.set_choices(aspects)
        self.aspect_box.set_values(picked.aspect)

        crops = [(OFF_CHOICE, translate("Crop", "Off"))]
        if picked.crop_list_title:
            crops.append((LIST_CHOICE, picked.crop_list_title))
        #: a crop by margins set by hand, not to a shape
        crops.append((CUSTOM_CHOICE, translate("Video Parameters", "Custom")))
        crops += [(ratio, ratio) for ratio in CROP_RATIO_PRESETS]
        self.crop_box.set_choices(crops)

        if self._custom_for != picked.key:
            self._custom_for = None

        crop = _one(picked.crop)
        # Custom chosen, the margins are there to be set: none are yet
        is_custom = crop == CUSTOM_CHOICE or (
            self._custom_for is not None and crop == OFF_CHOICE
        )
        self.crop_box.set_values([CUSTOM_CHOICE] if is_custom else picked.crop)

        across, down = picked.margin_limits
        for name, box in self.margin_boxes.items():
            box.set_range(0, across if name in {"left", "right"} else down)
            box.set_values(picked.margins.get(name, []))

        is_preview = (
            is_custom
            and self.crop_preview_button.isChecked()
            and picked.crop_frame is not None
        )
        show_only(
            {
                self.custom_crop: is_custom,
                self.crop_preview: is_preview,
                self.crop_size: is_preview,
            }
        )

        if not is_preview:
            return

        self.crop_preview.set_crop(picked.crop_frame)
        (whole_w, whole_h), (kept_w, kept_h) = crop_sizes(picked.crop_frame)
        self.crop_size.setText(
            #: SHOWN and WHOLE are sizes, as "1280x720 of 1920x1080": the
            #: picture left after the crop, of all of it
            translate("Video Parameters", "{shown} of {whole}").format(
                shown=f"{kept_w}x{kept_h}", whole=f"{whole_w}x{whole_h}"
            )
        )

    # what it does ------------------------------------------------------

    def _on_turn(self, turn: int):
        transform = _one(self._picked.transform)

        if transform is None:
            # each turned so, flipped as it is
            self.view_set.emit("turn", turn)
            return

        flip = (
            self._turn_shown[1]
            if self._turn_shown is not None
            else TRANSFORM_PARTS[transform][1]
        )
        self._set_turn(turn, flip)

    def _on_flip(self, flip: str):
        transform = _one(self._picked.transform)

        if transform is None:
            self.view_set.emit("flip", flip)
            return

        parts = (
            self._turn_shown
            if self._turn_shown is not None
            else TRANSFORM_PARTS[transform]
        )
        self._set_turn(*flipped_parts(*parts, flip))

    def _set_turn(self, turn: int, flip: str | None):
        self._turn_shown = (turn, flip)
        self.turn_choice.set_values([turn])
        for name, button in self.flip_buttons.items():
            button.setChecked(name == flip)

        self.view_set.emit("transform", transform_of(turn, flip))

    def _on_crop(self, choice: str):
        self._custom_for = self._picked.key if choice == CUSTOM_CHOICE else None
        self.view_set.emit("crop", choice)

    def _on_margin(self, name: str, value: int):
        pair = MARGIN_PAIRS[name]
        if self.link_buttons[pair].isChecked():
            self.view_set.emit(pair, value)
        else:
            self.view_set.emit(name, value)

    def _on_link(self, pair: str, is_on: bool):
        """Linked, the second side is made the first's."""

        if not is_on:
            return

        first, second = PAIR_MARGINS[pair]
        value = _one(self._picked.margins.get(first, []))
        if value is not None and _one(self._picked.margins.get(second, [])) != value:
            self.view_set.emit(pair, value)


class ZoomPage(_Page):
    """The Zoom page: the zoom, the alignment and the offset."""

    def __init__(self, each: EachRows, parent=None):
        super().__init__(each, parent)

        self._zoom_card()
        self._position_card()
        self._align_labels()

        self._update_anchor_icons()

    def _zoom_card(self):
        #: heading over a video's zoom, and its slider's name
        zoom_name = translate("Video Parameters", "Zoom")
        card_widget, card = self._card(zoom_name)

        self.zoom_slider = PictureSlider(
            zoom_name, card_widget, ZOOM_MIN, ZOOM_MAX, ZOOM_MIN
        )
        self.zoom_box = PictureValueBox(
            zoom_name, card_widget, ZOOM_MIN, ZOOM_MAX, unit="%"
        )
        self.zoom_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Reset"),
            lambda: self._take_zoom(ZOOM_MIN),
        )

        self.zoom_slider.value_changed.connect(self._take_zoom)
        self.zoom_box.valueChanged.connect(self._take_zoom)

        self._label(card, 1, zoom_name, self.zoom_slider)
        card.addWidget(self.zoom_slider, 1, 1)
        card.addWidget(self.zoom_box, 1, 2)
        card.addWidget(self.zoom_reset, 1, 3)
        self.each.add(card, 1, "zoom", zoom_name, ZOOM_MIN, "%", is_signed=False)

        self.zoom_to_cursor = CheckBox(
            translate("Video Parameters", "Zoom to the pointer"), card_widget
        )
        self.zoom_to_cursor.clicked.connect(
            lambda: self._on_check(self.zoom_to_cursor, "zoom_to_cursor")
        )
        card.addWidget(self.zoom_to_cursor, 3, 1, 1, 3)

    def _position_card(self):
        card_widget, card = self._card(
            #: heading over a video's alignment and offset in its cell
            translate("Video Parameters", "Position"),
            "position",
            translate("Video Parameters", "Reset the position"),
        )

        anchors = QGridLayout()
        anchors.setSpacing(2)
        self.anchor_buttons: dict[VideoAnchor, QToolButton] = {}
        for anchor, name in anchor_names().items():
            button = QToolButton(card_widget)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setToolTip(name)
            button.setAccessibleName(name)
            button.setIconSize(QSize(ANCHOR_ICON_SIZE, ANCHOR_ICON_SIZE))
            button.clicked.connect(
                lambda _checked, a=anchor: self.view_set.emit("anchor", a)
            )
            anchors.addWidget(button, *ANCHOR_CELLS[anchor])
            self.anchor_buttons[anchor] = button

        self._label(
            card,
            1,
            #: where in its cell a video is put: against which side or corner
            translate("Video Parameters", "Align to"),
            self.anchor_buttons[VideoAnchor.CENTER],
            Qt.AlignmentFlag.AlignTop,
        )
        card.addLayout(anchors, 1, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.shift_sliders: dict[str, PictureSlider] = {}
        self.shift_boxes: dict[str, PictureValueBox] = {}
        for row, name, title in (
            #: how far a video is moved from its place, left or right
            (2, "x", translate("Video Parameters", "Across")),
            #: how far a video is moved from its place, up or down
            (4, "y", translate("Video Parameters", "Up / down")),
        ):
            slider = PictureSlider(title, card_widget, 0, 0, 0)
            slider.value_changed.connect(
                lambda value, n=name: self.view_set.emit(n, value)
            )

            box = PictureValueBox(title, card_widget, 0, 0, is_signed=True)
            box.setToolTip(translate("Video Parameters", "Pixels of the video"))
            box.valueChanged.connect(lambda value, n=name: self.view_set.emit(n, value))

            self._label(card, row, title, slider)
            card.addWidget(slider, row, 1)
            card.addWidget(box, row, 2)
            self.each.add(card, row, name, title)
            self.shift_sliders[name] = slider
            self.shift_boxes[name] = box

        self.shift_reset = card_reset_button(
            card_widget,
            translate("Video Parameters", "Back to its alignment"),
            lambda: self.view_set.emit("shift", VideoShift(0, 0)),
        )
        card.addWidget(self.shift_reset, 2, 3)

        self.past_edges = CheckBox(
            translate("Video Parameters", "Allow moving past the edges"), card_widget
        )
        self.past_edges.clicked.connect(
            lambda: self._on_check(self.past_edges, "past_edges")
        )

        self.position_preview_button = _PreviewButton(card_widget)
        self.position_preview_button.toggled.connect(
            lambda _on: self._show(self._picked)
        )

        card.addWidget(self.past_edges, 6, 1, 1, 2)
        card.addWidget(
            self.position_preview_button, 6, 2, 1, 2, Qt.AlignmentFlag.AlignRight
        )

        self.position_preview = PositionPreview(card_widget)
        card.addWidget(self.position_preview, 7, 0, 1, 5)

    # what it shows -----------------------------------------------------

    def _show(self, picked: ViewPicked):
        self.zoom_slider.set_values(picked.zoom)
        self.zoom_box.set_values(picked.zoom)
        self.zoom_reset.setEnabled(any(zoom != ZOOM_MIN for zoom in picked.zoom))
        self.each.show_videos(
            "zoom",
            _each_videos(
                picked, picked.zoom, [(ZOOM_MIN, ZOOM_MAX)] * len(picked.zoom)
            ),
        )
        show_check(self.zoom_to_cursor, picked.zoom_to_cursor)

        anchors = set(picked.anchor)
        for anchor, button in self.anchor_buttons.items():
            button.setChecked(anchors == {anchor})

        for name, box in self.shift_boxes.items():
            low, high = picked.shift_ranges.get(name, (0, 0))
            values = picked.shift.get(name, [])
            slider = self.shift_sliders[name]

            slider.set_range(low, high)
            slider.set_values(values)
            box.set_range(low, high)
            box.set_values(values)
            # nowhere for the picture to go that way
            slider.setEnabled(low != high)
            box.setEnabled(low != high)

            ranges = picked.shift_each_ranges.get(name, [])
            self.each.show_videos(
                name,
                _each_videos(picked, values, ranges),
                is_enabled=low != high,
            )

        self.shift_reset.setEnabled(
            any(any(values) for values in picked.shift.values())
        )

        show_check(self.past_edges, picked.past_edges)

        is_preview = self.position_preview_button.isChecked() and picked.pane != (0, 0)
        show_only({self.position_preview: is_preview})
        if is_preview:
            self.position_preview.set_layout(picked.pane, picked.picture)

    # what it does ------------------------------------------------------

    def _take_zoom(self, value: int):
        """Set by its slider, its box or its reset: the others follow."""

        self.zoom_slider.set_values([value])
        self.zoom_box.set_values([value])
        self.view_set.emit("zoom", value)

    def changeEvent(self, event):
        super().changeEvent(event)

        if event.type() == QEvent.Type.PaletteChange:
            self._update_anchor_icons()

    def _update_anchor_icons(self):
        color = QColor(self.palette().color(self.foregroundRole()))

        for anchor, button in self.anchor_buttons.items():
            button.setIcon(QIcon(anchor_pixmap(anchor, color)))
