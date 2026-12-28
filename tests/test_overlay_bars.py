"""The seek and the volume bars over a video: how their parts are painted."""

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QMouseEvent, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.widgets.video_overlay_bars import (
    OVERLAY_ACTIVITY_EVENT,
    OverlayProgressBar,
    OverlaySeekLine,
    OverlayVolumeBar,
)
from gridplayer.widgets.video_overlay_base import BOX_RADIUS

DARK_PICTURE = QColor("#101010")


def _over_dark_picture(bar):
    image = QImage(bar.size(), QImage.Format.Format_RGB32)
    image.fill(DARK_PICTURE)

    painter = QPainter(image)
    bar.render(painter, QPoint(0, 0))
    painter.end()

    return image


def _corner_pixels(image, corners):
    reach = int(BOX_RADIUS) + 1

    for corner_x, corner_y in corners:
        for dx in range(reach):
            for dy in range(reach):
                x = corner_x + dx if corner_x == 0 else corner_x - dx
                y = corner_y + dy if corner_y == 0 else corner_y - dy

                yield QColor(image.pixel(x, y))


def _assert_only_progress_and_picture(pixels, progress):
    """Each pixel the progress over the picture, partly or wholly, with none
    of the box's own fill showing round it."""

    for pixel in pixels:
        share = (pixel.red() - DARK_PICTURE.red()) / (
            progress.red() - DARK_PICTURE.red()
        )

        green = DARK_PICTURE.green() + share * (progress.green() - DARK_PICTURE.green())

        assert pixel.green() == pytest.approx(green, abs=3), pixel.name()


@pytest.fixture
def seek_bar():
    bar = OverlayProgressBar()
    bar.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    bar.resize(200, 23)
    bar.color = QColor(Qt.GlobalColor.white)

    yield bar

    bar.close()


@pytest.fixture
def volume_bar():
    bar = OverlayVolumeBar()
    bar.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    bar.resize(23, 100)
    bar.color = QColor(Qt.GlobalColor.white)

    yield bar

    bar.close()


class TestRoundedCorners:
    def test_the_seek_bar_has_no_pale_fringe_round_the_progress(self, seek_bar):
        seek_bar.position = 0.5

        image = _over_dark_picture(seek_bar)
        bottom = image.height() - 1

        _assert_only_progress_and_picture(
            _corner_pixels(image, [(0, 0), (0, bottom)]), seek_bar.color_progress
        )

    def test_the_volume_bar_has_no_pale_fringe_round_the_volume(self, volume_bar):
        volume_bar.set_volume(0.5, 1.0)

        image = _over_dark_picture(volume_bar)
        right = image.width() - 1
        bottom = image.height() - 1

        _assert_only_progress_and_picture(
            _corner_pixels(image, [(0, bottom), (right, bottom)]),
            volume_bar.color_progress,
        )


class TestAheadOfTheMouse:
    def test_it_stands_apart_from_the_bar_over_a_dark_picture(self, seek_bar):
        seek_bar.position = 0.2
        seek_bar.progress_select_x = 150
        seek_bar.underMouse = lambda: True

        image = _over_dark_picture(seek_bar)
        middle = image.height() // 2

        ahead = QColor(image.pixel(100, middle))
        rest = QColor(image.pixel(180, middle))

        assert ahead.name() == seek_bar.color_ahead.name()
        assert ahead.blue() - ahead.red() > 60
        assert abs(rest.blue() - rest.red()) < 5


class TestPastFull:
    """A video whose volume may go past 100%: the bar spans to its maximum."""

    def test_its_volume_over_the_whole_reach(self, volume_bar):
        volume_bar.set_volume(1.5, 2.0)

        assert volume_bar.position == 0.75

    def test_past_100_lighter_and_100_marked(self, volume_bar):
        volume_bar.set_volume(2.0, 2.0)

        image = _over_dark_picture(volume_bar)
        middle = image.width() // 2
        full = volume_bar._full_y()

        below = QColor(image.pixel(middle, full + 10))
        above = QColor(image.pixel(middle, full - 10))
        mark = QColor(image.pixel(middle, full))

        assert below.name() == volume_bar.color_progress.name()
        assert above.name() != below.name()
        assert above.lightness() > below.lightness()
        assert mark.name() == volume_bar.color_full_mark.name()

    def test_nothing_marked_with_nothing_past_100(self, volume_bar):
        volume_bar.set_volume(1.0, 1.0)

        image = _over_dark_picture(volume_bar)
        middle = image.width() // 2

        assert {QColor(image.pixel(middle, y)).name() for y in range(10, 80)} == {
            volume_bar.color_progress.name()
        }

    def test_a_drag_near_100_held_to_it(self, volume_bar):
        volume_bar.set_volume(0.5, 2.0)
        picked = []
        volume_bar.position_changed.connect(picked.append)

        full = volume_bar._full_y()
        volume_bar._update_position(full + 2)
        volume_bar._update_position(full - 23)

        assert picked == [1.0, pytest.approx(1.5, abs=0.01)]


def _picked(bar):
    picked = []
    bar.position_changed.connect(picked.append)
    return picked


