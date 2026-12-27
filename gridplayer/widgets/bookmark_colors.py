"""The colours a bookmark can be given, and where they are picked.

A bookmark has no colour until it is given one, and is drawn in the
bookmarks' own amber till then. Those offered are bright, which keeps them
told apart through the overlay's half opacity over most of what a video
shows; any other can be picked by hand.

Wherever a colour is picked from a menu or shown in a list, it is shown on a
bookmark's marker, the shape the bar marks bookmarks with. Only the Rename
box picks from circles, as the video's own Rename box does.
"""

import base64
import functools
import math
from collections.abc import Callable, Iterable, Sequence

from PyQt6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QIconEngine,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPixmap,
)
from PyQt6.QtWidgets import QColorDialog, QHBoxLayout, QWidget

from gridplayer.utils.qt import translate
from gridplayer.utils.theme.theme_colors import current_colors
from gridplayer.widgets.bookmark_markers import (
    BOOKMARK_COLOR,
    BOOKMARK_MARKER,
    MarkerSize,
    draw_bookmark_marker,
    fill_bookmark_marker,
    marker_colors,
    marker_shape,
)
from gridplayer.widgets.color_palette import QColorCircle
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon

# How much of an icon's height its marker takes: in a menu, as much as the
# outline of the bookmark icons beside it takes of theirs (512 of 532); in a
# list, nearly all of its small box.
MENU_ICON_SHARE = 512 / 532
LIST_ICON_SHARE = 0.8

# The bookmark icons' outline (resources/icons/custom/bookmark*.svg), as a
# share of its height: its top corners rounded 48 of 512, and drawn 26 of 512
# thick, all of it inside.
ICON_CORNER_SHARE = 48 / 512
ICON_RIM_SHARE = 26 / 512

# Default stands a little apart from the colours in the Rename box: it is no
# colour, but the bookmarks' own.
DEFAULT_CIRCLE_GAP_PX = 8

# what the bookmarks of a menu have where they differ
_MIXED = object()

# the room after a marker drawn in a line of text, before the name it is of
TEXT_MARKER_GAP_PX = 3


def bookmark_color_presets() -> list[tuple[str, str]]:
    """The colours offered, with their names."""

    return [
        #: a bookmark's colour
        ("#ff3d3d", translate("Actions", "Red")),
        #: a bookmark's colour
        ("#ff4fb8", translate("Actions", "Pink")),
        #: a bookmark's colour
        ("#b36bff", translate("Actions", "Purple")),
        #: a bookmark's colour
        ("#3d8bff", translate("Actions", "Blue")),
        #: a bookmark's colour
        ("#1fd6e8", translate("Actions", "Cyan")),
        #: a bookmark's colour
        ("#3ddc5a", translate("Actions", "Green")),
        #: a bookmark's colour
        ("#ffffff", translate("Actions", "White")),
    ]


def _icon_outline(middle_x: float, top: float, size: MarkerSize) -> QPainterPath:
    """A marker as the bookmark icons outline it: the bar's, its top
    corners rounded."""

    radius = size.height * ICON_CORNER_SHARE

    left = middle_x - size.half_width
    right = middle_x + size.half_width
    sides = top + size.height - size.point

    path = QPainterPath()
    path.moveTo(left, top + radius)
    path.arcTo(QRectF(left, top, radius * 2, radius * 2), 180, -90)
    path.lineTo(right - radius, top)
    path.arcTo(QRectF(right - radius * 2, top, radius * 2, radius * 2), 90, -90)
    path.lineTo(right, sides)
    path.lineTo(middle_x, top + size.height)
    path.lineTo(left, sides)
    path.closeSubpath()

    return path


def _rim_inside(shape: QPainterPath, width: float) -> QPainterPath:
    """A rim this wide round the inside of a shape, as the icons' outlines
    are drawn: inside it, none of it past its edge."""

    stroker = QPainterPathStroker()
    stroker.setWidth(width * 2)
    stroker.setJoinStyle(Qt.PenJoinStyle.MiterJoin)

    return shape.intersected(stroker.createStroke(shape))


