"""The overlay's layouts by its cell's size: Full, Compact (all but the size
buttons), Strip (the title, parameters and close; play, previous and next,
and the bar) and Mini (play, previous and next, close and a line along the
bottom edge to seek with)."""

from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.params.static import OverlayPart
from gridplayer.widgets.video_overlay import (
    LAYOUT_SLACK_PX,
    OverlayBlock,
    OverlayLayout,
    OverlayMode,
    layout_for,
)


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    overlay.resize(640, 360)
    overlay.show()
    overlay.set_label("a video.mp4")
    overlay.set_position(1000, 100_000)
    overlay.set_list_place("3/12")
    overlay.set_can_step(True)
    overlay.set_cell_size_controls(is_shown=True, has_picker=True)
    yield overlay
    overlay.close()


NAMES = (
    "label_text",
    "list_place_button",
    "parameters_button",
    "exit_button",
    "play_pause_button",
    "previous_file_button",
    "next_file_button",
    "label_progress",
    "progress_bar",
    "volume_button",
    "volume_bar",
    "cell_bigger_button",
    "play_button",
)


def _shown(overlay) -> set[str]:
    if overlay.control_widget.isHidden():
        return set()
    return {name for name in NAMES if not getattr(overlay, name).isHidden()}


class TestLayoutFor:
    @pytest.mark.parametrize(
        ("size", "layout"),
        [
            ((560, 300), OverlayLayout.FULL),
            ((559, 300), OverlayLayout.COMPACT),
            ((1200, 299), OverlayLayout.COMPACT),
            ((300, 160), OverlayLayout.COMPACT),
            ((299, 400), OverlayLayout.STRIP),
            ((160, 90), OverlayLayout.STRIP),
            ((1200, 89), OverlayLayout.MINI),
            ((40, 30), OverlayLayout.MINI),
        ],
    )
    def test_by_its_size(self, size, layout):
        assert layout_for(*size, None) is layout

    def test_goes_down_only_past_the_line(self):
        full = OverlayLayout.FULL

        assert layout_for(560 - LAYOUT_SLACK_PX, 300, full) is full
        assert layout_for(560 - LAYOUT_SLACK_PX - 1, 300, full) is (
            OverlayLayout.COMPACT
        )

    def test_comes_back_only_past_the_line(self):
        compact = OverlayLayout.COMPACT

        assert layout_for(560 + LAYOUT_SLACK_PX - 1, 400, compact) is compact
        assert layout_for(560 + LAYOUT_SLACK_PX, 400, compact) is (OverlayLayout.FULL)

    def test_down_by_more_than_one(self):
        assert layout_for(100, 60, OverlayLayout.FULL) is OverlayLayout.MINI


