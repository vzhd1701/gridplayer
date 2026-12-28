"""What stays of a cell's overlay with its controls out of sight: a line
for where the video is, marks for what is unusual about it, and the active
cell's border (OverlayBlock.set_is_trace)."""

from unittest.mock import Mock

import pytest

from gridplayer.models.audio_effects import EQ_CUSTOM, AudioEffects, Levelling
from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.params.static import OverlayMark
from gridplayer.settings import default_value
from gridplayer.widgets.video_overlay import OverlayBlock, OverlayMode
from gridplayer.widgets.video_overlay_icons import draw_pause, draw_volume_on
from gridplayer.widgets.video_overlay_marks import (
    STATUS_MARKS_SMALL_CELL,
    OverlayStatusMarks,
    StatusMark,
    draw_effects_mark,
    draw_offset_mark,
)


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    overlay.resize(640, 360)
    # a video playing, muted, as a cell's is by default
    overlay.set_is_paused(False)
    overlay.set_is_muted(True)
    yield overlay
    overlay.deleteLater()


def _playing(overlay: OverlayBlock):
    overlay.set_position(30_000, 60_000)


def _texts(overlay: OverlayBlock) -> list:
    return [mark.text or mark.draw for mark in overlay.status_marks.marks]


class TestWhetherThereIsAnyToStay:
    def test_none_before_there_is_a_length(self, overlay):
        assert not overlay.has_trace()

    def test_the_line_once_there_is(self, overlay):
        told = Mock()
        overlay.trace_changed.connect(told)

        _playing(overlay)

        assert overlay.has_trace()
        told.assert_called_once_with()

    def test_none_with_the_line_and_marks_off(self, overlay):
        overlay.apply_rules(OverlayRules(is_line=False, is_marks=False))
        _playing(overlay)
        overlay.set_is_paused(True)

        assert not overlay.has_trace()

    def test_the_border_of_the_active_cell(self, overlay):
        overlay.apply_rules(OverlayRules(is_line=False, is_marks=False))

        overlay.set_is_active(True)

        assert overlay.has_trace()

    @pytest.mark.parametrize(
        "mode", [OverlayMode.STOPPED, OverlayMode.LOADING, OverlayMode.ERROR]
    )
    def test_none_on_a_cell_with_no_picture(self, overlay, mode):
        _playing(overlay)
        overlay.set_is_active(True)
        overlay.set_is_on_chrome(True)

        overlay.set_mode(mode)

        assert not overlay.has_trace()


class TestWhatStays:
    def test_the_line_alone_where_the_video_is(self, overlay):
        _playing(overlay)

        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)

        assert overlay.trace_line.isVisibleTo(overlay)
        assert overlay.trace_line.fraction == pytest.approx(0.5)
        assert not overlay.control_widget.isVisibleTo(overlay)

    def test_not_with_the_controls(self, overlay):
        _playing(overlay)
        overlay.set_is_paused(True)

        assert not overlay.trace_line.isVisibleTo(overlay)
        assert not overlay.status_marks.isVisibleTo(overlay)

    def test_the_border_with_the_controls_gone(self, overlay):
        overlay.set_is_active(True)

        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)

        assert overlay.border_widget.isVisibleTo(overlay)

    def test_no_border_while_something_else_is_shown_alone(self, overlay):
        """A drag, a selection to zoom to: their own, nothing else."""

        overlay.set_is_active(True)

        overlay.set_is_chrome_visible(False)

        assert not overlay.border_widget.isVisibleTo(overlay)


class TestTheMarks:
    def test_none_for_a_video_playing_muted(self, overlay):
        _playing(overlay)

        assert overlay.status_marks.marks == ()

    def test_what_is_unusual_in_order(self, overlay):
        _playing(overlay)
        overlay.set_is_paused(True)
        overlay.set_is_muted(False)
        overlay.set_rate(1.5)
        overlay.set_loop_start(10.0)
        overlay.set_list_place("3/12")

        assert _texts(overlay) == [draw_pause, draw_volume_on, "1.5x", "Loop", "3/12"]

    def test_live_with_no_speed(self, overlay):
        overlay.set_is_live(True)
        overlay.set_rate(2.0)

        assert _texts(overlay) == ["Live"]

    def test_no_sound_on_where_there_is_none(self, overlay):
        overlay.set_is_muted(False)
        overlay.set_volume_button_visible(False)

        assert overlay.status_marks.marks == ()

    def test_shown_with_the_controls_gone(self, overlay):
        overlay.set_is_paused(True)

        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)

        assert overlay.status_marks.isVisibleTo(overlay)

    def test_none_where_they_are_off(self, overlay):
        overlay.set_is_paused(True)

        overlay.apply_rules(OverlayRules(is_line=True, is_marks=False))

        assert overlay.status_marks.marks == ()


class TestMarksInASmallCell:
    MARKS = (
        StatusMark(draw=draw_pause),
        StatusMark(text="1.5x"),
        StatusMark(text="3/12"),
    )

    def test_all_where_there_is_room(self):
        marks = OverlayStatusMarks()
        marks.resize(640, 360)

        marks.set_marks(self.MARKS)

        assert marks.shown_marks() == self.MARKS

    def test_the_first_and_how_many_more(self):
        marks = OverlayStatusMarks()
        marks.resize(STATUS_MARKS_SMALL_CELL - 1, 120)

        marks.set_marks(self.MARKS)

        assert marks.shown_marks() == (self.MARKS[0], StatusMark(text="+2"))