@pytest.fixture
def held(monkeypatch):
    """The left button held, as the bars ask of Qt while the mouse moves."""

    monkeypatch.setattr(
        QGuiApplication, "mouseButtons", lambda: Qt.MouseButton.LeftButton
    )


def _move(bar, x, y, buttons=Qt.MouseButton.NoButton):
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(x, y),
        QPointF(bar.mapToGlobal(QPoint(x, y))),
        Qt.MouseButton.NoButton,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(bar, move)


@pytest.fixture
def over_a_video(delete_after):
    """A widget the bars are on: the news it had that the mouse is busy, and
    the moves over a bar that came on to it."""

    class Overlay(QWidget):
        busy = 0
        moves = 0

        def __init__(self):
            super().__init__()
            self.setMouseTracking(True)

        def mouseMoveEvent(self, event):
            self.moves += 1

        def event(self, event):
            if event.type() == OVERLAY_ACTIVITY_EVENT:
                self.busy += 1
            return super().event(event)

    return delete_after(Overlay())


class TestSeekBarByTheMouse:
    @pytest.fixture
    def bar(self, seek_bar, over_a_video):
        seek_bar.setParent(over_a_video)
        return seek_bar

    def test_a_click_goes_there(self, bar):
        picked = _picked(bar)

        QTest.mousePress(bar, Qt.MouseButton.LeftButton, pos=QPoint(50, 10))
        QTest.mousePress(bar, Qt.MouseButton.RightButton, pos=QPoint(150, 10))

        assert picked == [0.25]

    @pytest.mark.parametrize(("x", "to"), [(50, 0.25), (-30, 0.0), (900, 1.0)])
    def test_a_drag_goes_along_no_further_than_its_ends(
        self, bar, over_a_video, held, x, to
    ):
        picked = _picked(bar)

        _move(bar, x, 10)

        assert picked == [to]
        assert (over_a_video.busy, over_a_video.moves) == (1, 0)

    def test_only_pointed_at_it_tells_where(self, bar, over_a_video):
        picked, over = _picked(bar), []
        bar.mouse_over.connect(lambda _pos, at, width: over.append((at, width)))

        _move(bar, 50, 10)

        assert picked == []
        assert over == [(0.25, 200)]
        assert (over_a_video.busy, over_a_video.moves) == (0, 1)

    def test_left_it_says_so(self, bar):
        left = []
        bar.mouse_left.connect(lambda: left.append(True))

        QApplication.sendEvent(bar, QEvent(QEvent.Type.Leave))

        assert left == [True]


class TestVolumeBarByTheMouse:
    @pytest.fixture
    def bar(self, volume_bar, over_a_video):
        volume_bar.setParent(over_a_video)
        volume_bar.set_volume(0.5, 1.0)
        return volume_bar

    def test_a_click_sets_it_from_the_bottom_up(self, bar):
        picked = _picked(bar)

        QTest.mousePress(
            bar, Qt.MouseButton.LeftButton, pos=QPoint(5, bar.height() // 4)
        )
        QTest.mousePress(bar, Qt.MouseButton.RightButton, pos=QPoint(5, 1))

        assert picked == [pytest.approx(0.75, abs=0.01)]

    @pytest.mark.parametrize(("y", "to"), [(-30, 1.0), (900, 0.0)])
    def test_a_drag_stops_at_its_ends(self, bar, over_a_video, held, y, to):
        picked = _picked(bar)

        _move(bar, 5, y)

        assert picked == [to]
        assert (over_a_video.busy, over_a_video.moves) == (1, 0)

    def test_only_pointed_at_it_sets_nothing(self, bar, over_a_video):
        picked = _picked(bar)

        _move(bar, 5, 5)

        assert picked == []
        assert (over_a_video.busy, over_a_video.moves) == (0, 1)

    @pytest.mark.parametrize("above", [True, False])
    def test_the_part_up_to_the_mouse_stands_apart(self, bar, above):
        height = bar.height()
        mouse = height // 4 if above else height * 3 // 4

        parts = bar._filled_parts(mouse)

        # one above the other, from the higher of the two to the bottom
        rects = sorted((rect for rect, _color in parts), key=lambda rect: rect.top())
        assert rects[0].top() == min(mouse, height - height // 2)
        assert rects[0].bottom() + 1 == rects[1].top()
        assert rects[1].bottom() + 1 == height
        assert parts[0][1] != parts[1][1]


class TestSeekLineByTheMouse:
    @pytest.fixture
    def line(self, over_a_video):
        line = OverlaySeekLine(parent=over_a_video)
        line.resize(200 + 2 * line._inset, 10)
        return line

    def test_a_drag_goes_along(self, line, over_a_video):
        picked = _picked(line)

        _move(line, line._inset + 50, 5, Qt.MouseButton.LeftButton)
        _move(line, -30, 5, Qt.MouseButton.LeftButton)
        _move(line, 900, 5, Qt.MouseButton.LeftButton)

        assert picked == [0.25, 0.0, 1.0]
        assert (over_a_video.busy, over_a_video.moves) == (3, 0)

    def test_with_another_button_it_goes_nowhere(self, line, over_a_video):
        picked = _picked(line)

        _move(line, 50, 5, Qt.MouseButton.RightButton)

        assert picked == []
        assert (over_a_video.busy, over_a_video.moves) == (0, 1)