class TestLayouts:
    def test_full_has_them_all(self, overlay):
        assert overlay.layout_shown is OverlayLayout.FULL
        assert set(NAMES) - {"play_button"} <= _shown(overlay)

    def test_compact_has_all_but_the_size_buttons(self, overlay):
        overlay.resize(400, 220)

        assert overlay.layout_shown is OverlayLayout.COMPACT
        assert _shown(overlay) == set(NAMES) - {"play_button", "cell_bigger_button"}

    def test_strip_has_the_title_parameters_close_play_steps_and_the_bar(self, overlay):
        overlay.resize(240, 135)

        assert overlay.layout_shown is OverlayLayout.STRIP
        assert _shown(overlay) == {
            "label_text",
            "parameters_button",
            "exit_button",
            "play_pause_button",
            "previous_file_button",
            "next_file_button",
            "progress_bar",
        }
        assert overlay.seek_line.isHidden()

    def test_strip_keeps_them_down_to_its_line(self, overlay):
        overlay.resize(400, 220)
        overlay.resize(160, 135)

        assert overlay.layout_shown is OverlayLayout.STRIP
        assert {
            "parameters_button",
            "previous_file_button",
            "next_file_button",
            "progress_bar",
        } <= _shown(overlay)

    def test_strip_with_no_bar_has_the_time(self, overlay):
        overlay.apply_rules(
            OverlayRules(parts=frozenset(OverlayPart) - {OverlayPart.SEEK_BAR})
        )
        # Strip by its width, with room for the time
        overlay.resize(299, 135)

        assert overlay.layout_shown is OverlayLayout.STRIP
        assert "label_progress" in _shown(overlay)

    def test_mini_has_play_close_and_the_line(self, overlay):
        overlay.resize(140, 80)

        assert overlay.layout_shown is OverlayLayout.MINI
        assert _shown(overlay) == {
            "exit_button",
            "play_pause_button",
            "previous_file_button",
            "next_file_button",
        }
        assert overlay.seek_line.isVisible()

        line = overlay.seek_line.geometry()
        assert line.bottom() == overlay.rect().bottom()
        assert line.width() == overlay.width()

    def test_the_line_doesnt_cover_the_buttons(self, overlay):
        overlay.resize(140, 80)
        overlay.lay_out_now()

        play = overlay.play_pause_button
        play_rect = play.geometry().translated(
            play.parent().mapTo(overlay, play.pos()) - play.pos()
        )

        assert not play_rect.intersects(overlay.seek_line.geometry())

    def test_the_line_seeks(self, overlay):
        overlay.resize(140, 80)
        sought = Mock()
        overlay.set_vid_pos.connect(sought)

        line = overlay.seek_line
        point = QPoint(round(line.width() * 0.25), line.height() - 1)
        QTest.mousePress(line, Qt.MouseButton.LeftButton, pos=point)

        sought.assert_called_once()
        assert sought.call_args.args[0] == pytest.approx(0.25, abs=0.02)

    def test_the_press_goes_on_to_the_cell(self, overlay):
        # as the bar's: the cell made the active one
        overlay.resize(140, 80)
        line = overlay.seek_line
        point = QPointF(line.width() * 0.25, line.height() - 1)
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            point,
            line.mapToGlobal(point),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )

        line.mousePressEvent(press)

        assert not press.isAccepted()

    def test_the_line_thickens_under_the_pointer(self, overlay):
        overlay.resize(140, 80)
        line = overlay.seek_line
        thin = line.line_px

        QApplication.sendEvent(line, QEvent(QEvent.Type.Enter))
        assert line.line_px > thin
        # still within its band, clear of the buttons above
        assert line.line_px < line.height()

        QApplication.sendEvent(line, QEvent(QEvent.Type.Leave))
        assert line.line_px == thin

    def test_the_line_follows_the_time(self, overlay):
        overlay.resize(140, 80)
        overlay.set_position(50_000, 100_000)

        assert overlay.seek_line.fraction == pytest.approx(0.5)

    def test_no_line_with_the_controls_hidden(self, overlay):
        overlay.resize(140, 80)
        overlay.set_is_chrome_visible(False)

        assert overlay.seek_line.isHidden()

    def test_no_line_with_the_bar_left_out(self, overlay):
        overlay.apply_rules(
            OverlayRules(parts=frozenset(OverlayPart) - {OverlayPart.SEEK_BAR})
        )
        overlay.resize(140, 80)

        assert overlay.seek_line.isHidden()

    def test_back_from_mini(self, overlay):
        shown = _shown(overlay)

        overlay.resize(140, 80)
        overlay.resize(640, 360)

        assert _shown(overlay) == shown
        assert overlay.seek_line.isHidden()


class TestNotVideo:
    def test_a_stopped_cell_keeps_its_play(self, overlay):
        overlay.set_mode(OverlayMode.STOPPED)
        overlay.resize(140, 80)

        assert "play_button" in _shown(overlay)
        assert overlay.seek_line.isHidden()


class TestNotices:
    def test_said_in_the_title_box_with_no_row_for_it(self, overlay):
        overlay.resize(240, 92)
        overlay.set_info_label("Speed 1.5x")

        assert overlay.label_info.isHidden()
        assert overlay.label_text.notice == "Speed 1.5x"

    def test_the_title_back_after(self, overlay):
        overlay.resize(240, 92)
        overlay.set_info_label("Speed 1.5x")

        overlay._hide_info_label()

        assert overlay.label_text.notice == ""
        assert overlay.label_text.label == "a video.mp4"

    def test_in_its_own_row_with_room(self, overlay):
        overlay.set_info_label("Speed 1.5x")

        assert not overlay.label_info.isHidden()
        assert overlay.label_text.notice == ""


# what goes while the next is on its way: the time, the bar and the volume
BAR = {"label_progress", "progress_bar", "volume_button", "volume_bar"}


