"""The overlay's controls fading in and out (OverlayBlock.fade_in), and the
cell asking for it (VideoBlock.show_overlay, hide_overlay)."""

import pytest

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_overlay import FADE_IN_MS, FADE_OUT_MS, OverlayBlock


@pytest.fixture
def overlay():
    overlay = OverlayBlock()
    yield overlay
    overlay.deleteLater()


def _finish(overlay: OverlayBlock):
    overlay._fade.setCurrentTime(overlay._fade.duration())


class TestTheControlsFade:
    def test_in_from_nothing(self, overlay):
        overlay.fade_in(is_from_nothing=True)

        assert overlay.control_widget.graphicsEffect().opacity() == 0

        _finish(overlay)

        # drawn as ever once they are in: no effect left to draw through
        assert overlay.control_widget.graphicsEffect() is None

    def test_their_shadows_fade_with_them(self, overlay):
        overlay.fade_in(is_from_nothing=True)

        assert overlay.shadow_opacity(overlay.play_pause_button) == 0

    def test_the_borders_shadow_stays_as_they_fade(self, overlay):
        # up with the controls hidden, and as they come and go: its shadow
        # faded in with them would go out and come back, a flash
        overlay.fade_in(is_from_nothing=True)

        assert overlay.shadow_opacity(overlay.border_widget) == 1.0

    def test_out_and_then_what_is_to_be_done(self, overlay):
        done = []

        overlay.fade_out(lambda: done.append(True))

        assert overlay.is_fading_out
        assert done == []

        _finish(overlay)

        assert done == [True]
        assert not overlay.is_fading_out

    def test_back_in_from_where_a_fade_out_got_to(self, overlay):
        done = []
        overlay.fade_out(lambda: done.append(True))
        overlay._fade.setCurrentTime(FADE_OUT_MS // 2)

        overlay.fade_in(is_from_nothing=False)

        assert overlay._fade.startValue() == pytest.approx(0.5)
        assert overlay._fade.duration() == pytest.approx(FADE_IN_MS / 2, abs=1)
        assert not overlay.is_fading_out

        _finish(overlay)

        assert done == []

    def test_stopped_they_are_shown_as_ever(self, overlay):
        done = []
        overlay.fade_out(lambda: done.append(True))
        overlay._fade.setCurrentTime(FADE_OUT_MS // 2)

        overlay.stop_fade()

        assert overlay.control_widget.graphicsEffect() is None
        assert not overlay.is_fading_out
        assert done == []


def _block(mocker, *, is_up, **rules):
    block = mocker.Mock()
    block._ctx.is_drag_ui = False
    block._ctx.is_overlay_suppressed = False
    block._ctx.overlay = OverlayRules(**rules)
    block._is_layout_drag = False
    block.isVisible.return_value = True
    block.view.is_zoom_ui.return_value = False
    block.navigation.is_list_window_shown = False
    block.is_overlay_up = is_up
    block.overlay.is_fading_out = False
    block._is_overlay_held_up = lambda: VideoBlock._is_overlay_held_up(block)
    return block


class TestTheCellFadesItsOverlay:
    def test_in_as_it_is_shown(self, mocker):
        block = _block(mocker, is_up=False)

        VideoBlock.show_overlay(block)

        block.overlay.fade_in.assert_called_once_with(is_from_nothing=True)

    def test_not_again_while_it_is_up(self, mocker):
        block = _block(mocker, is_up=True)

        VideoBlock.show_overlay(block)

        block.overlay.fade_in.assert_not_called()

    def test_back_in_while_it_fades_out(self, mocker):
        block = _block(mocker, is_up=True)
        block.overlay.is_fading_out = True

        VideoBlock.show_overlay(block)

        block.overlay.fade_in.assert_called_once_with(is_from_nothing=False)

    def test_out_before_it_is_put_away(self, mocker):
        block = _block(mocker, is_up=True)

        VideoBlock.hide_overlay(block)

        block.overlay.fade_out.assert_called_once_with(block._faded_out)
        block.put_overlay_away.assert_not_called()

    def test_with_no_fade_at_once(self, mocker):
        block = _block(mocker, is_up=True, is_fade=False)

        VideoBlock.hide_overlay(block)

        block.overlay.fade_out.assert_not_called()
        block.put_overlay_away.assert_called_once_with()

        VideoBlock.show_overlay(block)

        block.overlay.stop_fade.assert_called_once_with()
        block.overlay.fade_in.assert_not_called()


class TestNothingPaintedForNothing:
    def test_no_repaint_with_no_fade_going(self, mocker):
        overlay = OverlayBlock()
        repaint = mocker.patch.object(overlay, "update")

        overlay.stop_fade()

        repaint.assert_not_called()


class TestHeldUpWhileItFadedOut:
    """A drag, a selection to zoom to, come while the controls faded out:
    their overlay not taken away with them."""

    def _faded(self, mocker, **state):
        block = _block(mocker, is_up=True)
        for name, value in state.items():
            if name == "is_zoom_ui":
                block.view.is_zoom_ui.return_value = value
            elif name == "is_drag_ui":
                block._ctx.is_drag_ui = value
            else:
                setattr(block, name, value)

        VideoBlock._faded_out(block)
        return block

    @pytest.mark.parametrize(
        "state",
        [{"is_zoom_ui": True}, {"is_drag_ui": True}, {"_is_layout_drag": True}],
    )
    def test_kept_with_its_controls_back(self, mocker, state):
        block = self._faded(mocker, **state)

        block.put_overlay_away.assert_not_called()
        block.overlay.stop_fade.assert_called_once_with()

    def test_put_away_with_nothing_come(self, mocker):
        block = self._faded(mocker)

        block.put_overlay_away.assert_called_once_with()
