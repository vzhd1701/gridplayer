"""The colour behind the videos (#339): picked for the playlist, put on the
player and on the cells with no picture, with text that reads on it."""

import pytest
from PyQt6.QtCore import QRect, Qt
from PyQt6.QtGui import QColor, QIcon, QImage, QPainter, QPalette
from PyQt6.QtWidgets import QApplication, QWidget

import gridplayer.utils.theme.canvas as canvas
from gridplayer.main.init_resources import init_resources
from gridplayer.params.static import Background
from gridplayer.params.theme import apply_theme
from gridplayer.utils.theme.canvas import (
    background_color,
    contrast_ratio,
    set_canvas_color,
    text_color_on,
)
from gridplayer.utils.theme.theme_colors import THEME_DARK, THEME_LIGHT
from gridplayer.widgets.cell_chrome import (
    CHROME_ALPHA,
    DIM_ALPHA,
    MIN_CONTRAST,
    TEXT_ALPHA,
    chrome_color,
    paint_theme_icon,
    readable_alpha,
)
from gridplayer.widgets.empty_cell import EmptyCell
from gridplayer.widgets.held_place import HeldPlace
from gridplayer.widgets.video_status import VideoStatus

WINDOW = QPalette.ColorRole.Window
TEXT = QPalette.ColorRole.WindowText

# a few a viewer might pick: light, dark, mid and bright
PICKS = ["#ffffff", "#000000", "#777777", "#1e3a5f", "#f5e6a0", "#ff0000", "#00ff00"]


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _theme_colour_after():
    yield
    canvas._color = None
    canvas._player = None
    canvas._is_title_bar_themed = False


class TestPicked:
    def test_the_theme_is_none_of_its_own(self):
        assert background_color(Background.THEME, "#ff0000") is None

    def test_a_colour_picked(self):
        assert background_color(Background.CUSTOM, "#1e3a5f") == QColor("#1e3a5f")

    def test_a_colour_that_isnt_one_is_the_themes(self):
        # a playlist is a text file anybody can edit
        assert background_color(Background.CUSTOM, "not a colour") is None


class TestTextOnIt:
    def test_black_and_white_are_as_far_apart_as_can_be(self):
        assert contrast_ratio(QColor("#000000"), QColor("#ffffff")) == pytest.approx(21)

    @pytest.mark.parametrize(
        ("background", "text"),
        [
            ("#000000", "#ffffff"),
            ("#1e3a5f", "#ffffff"),
            ("#ffffff", "#000000"),
            ("#f5e6a0", "#000000"),
            ("#ff0000", "#000000"),
        ],
    )
    def test_whichever_reads_better(self, background, text):
        assert text_color_on(QColor(background)) == QColor(text)

    @pytest.mark.parametrize("background", PICKS)
    def test_it_always_reads(self, background):
        # the worst there is, a mid grey, still has 4.5 with one of them
        color = QColor(background)

        assert contrast_ratio(color, text_color_on(color)) >= 4.5


class TestTheGreysOnIt:
    @pytest.mark.parametrize("theme", [THEME_DARK, THEME_LIGHT])
    @pytest.mark.parametrize("alpha", [CHROME_ALPHA, DIM_ALPHA, TEXT_ALPHA])
    def test_the_themes_are_as_they_were(self, theme, alpha):
        fg, bg = QColor(theme["text"]), QColor(theme["window"])

        assert readable_alpha(fg, bg, alpha) == alpha

    @pytest.mark.parametrize("background", PICKS)
    @pytest.mark.parametrize("alpha", [CHROME_ALPHA, DIM_ALPHA, TEXT_ALPHA])
    def test_made_as_opaque_as_it_takes_to_read(self, background, alpha):
        widget = QWidget()
        _paint(widget, background)

        color = chrome_color(widget, alpha)
        shown = _over(color, QColor(background))

        assert contrast_ratio(shown, QColor(background)) >= MIN_CONTRAST[alpha]
        assert color.alpha() >= alpha

    def test_the_grooves_left_faint(self):
        assert readable_alpha(QColor("#000000"), QColor("#ff0000"), 40) == 40


