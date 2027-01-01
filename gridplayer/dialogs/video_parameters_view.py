"""The View and Zoom pages of the Video Parameters window: how the picked
videos' pictures are shown in their cells. On View, the track shown, how it
fits its cell, its shape, turn and crop; on Zoom, its zoom and where it
stands. Changed as it is set, for all the videos picked.

Crop's margins and the offset are in the pixels of each video's frame, as
the menu's steps are: with several videos picked, a box gives them all the
same number, each held within its own frame. The previews are drawn for the
first video picked.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, TypeVar

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QHideEvent,
    QIcon,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    CardsPage,
    CheckBox,
    PictureSlider,
    PictureValueBox,
    ShowButton,
    card_headings,
    card_reset_button,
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
from gridplayer.utils.there import there
from gridplayer.utils.video.step_sizes import zoom_stepped
from gridplayer.widgets.layout_editor import SIZE_CURSORS
from gridplayer.widgets.settings_controls import SegmentedChoice

if TYPE_CHECKING:
    T = TypeVar("T")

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
# drivers make them (see utils/video/screenshots.py)
TRANSFORM_PARTS: dict[VideoTransform, tuple[int, str | None]] = {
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
    key: tuple[object, ...] = ()
    # the one video's tracks, (id, name) each; none with several picked
    tracks: list[tuple[int, str]] = field(default_factory=list)
    track: list[int | None] = field(default_factory=list)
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
    # the offset, "x" and "y", and how far each goes for each video
    shift: dict[str, list[int]] = field(default_factory=dict)
    shift_each_ranges: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    # each video's number on the map and its name
    labels: list[tuple[int, str]] = field(default_factory=list)
    past_edges: list[bool] = field(default_factory=list)
    # the first video's, for the previews
    crop_frame: CropFrame | None = None
    # its cell's size, and where all of its picture is in it
    pane: tuple[int, int] = (0, 0)
    picture: tuple[float, float, float, float] | None = None
    # zoom and position synced, as the Sync menu has it: all the videos
    # follow one of them
    is_zoom_synced: bool = False

    @property
    def shift_ranges(self) -> dict[str, tuple[int, int]]:
        """How far each offset goes for any of the videos."""

        return {
            name: (min(low for low, _ in ranges), max(high for _, high in ranges))
            for name, ranges in self.shift_each_ranges.items()
            if ranges
        }


def _each_videos(
    picked: ViewPicked, values: list[int], ranges: Sequence[tuple[int, int]]
) -> list[EachVideo]:
    """Each video's value, with how far it goes."""

    return [
        EachVideo(video_id, number, name, value, *value_range)
        for video_id, (number, name), value, value_range in zip(
            picked.key, picked.labels, values, ranges, strict=False
        )
    ]


def anchor_names() -> dict[VideoAnchor, str]:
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


def _one(values: "Sequence[T]") -> "T | None":
    """The value they all have, None where they differ or there are none."""

    return values[0] if values and len(set(values)) == 1 else None


# a line between the choices of a ChoiceBox, in the place of a (key, text)
SEPARATOR = (object(), "")


