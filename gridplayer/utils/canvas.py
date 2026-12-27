"""The colour behind the videos: around and between the cells, and on the
cells that have no picture (empty, stopped, loading, failed, playing sound
only), picked for the playlist.

A palette set on the player doesn't reach the cells: Qt's style sheet
style, which the app's theme brings in, stops it at every child. So each
of those widgets is coloured itself, as it is made (take_canvas_color) and
when the colour changes (set_canvas_color, for those marked is_on_canvas).

What is drawn on them takes its colour from the same palette, so the text
on a picked colour is black or white, whichever reads better on it.
"""

from PyQt6 import sip
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QWidget

from gridplayer.params import env
from gridplayer.params.static import Background

BLACK = QColor("#000000")
WHITE = QColor("#ffffff")

# None for the theme's own
_color: QColor | None = None
# the window it is put on
_player: QWidget | None = None
# its title bar left in the theme's colour (Windows 11)
_is_title_bar_themed = False


def background_color(background: Background, custom: str) -> QColor | None:
    """The colour picked, None for the theme's own; the theme's for a
    custom colour that isn't one."""

    if background is Background.CUSTOM:
        color = QColor(custom)
        return color if color.isValid() else None

    return None


def _luminance(color: QColor) -> float:
    """As WCAG has it: how light it looks, 0 to 1."""

    def channel(value: int) -> float:
        share = value / 255
        if share <= 0.03928:
            return share / 12.92
        return ((share + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.red())
        + 0.7152 * channel(color.green())
        + 0.0722 * channel(color.blue())
    )


def contrast_ratio(one: QColor, other: QColor) -> float:
    """As WCAG has it: 1 for the same, 21 for black and white."""

    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def text_color_on(background: QColor) -> QColor:
    """Black or white, whichever reads better on it."""

    if contrast_ratio(background, BLACK) >= contrast_ratio(background, WHITE):
        return QColor(BLACK)
    return QColor(WHITE)


def take_canvas_color(widget: QWidget) -> None:
    """The colour picked, and the text on it, on a widget being made."""

    if _color is not None:
        _paint(widget)


def _paint(widget: QWidget) -> None:
    # only these two roles its own, the rest the theme's as they follow it;
    # neither for the theme's own colour
    palette = QPalette()

    if _color is not None:
        palette.setColor(QPalette.ColorRole.Window, _color)
        palette.setColor(QPalette.ColorRole.WindowText, text_color_on(_color))

    widget.setPalette(palette)


def is_title_bar_themed() -> bool:
    return _is_title_bar_themed


def set_canvas_color(
    player: QWidget, color: QColor | None, *, is_title_bar_themed: bool = False
) -> None:
    """Behind the videos, and on the cells there are: those made later take
    it as they are made. On Windows 11 on the player's title bar too,
    unless that is to be left in the theme's colour."""

    global _color, _player, _is_title_bar_themed

    _player = player
    if color == _color and is_title_bar_themed == _is_title_bar_themed:
        return

    _color = None if color is None else QColor(color)
    _is_title_bar_themed = is_title_bar_themed
    repaint_canvas()


def repaint_canvas() -> None:
    """The colour put on again: the style sheet's style puts back the
    palette each widget had when it was first styled whenever the theme is
    applied again (see apply_theme), over the one given it since."""

    if _player is None or sip.isdeleted(_player):
        return

    _paint(_player)

    for widget in _player.findChildren(QWidget):
        if getattr(widget, "is_on_canvas", False):
            _paint(widget)

    # the GL surface clears to the player's colour, at its own paint
    for widget in _player.findChildren(QWidget):
        widget.update()

    # on Windows 11 the title bar is the background too, coloured by hand
    if env.IS_WINDOWS:
        from gridplayer.utils.system.win32_window import apply_native_background

        apply_native_background(_player, create=False)