class TestPutOn:
    def test_the_player_and_its_cells_only(self):
        player, cell, held, status, other = _player()

        set_canvas_color(player, QColor("#000000"))

        for widget in (player, cell, held, status):
            assert widget.palette().color(WINDOW) == QColor("#000000")
            assert widget.palette().color(TEXT) == QColor("#ffffff")
        # the overlay, a dialog: given none
        assert not other.testAttribute(Qt.WidgetAttribute.WA_SetPalette)

    def test_a_cell_made_after_takes_it(self):
        player, *_ = _player()
        set_canvas_color(player, QColor("#f5e6a0"))

        cell = EmptyCell(parent=player)

        assert cell.palette().color(WINDOW) == QColor("#f5e6a0")
        assert cell.palette().color(TEXT) == QColor("#000000")

    def test_the_title_bar_with_it_on_windows(self, monkeypatch):
        # on Windows 11 it is the player's background as well, coloured by
        # hand: as the window is shown, and now
        from gridplayer.utils.theme import win32_window

        colored = []
        monkeypatch.setattr(canvas.env, "IS_WINDOWS", True)
        monkeypatch.setattr(
            win32_window,
            "apply_native_background",
            lambda widget, create=True: colored.append(
                (widget, widget.palette().color(WINDOW).name(), create)
            ),
        )
        player, *_ = _player()

        set_canvas_color(player, QColor("#ff0000"))

        assert colored == [(player, "#ff0000", False)]

    def test_the_title_bar_kept_as_the_theme_has_it(self, monkeypatch):
        from gridplayer.utils.theme import win32_window

        colored = []
        monkeypatch.setattr(canvas.env, "IS_WINDOWS", True)
        monkeypatch.setattr(
            win32_window,
            "apply_native_background",
            lambda widget, create=True: colored.append(canvas.is_title_bar_themed()),
        )
        player, *_ = _player()
        set_canvas_color(player, QColor("#ff0000"))

        # the same colour, the title bar told again
        set_canvas_color(player, QColor("#ff0000"), is_title_bar_themed=True)

        assert colored == [False, True]

    def test_the_themes_again(self):
        player, cell, *_ = _player()
        theme = cell.palette().color(WINDOW)

        set_canvas_color(player, QColor("#ff0000"))
        set_canvas_color(player, None)

        assert player.palette().color(WINDOW) == theme
        assert cell.palette().color(WINDOW) == theme

    def test_kept_through_the_theme_applied_again(self):
        # the style sheet puts back the palette each had when first styled
        player, cell, *_ = _player()
        set_canvas_color(player, QColor("#1e3a5f"))

        app = QApplication.instance()
        style_sheet, palette, icons = app.styleSheet(), app.palette(), QIcon.themeName()
        try:
            apply_theme(app)

            assert player.palette().color(WINDOW) == QColor("#1e3a5f")
            assert cell.palette().color(WINDOW) == QColor("#1e3a5f")
        finally:
            # the others go by the plain app's: no style sheet stopping a
            # palette at a child
            app.setStyleSheet(style_sheet)
            app.setPalette(palette)
            QIcon.setThemeName(icons)


def test_an_icon_drawn_in_the_text_colour():
    # the icon sets are drawn for the theme's background: white ones on a
    # white background would be lost
    init_resources()
    theme = QIcon.themeName()
    QIcon.setThemeName("dark")

    widget = QWidget()
    _paint(widget, "#ffffff")
    image = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(0, 0, 0, 0))

    try:
        painter = QPainter(image)
        paint_theme_icon(painter, widget, "error", QRect(0, 0, 64, 64))
        painter.end()
    finally:
        QIcon.setThemeName(theme)

    drawn = [
        image.pixelColor(x, y)
        for x in range(64)
        for y in range(64)
        if image.pixelColor(x, y).alpha() == 255
    ]
    assert drawn
    assert all(color.lightness() < 20 for color in drawn)


def _paint(widget, background):
    palette = QPalette()
    palette.setColor(WINDOW, QColor(background))
    palette.setColor(TEXT, text_color_on(QColor(background)))
    widget.setPalette(palette)


def _over(color: QColor, background: QColor) -> QColor:
    t = color.alphaF()
    return QColor(
        round(color.red() * t + background.red() * (1 - t)),
        round(color.green() * t + background.green() * (1 - t)),
        round(color.blue() * t + background.blue() * (1 - t)),
    )


def _player():
    player = QWidget()
    cell = EmptyCell(parent=player)
    held = HeldPlace(parent=player)
    status = VideoStatus(parent=player, is_framed=True)
    other = QWidget(player)
    return player, cell, held, status, other