class ChoiceBox(QComboBox):
    """One of a few choices, each with a key; empty where the videos picked
    have different ones. Only a choice the viewer makes is said."""

    chosen = pyqtSignal(object)

    def __init__(
        self, name: str, parent: QWidget | None = None, is_cut_short: bool = False
    ) -> None:
        super().__init__(parent)

        self._keys: list[object] = []

        self.setPlaceholderText(MIXED_TEXT)
        self.setAccessibleName(name)
        # not by the wheel: picked from, it keeps the focus, and the page
        # scrolled later over it would change it; a slider wants the wheel,
        # a list hardly ever
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if is_cut_short:
            # a long choice cut short: it doesn't make the window wider
            self.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            self.setMinimumContentsLength(12)
        else:
            self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.activated.connect(lambda index: self.chosen.emit(self._keys[index]))

    def set_choices(self, choices: Sequence[tuple[object, str]]) -> None:
        """(key, text) for each, or SEPARATOR: not changed while its list is
        open."""

        if self.view().isVisible():
            return

        if [key for key, _text in choices] == self._keys and all(
            self.itemText(n) == text for n, (_key, text) in enumerate(choices)
        ):
            return

        self.blockSignals(True)
        self.clear()
        self._keys = [key for key, _text in choices]
        for choice in choices:
            if choice is SEPARATOR:
                self.insertSeparator(self.count())
            else:
                self.addItem(choice[1])
        self.blockSignals(False)

    def set_values(self, values: Sequence[object]) -> None:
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

    def __init__(
        self,
        name: str,
        choices: Sequence[tuple[object, str]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self._keys = [key for key, _text in choices]
        for key, text in choices:
            self.addItem(text, key)

        self.setAccessibleName(name)
        self.set_values([])
        self.currentIndexChanged.connect(self._on_index)

    def set_values(self, values: Sequence[object]) -> None:
        one = _one(values)
        index = self._keys.index(one) if one in self._keys else -1

        self.blockSignals(True)
        self.setCurrentIndex(index)
        self.blockSignals(False)

    def _on_index(self, index: int) -> None:
        if index >= 0:
            self.chosen.emit(self._keys[index])


# how near a side or a corner the pointer takes hold of it, in pixels
GRIP = 6

# what a part of a rect the pointer holds is, as _grip_at says it
GRIP_CURSORS = {**SIZE_CURSORS, (0, 0): Qt.CursorShape.OpenHandCursor}

# the least a crop by dragging keeps of the frame, each way
CROP_KEPT_MIN = 0.05


def _grip_at(rect: QRectF, point: QPointF) -> tuple[int, int] | None:
    """The part of a rect at a point: each way -1 for its left or top side,
    1 for its right or bottom one, 0 between them; None off it."""

    # a small rect keeps a middle to move it by, as a tile does
    reach = min(GRIP, rect.width() / 4, rect.height() / 4)
    if not rect.adjusted(-reach, -reach, reach, reach).contains(point):
        return None

    def side(at: float, low: float, high: float) -> int:
        if abs(at - low) <= reach:
            return -1
        return 1 if abs(at - high) <= reach else 0

    return (
        side(point.x(), rect.left(), rect.right()),
        side(point.y(), rect.top(), rect.bottom()),
    )


@dataclass
class _Drag:
    """A drag on a preview, as it was at the press."""

    grip: tuple[int, int]
    start: QPointF
    # the preview's place and scale, kept as they were till it is let go
    mapping: tuple[float, float, float]
    # what is held, on the preview
    rect: QRectF
    # the zoom, or the margins: left, top, right, bottom
    values: tuple[int, ...]
    last: QPointF
    # the last sent, not to send it again
    sent: object = None
    is_sent: bool = False

    def moved(self, point: QPointF) -> tuple[float, float]:
        return point.x() - self.start.x(), point.y() - self.start.y()


class _DragPreview(QWidget):
    """A preview whose picture is a handle: the pointer shows what it would
    take hold of."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setMouseTracking(True)

        self._drag: _Drag | None = None

    def _held_rect(self, mapping: tuple[float, float, float]) -> QRectF | None:
        """What can be taken hold of, on the preview."""

        raise NotImplementedError

    def _mapping(self) -> tuple[float, float, float] | None:
        """Where the preview's (0, 0) is, and its pixels for one of what it
        shows: as they were at the press while dragging."""

        raise NotImplementedError

    def _values(self) -> tuple[int, ...]:
        raise NotImplementedError

    def _dragged(self, drag: _Drag, point: QPointF, is_first: bool) -> bool:
        """Whether it sent anything."""

        raise NotImplementedError

    def _grip(
        self, point: QPointF
    ) -> tuple[tuple[int, int], tuple[float, float, float], QRectF] | None:
        mapping = self._mapping()
        if mapping is None:
            return None

        rect = self._held_rect(mapping)
        if rect is None:
            return None

        grip = _grip_at(rect, point)
        if grip is None:
            return None

        return grip, mapping, rect

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        point = event.position()
        held = self._grip(point)
        if held is None:
            super().mousePressEvent(event)
            return

        grip, mapping, rect = held
        self._drag = _Drag(grip, point, mapping, rect, self._values(), point)
        if grip == (0, 0):
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        point = event.position()
        drag = self._drag

        if drag is not None and not event.buttons() & Qt.MouseButton.LeftButton:
            # let go where it didn't see it: hidden, or away
            self._drag = drag = None
            self.update()

        if drag is None:
            held = self._grip(point)
            if held is None:
                self.unsetCursor()
            else:
                self.setCursor(GRIP_CURSORS[held[0]])
            return

        if self._dragged(drag, point, is_first=not drag.is_sent):
            drag.is_sent = True
        drag.last = point

    def hideEvent(self, event: QHideEvent) -> None:
        self._drag = None
        super().hideEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag is None or event.button() != Qt.MouseButton.LeftButton:
            super().mouseReleaseEvent(event)
            return

        self._drag = None
        self.mouseMoveEvent(event)
        # laid out again for what it is now
        self.update()


class CropPreview(_DragPreview):
    """The frame, shaded where it is cut away. A side or a corner of what
    is kept dragged cuts more or less; what is kept dragged moves it,
    keeping its size. Linked margins, both sides as one."""

    # the margins by name, in frame pixels; the first of a drag
    cut = pyqtSignal(dict, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setFixedSize(CROP_PREVIEW_WIDTH, PREVIEW_HEIGHT)
        self.setToolTip(
            translate(
                "Video Parameters", "Drag a side or a corner to crop more or less"
            )
        )

        self.frame_size = (0, 0)
        self.edges = (0.0, 0.0, 0.0, 0.0)
        self._frame: CropFrame | None = None
        # whether a pair of margins is linked: "across", "down"
        self.is_linked: Callable[[str], bool] = lambda _pair: False

    def set_crop(self, frame: CropFrame | None) -> None:
        self._frame = frame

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

    def _mapping(self) -> tuple[float, float, float] | None:
        frame_w, frame_h = self.frame_size
        if not frame_w or not frame_h or self._frame is None:
            return None

        margin = 2
        scale = min(
            (self.width() - margin * 2) / frame_w,
            (self.height() - margin * 2) / frame_h,
        )
        if scale <= 0:
            return None

        return margin, (self.height() - frame_h * scale) / 2, scale

    def _held_rect(self, mapping: tuple[float, float, float]) -> QRectF | None:
        x0, y0, scale = mapping
        frame_w, frame_h = self.frame_size
        left, top, right, bottom = (edge * scale for edge in self.edges)

        kept = QRectF(
            x0 + left,
            y0 + top,
            frame_w * scale - left - right,
            frame_h * scale - top - bottom,
        )
        return kept if kept.width() > 0 and kept.height() > 0 else None

    def _values(self) -> tuple[int, ...]:
        crop = there(self._frame, "The preview has no frame").crop
        return crop.Left, crop.Top, crop.Right, crop.Bottom

    def _dragged(self, drag: _Drag, point: QPointF, is_first: bool) -> bool:
        if self._frame is None:
            return False

        _, _, scale = drag.mapping
        unit_x, unit_y = self._frame.pixel_shape
        width, height = self._frame.size
        moved_x, moved_y = drag.moved(point)
        left, top, right, bottom = drag.values
        is_moved = drag.grip == (0, 0)

        margins = {}
        for pair, grip, moved, margin_pair, whole in (
            ("across", drag.grip[0], moved_x / scale / unit_x, (left, right), width),
            ("down", drag.grip[1], moved_y / scale / unit_y, (top, bottom), height),
        ):
            # a side held leaves the other way as it is
            if grip or is_moved:
                cut = _cut(*margin_pair, whole, moved, grip, self.is_linked(pair))
                margins.update(zip(PAIR_MARGINS[pair], cut))

        if margins == drag.sent:
            return False
        drag.sent = margins
        self.cut.emit(margins, is_first)
        return True

    def paintEvent(self, _event: QPaintEvent) -> None:
        mapping = self._mapping()
        if mapping is None:
            return
        x0, y0, scale = mapping
        frame_w, frame_h = self.frame_size

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width, height = frame_w * scale, frame_h * scale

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


def _cut(
    low: int, high: int, whole: int, moved: float, grip: int, is_linked: bool
) -> tuple[int, int]:
    """The margins one way, a side or what is kept dragged so many frame
    pixels: the side held goes with the pointer, held to keep some of the
    frame; what is kept moved, both, within the frame."""

    least = max(round(whole * CROP_KEPT_MIN), 1)
    moved = round(moved)

    if grip == 0:
        if is_linked:
            # the same both sides: it can't go either way
            return low, high
        moved = min(max(moved, -low), high)
        return low + moved, high - moved

    # a margin already past the most, as typed, kept where it is
    if is_linked:
        was = low if grip < 0 else high
        side = (low + moved) if grip < 0 else (high - moved)
        side = min(max(side, 0), max((whole - least) // 2, was))
        return side, side

    if grip < 0:
        return min(max(low + moved, 0), max(whole - high - least, low)), high
    return low, min(max(high - moved, 0), max(whole - low - least, high))


class PositionPreview(_DragPreview):
    """The cell, and all of the picture where it is. The cell's box is the
    handle, over the picture, as the crop's is over the frame: dragged, the
    picture goes the other way in the cell; a side or a corner of it
    dragged zooms, about the one across from it, a box made smaller zooming
    in. The picture stays where it is on the preview while it is dragged.
    The wheel over it, once clicked, zooms about the pointer."""

    # how far the picture goes, right and down, in the cell's pixels; the
    # first of a drag
    moved = pyqtSignal(float, float, bool)
    # the zoom in percent, about a point of the cell; the first of a drag
    zoomed = pyqtSignal(int, float, float, bool)
    # the same by the wheel
    wheeled = pyqtSignal(int, float, float)

    # the page's to scroll, as a slider's, till it is clicked
    TAKES_WHEEL_FOCUSED = True

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setFixedHeight(PREVIEW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setToolTip(
            translate("Video Parameters", "Drag to move the picture, a corner to zoom")
        )

        self.pane = (0, 0)
        self.picture: QRectF | None = None
        self.zoom = ZOOM_MIN
        # while dragging: where the picture was on the preview at the press
        self._picture_at = QRectF()
        # a touchpad's small turns, added up to a wheel's notch
        self._wheel_turned = 0

    def set_layout(
        self,
        pane: tuple[int, int],
        picture: tuple[float, float, float, float] | None,
        zoom: int,
    ) -> None:
        rect = QRectF(*picture) if picture is not None else None

        if (pane, rect) != (self.pane, self.picture):
            self.pane, self.picture = pane, rect
            self.update()
        self.zoom = zoom

    def _mapping(self) -> tuple[float, float, float] | None:
        picture = self.picture

        if self._drag is not None and picture is not None and picture.width() > 0:
            # the picture as it was at the press, its size too
            scale = self._picture_at.width() / picture.width()
            return (
                self._picture_at.x() - picture.x() * scale,
                self._picture_at.y() - picture.y() * scale,
                scale,
            )

        pane_w, pane_h = self.pane
        if pane_w <= 0 or pane_h <= 0:
            return None

        margin = 4
        pane = QRectF(0, 0, pane_w, pane_h)
        # all of both, the picture being bigger than the cell or out of it
        drawn = pane.united(self.picture) if self.picture is not None else pane

        scale = min(
            (self.width() - margin * 2) / drawn.width(),
            (self.height() - margin * 2) / drawn.height(),
        )
        if scale <= 0:
            return None

        return (
            (self.width() - drawn.width() * scale) / 2 - drawn.x() * scale,
            (self.height() - drawn.height() * scale) / 2 - drawn.y() * scale,
            scale,
        )

    def _held_rect(self, mapping: tuple[float, float, float]) -> QRectF | None:
        if self.picture is None:
            return None
        return self._pane_on_canvas(mapping)

    def _pane_on_canvas(self, mapping: tuple[float, float, float]) -> QRectF:
        return _on_canvas(QRectF(0, 0, *self.pane), mapping)

    def _values(self) -> tuple[int, ...]:
        return (self.zoom,)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        super().mousePressEvent(event)

        if self._drag is not None and self.picture is not None:
            self._picture_at = _on_canvas(self.picture, self._drag.mapping)

    def _dragged(self, drag: _Drag, point: QPointF, is_first: bool) -> bool:
        x0, y0, scale = drag.mapping

        if drag.grip == (0, 0):
            # the box moved one way, the picture goes the other in it
            self.moved.emit(
                (drag.last.x() - point.x()) / scale,
                (drag.last.y() - point.y()) / scale,
                is_first,
            )
            return True

        rect = drag.rect
        grip_x, grip_y = drag.grip

        # the point held, and the one across from it, which stays
        half = QPointF(grip_x * rect.width() / 2, grip_y * rect.height() / 2)
        held, across = rect.center() + half, rect.center() - half

        # how much bigger it is, as far along the line from the point
        # across to the one held
        way_x, way_y = held.x() - across.x(), held.y() - across.y()
        to_x, to_y = point.x() - across.x(), point.y() - across.y()
        along = (to_x * way_x + to_y * way_y) / (way_x * way_x + way_y * way_y)
        along = max(along, 0.01)

        (zoom,) = drag.values
        zoom = zoom / along
        zoom = min(max(round(zoom), ZOOM_MIN), ZOOM_MAX)
        if zoom == drag.sent:
            return False
        drag.sent = zoom
        self.zoomed.emit(
            zoom, (across.x() - x0) / scale, (across.y() - y0) / scale, is_first
        )
        return True

    def wheelEvent(self, event: QWheelEvent) -> None:
        """A zoom over the cell or the picture; beside them, the page's to
        scroll."""

        mapping = self._mapping()
        steps = event.angleDelta().y()
        point = event.position()
        if (
            mapping is None
            or self.picture is None
            or not steps
            or not self._pane_on_canvas(mapping)
            .united(_on_canvas(self.picture, mapping))
            .contains(point)
        ):
            event.ignore()
            return

        event.accept()

        self._wheel_turned += steps
        notches = int(self._wheel_turned / 120)
        self._wheel_turned -= notches * 120
        if not notches:
            return

        x0, y0, scale = mapping
        zoom = round(zoom_stepped(self.zoom / 100, notches) * 100)
        if zoom != self.zoom:
            self.zoom = zoom
            self.wheeled.emit(zoom, (point.x() - x0) / scale, (point.y() - y0) / scale)

    def paintEvent(self, _event: QPaintEvent) -> None:
        mapping = self._mapping()
        if mapping is None:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        pane_rect = self._pane_on_canvas(mapping)

        # black where the picture leaves the cell, as it is on screen
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Qt.GlobalColor.black))
        painter.drawRect(pane_rect)

        if self.picture is not None:
            picture_rect = _on_canvas(self.picture, mapping)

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

        # the handle drawn round
        painter.setPen(QPen(self.palette().text(), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(pane_rect)


def _on_canvas(rect: QRectF, mapping: tuple[float, float, float]) -> QRectF:
    x0, y0, scale = mapping
    return QRectF(
        x0 + rect.x() * scale,
        y0 + rect.y() * scale,
        rect.width() * scale,
        rect.height() * scale,
    )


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


class _Page(CardsPage):
    """A page of the Video tab."""

    # one thing set for the videos picked: its name, and its value
    #   track: a track's id; view_mode, transform, anchor: one of them
    #   aspect, crop: a choice's key; turn: degrees; flip: FLIP_*
    #   left, top, right, bottom, x, y: pixels; zoom: percent
    #   across, down: pixels, both margins of the pair
    #   shift: a VideoShift
    #   past_edges, zoom_to_cursor: a bool
    view_set = pyqtSignal(str, object)

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        # what was shown last: shown again as a preview is switched
        self._picked = ViewPicked()

    def _on_check(self, box: QCheckBox, name: str) -> None:
        self.view_set.emit(name, take_check(box))

    def show_picked(
        self, picked: ViewPicked | None, is_zoom_synced: bool = False
    ) -> None:
        """None where no video picked shows a picture."""

        self.setEnabled(picked is not None)
        self._picked = ViewPicked() if picked is None else picked
        self._picked.is_zoom_synced = is_zoom_synced
        self._show(self._picked)

    def _show(self, picked: ViewPicked) -> None:
        raise NotImplementedError


class ViewPage(_Page):
    """The View page: the track, the fit, the shape, the turn and the crop."""

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        # the videos Custom was chosen for: their margins shown, none set yet
        self._custom_for: tuple[object, ...] | None = None
        # the turn and flip shown last, where they make the transform shown:
        # flipped across after half a turn is shown so, rather than as the
        # same flipped up and down unturned
        self._turn_shown: tuple[int, str | None] | None = None

        self._view_card()
        self._align_labels()

    def _view_card(self) -> None:
        """The track shown, how it fits its cell, and its shape."""

        card_widget, card = self._card(
            card_headings()["view"],
            "view",
            translate("Video Parameters", "Reset the view"),
        )

        self.track_box = ChoiceBox(
            translate("Video Parameters", "Video track"),
            card_widget,
            is_cut_short=True,
        )
        self.track_box.chosen.connect(lambda key: self.view_set.emit("track", key))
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

    def _shape_rows(self, card_widget: QWidget, card: QGridLayout) -> None:
        """Its aspect ratio, turn and crop, under the view mode."""

        self.aspect_box = ChoiceBox(
            translate("Video Parameters", "Aspect ratio"), card_widget
        )
        self.aspect_box.chosen.connect(lambda key: self.view_set.emit("aspect", key))
        self._label(card, 3, self.aspect_box.accessibleName(), self.aspect_box)
        card.addWidget(self.aspect_box, 3, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.turn_choice = Choices(
            #: heading over how a video is turned and flipped, as the menu's
            translate("Video Parameters", "Transform"),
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

        self.crop_preview_button = ShowButton(
            #: a button that shows or hides a small picture of the change
            translate("Video Parameters", "Preview"),
            self.custom_crop,
        )
        self.crop_preview_button.toggled.connect(lambda _on: self._show(self._picked))
        custom.addWidget(self.crop_preview_button, 0, 6, Qt.AlignmentFlag.AlignRight)

        self.crop_preview = CropPreview(self.custom_crop)
        self.crop_preview.is_linked = lambda pair: self.link_buttons[pair].isChecked()
        self.crop_preview.cut.connect(
            lambda margins, is_first: self.view_set.emit("margins", (margins, is_first))
        )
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

    def _show(self, picked: ViewPicked) -> None:
        self._show_video(picked)
        self._show_turn(picked)
        self._show_shape(picked)

    def _show_video(self, picked: ViewPicked) -> None:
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

    def _show_turn(self, picked: ViewPicked) -> None:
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

    def _show_shape(self, picked: ViewPicked) -> None:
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

        # any crop's margins, a shape's too: one changed makes it Custom,
        # from them
        is_cut = is_custom or any(choice != OFF_CHOICE for choice in picked.crop)
        is_preview = (
            is_cut
            and self.crop_preview_button.isChecked()
            and picked.crop_frame is not None
        )
        show_only(
            {
                self.custom_crop: is_cut,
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

    def _on_turn(self, turn: int) -> None:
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

    def _on_flip(self, flip: str) -> None:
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

    def _set_turn(self, turn: int, flip: str | None) -> None:
        self._turn_shown = (turn, flip)
        self.turn_choice.set_values([turn])
        for name, button in self.flip_buttons.items():
            button.setChecked(name == flip)

        self.view_set.emit("transform", transform_of(turn, flip))

    def _on_crop(self, choice: str) -> None:
        self._custom_for = self._picked.key if choice == CUSTOM_CHOICE else None
        self.view_set.emit("crop", choice)

    def _on_margin(self, name: str, value: int) -> None:
        pair = MARGIN_PAIRS[name]
        if self.link_buttons[pair].isChecked():
            self.view_set.emit(pair, value)
        else:
            self.view_set.emit(name, value)

    def _on_link(self, pair: str, is_on: bool) -> None:
        """Linked, the second side is made the first's."""

        if not is_on:
            return

        first, second = PAIR_MARGINS[pair]
        value = _one(self._picked.margins.get(first, []))
        if value is not None and _one(self._picked.margins.get(second, [])) != value:
            self.view_set.emit(pair, value)


class ZoomPage(_Page):
    """The Zoom and position card: the zoom, the alignment and the
    offset, and the preview of both."""

    def __init__(self, each: EachRows, parent: QWidget | None = None) -> None:
        super().__init__(each, parent)

        card_widget, card = self._card(
            card_headings()["zoom"],
            "zoom",
            translate("Video Parameters", "Reset zoom and position"),
        )
        #: in a card's heading: turns the Sync menu's switch of what the
        #: card sets on and off, all the videos following one
        sync = translate("Video Parameters", "Sync")
        self.sync_chip = self._sync_chip(card_widget, "zoom", sync)
        self._zoom_rows(card_widget, card)
        self._position_rows(card_widget, card)
        self._align_labels()

        self._update_anchor_icons()

    def _zoom_rows(self, card_widget: QWidget, card: QGridLayout) -> None:
        #: the name of a video's zoom slider
        zoom_name = translate("Video Parameters", "Zoom")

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
            translate("Video Parameters", "Zoom to cursor"), card_widget
        )
        self.zoom_to_cursor.clicked.connect(
            lambda: self._on_check(self.zoom_to_cursor, "zoom_to_cursor")
        )
        card.addWidget(self.zoom_to_cursor, 3, 1, 1, 3)

    def _position_rows(self, card_widget: QWidget, card: QGridLayout) -> None:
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
            4,
            translate("Video Parameters", "Alignment"),
            self.anchor_buttons[VideoAnchor.CENTER],
            Qt.AlignmentFlag.AlignTop,
        )
        card.addLayout(anchors, 4, 1, 1, 3, Qt.AlignmentFlag.AlignLeft)

        self.shift_sliders: dict[str, PictureSlider] = {}
        self.shift_boxes: dict[str, PictureValueBox] = {}
        for row, name, title in (
            #: how far a video is moved from its place, left or right
            (5, "x", translate("Video Parameters", "Across")),
            #: how far a video is moved from its place, up or down
            (7, "y", translate("Video Parameters", "Up / down")),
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
            translate("Video Parameters", "Position reset"),
            lambda: self.view_set.emit("shift", VideoShift(0, 0)),
        )
        card.addWidget(self.shift_reset, 5, 3)

        self.past_edges = CheckBox(
            translate("Video Parameters", "Allow moving past the edges"), card_widget
        )
        self.past_edges.clicked.connect(
            lambda: self._on_check(self.past_edges, "past_edges")
        )

        self.position_preview_button = ShowButton(
            #: a button that shows or hides a small picture of the change
            translate("Video Parameters", "Preview"),
            card_widget,
        )
        self.position_preview_button.toggled.connect(
            lambda _on: self._show(self._picked)
        )

        card.addWidget(self.past_edges, 9, 1, 1, 2)
        card.addWidget(
            self.position_preview_button, 9, 2, 1, 2, Qt.AlignmentFlag.AlignRight
        )

        self.position_preview = PositionPreview(card_widget)
        self.position_preview.moved.connect(
            lambda x, y, is_first: self.view_set.emit("pan", ((x, y), is_first))
        )
        self.position_preview.zoomed.connect(
            lambda zoom, x, y, is_first: self.view_set.emit(
                "zoom_at", ((zoom, (x, y)), is_first)
            )
        )
        # as a slider's wheel: its turns a moment apart one change
        self.position_preview.wheeled.connect(
            lambda zoom, x, y: self.view_set.emit("zoom_at", ((zoom, (x, y)), None))
        )
        card.addWidget(self.position_preview, 10, 0, 1, 5)

    # what it shows -----------------------------------------------------

    def _show(self, picked: ViewPicked) -> None:
        is_own = not picked.is_zoom_synced
        self.sync_chip.show_on(
            picked.is_zoom_synced,
            translate(
                "Video Parameters",
                "Zoom and position are synced: all videos follow.",
            ),
        )

        self.zoom_slider.set_values(picked.zoom)
        self.zoom_box.set_values(picked.zoom)
        self.zoom_reset.setEnabled(any(zoom != ZOOM_MIN for zoom in picked.zoom))
        self.each.show_videos(
            "zoom",
            _each_videos(
                picked, picked.zoom, [(ZOOM_MIN, ZOOM_MAX)] * len(picked.zoom)
            ),
            # one zoom for them all: none of its own
            is_enabled=is_own,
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
                is_enabled=low != high and is_own,
            )

        self.shift_reset.setEnabled(
            any(any(values) for values in picked.shift.values())
        )

        show_check(self.past_edges, picked.past_edges)

        is_preview = self.position_preview_button.isChecked() and picked.pane != (0, 0)
        show_only({self.position_preview: is_preview})
        if is_preview:
            self.position_preview.set_layout(
                picked.pane, picked.picture, picked.zoom[0] if picked.zoom else ZOOM_MIN
            )

    # what it does ------------------------------------------------------

    def _take_zoom(self, value: int) -> None:
        """Set by its slider, its box or its reset: the others follow."""

        self.zoom_slider.set_values([value])
        self.zoom_box.set_values([value])
        self.view_set.emit("zoom", value)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        if event.type() == QEvent.Type.PaletteChange:
            self._update_anchor_icons()

    def _update_anchor_icons(self) -> None:
        color = QColor(self.palette().color(self.foregroundRole()))

        for anchor, button in self.anchor_buttons.items():
            button.setIcon(QIcon(anchor_pixmap(anchor, color)))