def _places(overlay) -> dict[str, tuple]:
    overlay.lay_out_now()

    return {
        name: getattr(overlay, name).geometry().getRect()
        for name in _shown(overlay) - BAR
    }


class TestHeldForTheNext:
    """Gone on to the next video, its buttons stay where they were while it
    loads, for Next again under the pointer; no time or bar until the next
    one has them."""

    @pytest.mark.parametrize("size", [(640, 360), (240, 135), (140, 80)])
    def test_its_buttons_stay_put(self, overlay, size):
        overlay.resize(*size)
        places = _places(overlay)

        overlay.set_mode(OverlayMode.HELD)

        assert _places(overlay) == places
        assert not _shown(overlay) & BAR
        assert overlay.seek_line.isHidden()
        assert overlay.stop_button.isHidden()

    def test_nothing_left_of_the_one_before(self, overlay):
        overlay.set_position(50_000, 100_000)

        overlay.set_mode(OverlayMode.HELD)

        assert overlay.progress_bar.position == 0
        assert overlay.progress_bar.length == 0
        assert overlay.seek_line.fraction == 0
        assert "/" not in overlay.label_progress.text

    def test_back_once_the_next_plays(self, overlay):
        overlay.set_mode(OverlayMode.HELD)

        overlay.set_position(0, 20_000)

        assert not _shown(overlay) & BAR

        overlay.set_mode(OverlayMode.VIDEO)

        assert _shown(overlay) >= BAR
        assert overlay.progress_bar.length == 20_000

    def test_loading_long_it_offers_stop(self, overlay):
        overlay.set_mode(OverlayMode.HELD)
        overlay.set_mode(OverlayMode.LOADING)

        assert "next_file_button" not in _shown(overlay)
        assert not overlay.stop_button.isHidden()

    def test_nothing_to_play_yet(self, overlay):
        overlay.set_mode(OverlayMode.HELD)

        assert not overlay.play_pause_button.is_available
        assert overlay.next_file_button.is_available

        overlay.set_mode(OverlayMode.VIDEO)

        assert overlay.play_pause_button.is_available

    def test_steps_told_meanwhile(self, overlay):
        overlay.set_mode(OverlayMode.HELD)

        overlay.set_can_step(False)

        assert "next_file_button" not in _shown(overlay)


def _on_screen(widget, at=None) -> QPoint:
    return widget.mapToGlobal(at if at is not None else widget.rect().center())


class TestOnTheControls:
    """Where the pointer rests to keep it up: its boxes, not the picture."""

    def test_on_a_button(self, overlay):
        overlay.lay_out_now()

        assert overlay.is_on_controls(_on_screen(overlay.next_file_button))
        assert overlay.is_on_controls(_on_screen(overlay.progress_bar))
        assert overlay.is_on_controls(_on_screen(overlay.label_text))

    def test_not_on_the_picture(self, overlay):
        overlay.lay_out_now()

        assert not overlay.is_on_controls(_on_screen(overlay))

    def test_not_on_the_bars_empty_place(self, overlay):
        overlay.set_mode(OverlayMode.LOADING)
        overlay.lay_out_now()

        assert not overlay.is_on_controls(_on_screen(overlay.progress_bar_placeholder))

    def test_not_with_them_hidden(self, overlay):
        overlay.lay_out_now()
        at = _on_screen(overlay.next_file_button)

        overlay.set_is_chrome_visible(False)

        assert not overlay.is_on_controls(at)

    def test_on_minis_line(self, overlay):
        overlay.resize(140, 80)

        assert overlay.is_on_controls(_on_screen(overlay.seek_line))

    def test_pressed(self, overlay):
        pressed = Mock()
        overlay.controls_pressed.connect(pressed)
        overlay.lay_out_now()

        QTest.mousePress(overlay.play_pause_button, Qt.MouseButton.LeftButton)

        pressed.assert_called_once_with()

    def test_not_pressed_by_the_border(self, overlay):
        pressed = Mock()
        overlay.controls_pressed.connect(pressed)

        QApplication.sendEvent(
            overlay.border_widget,
            QMouseEvent(
                QEvent.Type.MouseButtonPress,
                QPointF(1, 1),
                QPointF(1, 1),
                Qt.MouseButton.LeftButton,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

        pressed.assert_not_called()
