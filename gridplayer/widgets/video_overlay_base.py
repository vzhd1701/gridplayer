"""What everything the overlay draws over a video is made of: its boxes, their
shadow, and a widget of its own."""

from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPoint, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.utils.there import there

# The overlay's boxes over a video: the fill lets the picture through, what
# is written and drawn on it does not, and a soft shadow round each box gives
# it an edge over a picture as light as the fill itself.
BOX_FILL_ALPHA = 0.7
BOX_RADIUS = 4.0
BOX_SHADOW_RINGS = 4
BOX_SHADOW_DROP = 1
BOX_SHADOW_ALPHA = 0.45

# how far round a box its shadow reaches, for what is painted again with it
BOX_SHADOW_MARGIN = BOX_SHADOW_RINGS + BOX_SHADOW_DROP + 1


def mixed_color(color: QColor, other: QColor, amount: float) -> QColor:
    """The colour with this much of the other in it."""

    return QColor.fromRgbF(
        *(
            channel + (other_channel - channel) * amount
            for channel, other_channel in zip(color.getRgbF()[:3], other.getRgbF()[:3])
        )
    )


def _theme_color(role: QPalette.ColorRole) -> QColor:
    """The theme's, as apply_theme put it in the app's palette: read there
    at each paint, rather than from the settings and the system again."""

    return QApplication.palette().color(role)