class _MarkerIconEngine(QIconEngine):
    """A bookmark's marker in its colours, standing in the middle of the
    icon, as big a share of its height as it is told, at whatever size and
    scale the icon is drawn. Without colours, in all of them: any colour."""

    def __init__(self, colors: Sequence[QColor], rim: QColor, share: float) -> None:
        super().__init__()

        self._colors = colors
        self._rim = QColor(rim)
        self._share = share

    def paint(
        self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State
    ) -> None:
        scale = rect.height() * self._share / BOOKMARK_MARKER.height
        size = MarkerSize(*(dimension * scale for dimension in BOOKMARK_MARKER))

        middle_x = rect.x() + rect.width() / 2
        top = rect.y() + (rect.height() - size.height) / 2
        shape = _icon_outline(middle_x, top, size)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if mode == QIcon.Mode.Disabled:
            painter.setOpacity(0.4)

        fill_bookmark_marker(painter, shape, self._fills(shape))
        painter.fillPath(_rim_inside(shape, size.height * ICON_RIM_SHARE), self._rim)

        painter.restore()

    def _fills(self, shape: QPainterPath) -> Sequence[QColor | QBrush]:
        if self._colors:
            return self._colors

        bounds = shape.boundingRect()
        hues = QLinearGradient(QPointF(bounds.left(), 0), QPointF(bounds.right(), 0))

        for step in range(7):
            hues.setColorAt(step / 6, QColor.fromHsvF(step / 6 % 1, 0.75, 1))

        return [QBrush(hues)]

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        self.paint(painter, QRect(QPoint(0, 0), size), mode, state)
        painter.end()

        return pixmap

    def clone(self) -> QIconEngine:
        return _MarkerIconEngine(self._colors, self._rim, self._share)


def _menu_rim() -> QColor:
    return QColor(current_colors()["text"])


def bookmark_icon(
    colors: Iterable[str | None],
    rim: QColor | None = None,
    share: float = MENU_ICON_SHARE,
) -> QIcon:
    """A marker in the colours of these bookmarks, as the bar would draw
    theirs: None for one in the bookmarks' own. Rimmed in the menus' text
    colour unless told otherwise."""

    rim = _menu_rim() if rim is None else rim

    return QIcon(_MarkerIconEngine(marker_colors(colors), rim, share))


def _text_marker_size() -> tuple[int, int]:
    """How big a marker drawn in a line of text is, its rim and the room
    after it all in."""

    size = BOOKMARK_MARKER

    width = math.ceil(size.half_width * 2) + 1 + TEXT_MARKER_GAP_PX
    height = math.ceil(size.height) + 1

    return width, height


@functools.lru_cache(maxsize=64)
def _text_marker_png(color: str | None, rim_rgba: int, scale: int) -> bytes:
    size = BOOKMARK_MARKER
    width, height = _text_marker_size()

    image = QImage(
        width * scale, height * scale, QImage.Format.Format_ARGB32_Premultiplied
    )
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.scale(scale, scale)

    draw_bookmark_marker(
        painter,
        marker_shape(size.half_width + 0.5, 0.5, size),
        marker_colors([color]),
        QColor.fromRgba(rim_rgba),
    )

    painter.end()

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")

    return bytes(data)


def text_marker_html(color: str | None, rim: QColor, scale: int) -> str:
    """A bookmark's marker in its colour, as the bar draws it, to stand in
    a line of rich text, with room after it for the name; drawn at the
    screen's scale.

    It stands on the baseline as a capital does, and is about as tall as
    one. vertical-align: middle would centre it on a quarter of the
    font's x-height, which Qt has as 3 px for Hack on Windows: the marker
    hung below the digits and made the line taller than the text's."""

    width, height = _text_marker_size()

    png = _text_marker_png(color, rim.rgba(), scale)
    src = "data:image/png;base64," + base64.b64encode(png).decode("ascii")

    return f'<img src="{src}" width="{width}" height="{height}">'