class TestTheLine:
    def test_painted_again_only_a_pixel_on(self, overlay, mocker):
        line = overlay.trace_line
        line.resize(100, 360)
        line.set_fraction(0.5)
        update = mocker.patch.object(line, "update")

        line.set_fraction(0.502)

        update.assert_not_called()

        line.set_fraction(0.51)

        update.assert_called_once()


class TestOpacity:
    def test_the_boxes_let_more_of_the_picture_through(self, overlay):
        overlay.apply_rules(OverlayRules(is_line=True, is_marks=True, opacity=40))

        label = overlay.label_text
        assert label.fill_color.alphaF() == pytest.approx(0.4, abs=0.01)
        # what is written on them stays solid
        assert label.text_color.alphaF() == 1

    def test_not_over_a_cell_with_no_picture(self, overlay):
        overlay.apply_rules(OverlayRules(is_line=True, is_marks=True, opacity=40))

        overlay.set_is_on_chrome(True)

        assert overlay.label_text.fill_color.alphaF() == 1


class TestInsideTheBorder:
    def test_the_line_and_the_marks_clear_of_it(self, overlay):
        _playing(overlay)
        overlay.set_is_active(True)

        overlay.set_is_chrome_visible(False)
        overlay.set_is_trace(True)

        border = overlay.border_widget.border_width
        assert overlay.trace_line._line_rect().bottom() < overlay.height() - border
        assert overlay.status_marks._margin > border

    def test_opacity_leaves_it_as_it_is(self, overlay):
        overlay.apply_rules(OverlayRules(is_line=True, is_marks=True, opacity=30))

        assert overlay.border_widget.fill_alpha == pytest.approx(0.7)


class TestMarksPicked:
    def test_only_the_marks_picked_are_shown(self, overlay):
        _playing(overlay)
        overlay.set_is_paused(True)
        overlay.set_rate(1.5)

        overlay.apply_rules(
            OverlayRules(
                is_line=False, is_marks=True, mark_kinds=frozenset({OverlayMark.SPEED})
            )
        )

        assert _texts(overlay) == ["1.5x"]

    def test_louder_than_100_said_in_place_of_sound_on(self, overlay):
        _playing(overlay)
        overlay.set_is_muted(False)

        overlay.set_volume_position(1.5, 2.0)

        assert overlay.status_marks.marks == (
            StatusMark(draw=draw_volume_on, text="150%"),
        )

    def test_sound_on_alone_where_loud_is_not_picked(self, overlay):
        _playing(overlay)
        overlay.set_is_muted(False)
        overlay.apply_rules(
            OverlayRules(
                is_line=False,
                is_marks=True,
                mark_kinds=frozenset({OverlayMark.SOUND_ON}),
            )
        )

        overlay.set_volume_position(1.5, 2.0)

        assert _texts(overlay) == [draw_volume_on]

    def test_not_loud_while_muted(self, overlay):
        _playing(overlay)

        overlay.set_volume_position(1.5, 2.0)

        assert overlay.status_marks.marks == ()

    def test_zoomed(self, overlay):
        _playing(overlay)

        overlay.set_mark_state(zoom=2.0, has_effects=False)

        assert _texts(overlay) == ["Zoom 2x"]

    def test_sync_offset_with_its_sign(self, overlay):
        _playing(overlay)

        overlay.set_offset_tag("+0:01.500")

        assert overlay.status_marks.marks == (
            StatusMark(draw=draw_offset_mark, text="+0:01.500"),
        )

    def test_effects(self, overlay):
        _playing(overlay)

        overlay.set_mark_state(zoom=1.0, has_effects=True)

        assert _texts(overlay) == [draw_effects_mark]

    def test_a_tag_with_a_sign_and_text_is_wider_than_either(self, overlay):
        marks = overlay.status_marks

        both = marks._tag_width(StatusMark(draw=draw_volume_on, text="150%"))

        assert both > marks._tag_width(StatusMark(draw=draw_volume_on))
        assert both > marks._tag_width(StatusMark(text="150%"))


class TestMarksPickedByDefault:
    def test_those_that_change_what_is_seen_or_heard(self):
        picked = default_value("playlist/overlay_marks_shown").root

        assert picked == {
            OverlayMark.PAUSED,
            OverlayMark.SOUND_ON,
            OverlayMark.LOUD,
            OverlayMark.ZOOMED,
            OverlayMark.SYNC_OFFSET,
        }


class TestSoundEffectsOn:
    @pytest.mark.parametrize(
        "changed",
        [
            {"levelling": Levelling.LIGHT},
            {"is_night_mode": True},
            {"eq_preset": EQ_CUSTOM},
        ],
    )
    def test_any_one_of_them(self, changed):
        assert AudioEffects(**changed).is_on

    def test_none_as_it_is(self):
        assert not AudioEffects().is_on