def paint_faded(
    painter: QPainter, area: QRect, opacity: float, paint: Callable[[QPainter], None]
) -> None:
    """What paint draws in area, let through as one, this much of it: drawn
    faded stroke by stroke, a glyph's strokes would come out darker where
    they cross, and a glyph solid on a faded disc reads as a dark disc on the
    picture. Made anew at every paint."""

    device = there(painter.device(), "The painter has nothing to paint on")
    ratio = device.devicePixelRatioF()
    layer = QImage(
        round(area.width() * ratio),
        round(area.height() * ratio),
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    layer.setDevicePixelRatio(ratio)
    layer.fill(Qt.GlobalColor.transparent)

    layer_painter = QPainter(layer)
    layer_painter.translate(-area.topLeft())
    paint(layer_painter)
    layer_painter.end()

    painter.setOpacity(opacity)
    painter.drawImage(area.topLeft(), layer)


def paint_box_shadow(painter: QPainter, path: QPainterPath, peak_alpha: float) -> None:
    """A soft shadow round a box, outside it only: strokes along its edge,
    fainter the wider, adding up to darkest at the edge, a pixel lower.

    The box's own fill lets the picture through, so the shadow is kept out
    from under it, or the box would come out darker than its colour.
    """

    rings = BOX_SHADOW_RINGS
    step_alpha = peak_alpha / (rings / 2)

    bounds = path.boundingRect().adjusted(
        -rings - 1, -rings - 1, rings + 1, rings + BOX_SHADOW_DROP + 1
    )

    outside = QPainterPath()
    outside.addRect(bounds)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setClipPath(outside.subtracted(path))
    painter.setBrush(Qt.BrushStyle.NoBrush)

    shadow = path.translated(0, BOX_SHADOW_DROP)

    for ring in range(rings, 0, -1):
        color = QColor(0, 0, 0)
        color.setAlphaF(step_alpha * (1 - ring / (rings + 1)))

        pen = QPen(color, ring * 2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(shadow)

    painter.restore()


def _box_shadow_pixmap(path: QPainterPath, dpr: float) -> tuple[QPixmap, QPoint]:
    """The shadow round a box, drawn on a pixmap of its own, and where that
    goes in the box's coordinates."""

    reach = BOX_SHADOW_MARGIN
    rect = path.boundingRect().toAlignedRect().adjusted(-reach, -reach, reach, reach)

    pixmap = QPixmap(rect.size() * dpr)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.translate(-rect.topLeft())
    paint_box_shadow(painter, path, BOX_SHADOW_ALPHA)
    painter.end()

    return pixmap, rect.topLeft()


def rounded_rect_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()

    if radius > 0:
        path.addRoundedRect(rect, radius, radius)
    else:
        path.addRect(rect)

    return path


class OverlayWidget(QWidget):
    padding = 10
    font_height = 13

    # whether the overlay casts a soft shadow round its box, see OverlayBlock
    casts_shadow = True
    # whether its fill lets the picture through as the playlist's Opacity
    # says, see OverlayBlock.apply_rules
    has_box_fill = True

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._color = QColor(Qt.GlobalColor.white)

        # drawn solid where nothing is to show through it, as in the
        # Bookmarks dialog: no see-through fill, no rounded corners
        self._is_solid = False

        # how much of the picture its box's fill hides: the playlist's
        # Opacity, see OverlayBlock.apply_rules
        self._fill_alpha = BOX_FILL_ALPHA

        # over a cell with no picture, a stopped, loading or failed one,
        # drawn as the app's own boxes are, see OverlayBlock.set_is_on_chrome
        self._is_on_chrome = False

        # its shadow, drawn once for as long as its box stays as it is: the
        # box's outline and the pixel ratio it was drawn at, the pixmap,
        # and where that goes
        self._shadow: tuple[QPainterPath, float, QPixmap, QPoint] | None = None

        # These widgets paint their own pixels. A system/style fill would be
        # opaque and shows up as a solid box under translucent compositing.
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAutoFillBackground(False)

        self.setMinimumHeight(self.box_height())

    def box_height(self) -> int:
        """How tall a box of one line is."""

        return self.font_height + self.padding

    def set_solid(self, is_solid: bool) -> None:
        """Solid, rather than see-through over a video: see _is_solid."""

        self._is_solid = is_solid
        self.update()

    @property
    def fill_alpha(self) -> float:
        return self._fill_alpha

    def set_fill_alpha(self, alpha: float) -> None:
        if alpha != self._fill_alpha:
            self._fill_alpha = alpha
            self.update()

    def set_on_chrome(self, is_on_chrome: bool) -> None:
        if self._is_on_chrome == is_on_chrome:
            return

        self._is_on_chrome = is_on_chrome
        self.update()

    def box_rect(self) -> QRectF:
        """Where its box is, in its own coordinates."""

        return QRectF(self.rect())

    def shadow(self) -> tuple[QPixmap, QPoint] | None:
        """Its shadow, see OverlayBlock, and where it goes in its own
        coordinates; None with no box."""

        path = self.box_path()

        if path.isEmpty():
            return None

        dpr = self.devicePixelRatioF()
        cached = self._shadow

        if cached is None or cached[0] != path or cached[1] != dpr:
            cached = (path, dpr, *_box_shadow_pixmap(path, dpr))
            self._shadow = cached

        return cached[2], cached[3]

    def box_path(self, inset: float = 0.0) -> QPainterPath:
        """Its box's outline: rounded but where it is solid. Inset, for a
        rim drawn along the inside of it."""

        rect = self.box_rect().adjusted(inset, inset, -inset, -inset)

        if self._is_solid:
            return rounded_rect_path(rect, 0)

        return rounded_rect_path(rect, max(BOX_RADIUS - inset, 0))

    @property
    def fill_color(self) -> QColor:
        """What its box is filled with: the video's colour, letting the
        picture through; over a cell with no picture, the theme's base."""

        if self._is_on_chrome:
            return _theme_color(QPalette.ColorRole.Base)

        color = QColor(self.color)

        if not self._is_solid:
            color.setAlphaF(self._fill_alpha)

        return color

    @property
    def text_color(self) -> QColor:
        """What is written and drawn on its box, never see-through."""

        if self._is_on_chrome:
            return _theme_color(QPalette.ColorRole.Text)

        return self.color_contrast

    @property
    def hover_fill_color(self) -> QColor:
        """Its box under the mouse, for one that is clicked."""

        if self._is_on_chrome:
            return _theme_color(QPalette.ColorRole.Highlight)

        if self._is_solid:
            return self.color_contrast_mid

        color = QColor(self.color_contrast)
        color.setAlphaF(self._fill_alpha)

        return color

    @property
    def hover_text_color(self) -> QColor:
        if self._is_on_chrome:
            return _theme_color(QPalette.ColorRole.Text)

        return QColor(self.color)

    def paint_box(self, painter: QPainter, fill: QColor | None = None) -> None:
        """Its box, filled. Its edge is the shadow round it, the same over a
        cell with no picture as over a video, for the box to look as large:
        a line inside its edge makes it look smaller."""

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, not self._is_solid)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillPath(self.box_path(), self.fill_color if fill is None else fill)
        painter.restore()

    @property
    def color(self) -> QColor:
        return self._color

    @color.setter
    def color(self, color: QColor | str) -> None:
        self._color = QColor(color)
        self.update()

    @property
    def color_contrast(self) -> QColor:
        lightness = 0 if self.color.lightness() > 127 else 255

        return QColor.fromHsl(self.color.hue(), self.color.saturation(), lightness)

    @property
    def color_contrast_mid(self) -> QColor:
        if self.color.lightness() > 127:
            lightness = self.color.lightness() - 100
        else:
            lightness = self.color.lightness() + 100

        return QColor.fromHsl(self.color.hue(), self.color.saturation(), lightness)


def small_font(font: QFont, scale: float) -> QFont:
    """The font made smaller, sized in points or in pixels."""

    font = QFont(font)

    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() * scale)
    else:
        font.setPixelSize(max(1, round(font.pixelSize() * scale)))

    return font