def _any_color_icon(rim: QColor) -> QIcon:
    return QIcon(_MarkerIconEngine([], rim, MENU_ICON_SHARE))


def bookmark_color_menu(
    parent: QWidget,
    colors: Iterable[str | None],
    slot_for: Callable[[str | None], Callable[..., object]],
    custom_slot: Callable[..., object],
) -> CustomMenu:
    """The Color menu of bookmarks with these colours: Default, the
    bookmarks' own, which is no colour; the bright ones; then any other,
    picked by hand.

    The one they all have is ticked, none where they differ. slot_for gives
    the slot a colour's item is to call, custom_slot is called for one to be
    picked by hand.
    """

    colors = list(colors)
    shared = colors[0] if colors and colors.count(colors[0]) == len(colors) else _MIXED
    presets = bookmark_color_presets()
    rim = _menu_rim()

    menu = CustomMenu(parent=parent)
    menu.setTitle(translate("Actions", "Color"))
    menu.setIcon(bookmark_icon(colors, rim))

    def add(color: str | None, title: str) -> None:
        icon = checked_icon(bookmark_icon([color], rim), is_choice=True)
        action = menu.addAction(icon, title)
        action.setCheckable(True)
        action.setChecked(shared == color)
        action.triggered.connect(slot_for(color))

    add(None, translate("Actions", "Default"))

    menu.addSeparator()

    for color, title in presets:
        add(color, title)

    menu.addSeparator()

    # one picked by hand shows itself here, and is ticked
    is_custom = isinstance(shared, str) and shared not in dict(presets)

    custom = menu.addAction(
        checked_icon(
            bookmark_icon([shared], rim) if is_custom else _any_color_icon(rim),
            is_choice=True,
        ),
        translate("Actions", "Custom…"),
    )
    custom.setCheckable(True)
    custom.setChecked(is_custom)
    custom.triggered.connect(custom_slot)

    return menu


def color_picked_by_hand(parent: QWidget | None, color: str | None) -> str | None:
    """A colour picked by hand, starting from the one there is; None where
    the picking was given up."""

    picked = QColorDialog.getColor(
        QColor(color or BOOKMARK_COLOR),
        parent,
        translate("Dialog - Rename video - Select color", "Select color", "Header"),
    )

    if not picked.isValid():
        return None

    return picked.name()


class BookmarkColorPalette(QWidget):
    """The colours a bookmark can be given, as circles in a row, the way the
    video's own colour is picked: Default first, the bright ones, and one to
    pick by hand."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._default = QColorCircle(QColor(BOOKMARK_COLOR), parent=self)
        self._default.setToolTip(translate("Actions", "Default"))

        self._presets: dict[str, QColorCircle] = {}

        for color, title in bookmark_color_presets():
            circle = QColorCircle(QColor(color), parent=self)
            circle.setToolTip(title)
            self._presets[color] = circle

        self._custom = QColorCircle(None, is_custom=True, parent=self)
        self._custom.setToolTip(translate("Actions", "Custom…"))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._default)
        layout.addSpacing(DEFAULT_CIRCLE_GAP_PX)

        for circle in self._presets.values():
            layout.addWidget(circle)

        layout.addWidget(self._custom)

        self._default.setChecked(True)

    @property
    def color(self) -> str | None:
        """The one picked, None for Default."""

        for color, circle in self._presets.items():
            if circle.isChecked():
                return color

        if self._custom.isChecked() and self._custom.color is not None:
            return self._custom.color.name()

        return None

    @color.setter
    def color(self, color: str | None) -> None:
        if color is None:
            self._default.setChecked(True)
        elif color in self._presets:
            self._presets[color].setChecked(True)
        else:
            self._custom.color = QColor(color)
            self._custom.setChecked(True)
