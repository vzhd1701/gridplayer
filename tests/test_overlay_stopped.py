from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QImage, QRegion
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.video import Video
from gridplayer.params import env
from gridplayer.params.actions import ACTIONS
from gridplayer.params.static import OverlayShow, VideoEndAction
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.widgets.cell_chrome import dashed_frame
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_status import StatusControl
from gridplayer.widgets.video_overlay import (
    OverlayBlock,
    OverlayBlockFloating,
    OverlayMode,
)
from gridplayer.widgets.video_overlay_hints import DISC_OPACITY, OverlayDropIndicator
from tests.support.blocks import mark_for_loading, opening_part_of, overlay_part_of


def _overlay_stopped():
    """A playing video's overlay, the video then stopped."""

    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.show()
    overlay.set_position(1000, 10_000)
    assert not overlay.progress_bar.isHidden()

    overlay.set_mode(OverlayMode.STOPPED)
    return overlay


def test_stopped_overlay_offers_play_only():
    overlay = _overlay_stopped()

    assert not overlay.play_button.isHidden()
    assert overlay.stop_button.isHidden()
    assert overlay.progress_bar.isHidden()
    assert overlay.label_progress.isHidden()
    assert overlay.floating_progress.isHidden()
    assert overlay.play_pause_button.isHidden()
    assert overlay.volume_button.isHidden()
    assert overlay.volume_bar.isHidden()
    assert not overlay.progress_bar_placeholder.isHidden()


def test_stopped_overlay_keeps_its_bar_hidden_as_a_time_is_said():
    overlay = _overlay_stopped()

    overlay.set_position(2000, 10_000)

    assert overlay.progress_bar.isHidden()


def test_playing_again_the_overlay_has_its_controls_back():
    overlay = _overlay_stopped()

    overlay.set_mode(OverlayMode.VIDEO)

    assert not overlay.progress_bar.isHidden()
    assert not overlay.play_pause_button.isHidden()
    assert overlay.play_button.isHidden()


def test_stopped_overlay_play_plays():
    overlay = OverlayBlock()
    played = []
    overlay.play_pause_clicked.connect(lambda: played.append(True))

    overlay.play_button.clicked.emit()

    assert played == [True]


def _shown_in(overlay, mode):
    overlay.set_mode(mode)
    QApplication.processEvents()

    return {
        OverlayMode.STOPPED: overlay.play_button,
        OverlayMode.LOADING: overlay.stop_button,
        OverlayMode.VIDEO: overlay.play_pause_button,
    }[mode]


def _sign_box(button) -> QRect:
    """Where the button's sign is drawn, in its first square: its pixels
    nearer the ink than the box, the edges smoothed as they are."""

    image = button.grab().toImage()
    ink = button.text_color
    box = button.fill_color
    side = button.height()

    def far(color, other):
        return sum(abs(a - b) for a, b in zip(color.getRgb()[:3], other.getRgb()[:3]))

    # clear of the box's rounded, half see-through corners
    inside = range(2, side - 2)

    points = []

    for x in inside:
        for y in inside:
            color = QColor(image.pixel(x, y))

            if far(color, ink) < far(color, box):
                points.append((x, y))

    xs = [x for x, _ in points]
    ys = [y for _, y in points]

    return QRect(QPoint(min(xs), min(ys)), QPoint(max(xs), max(ys)))


def test_play_stop_and_pause_follow_each_other_in_one_place():
    """Play on a stopped cell, Stop while it loads, then the video's own
    pause: each where the one before was, its sign as large."""

    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.show()
    overlay.set_position(1000, 10_000)
    overlay.set_is_paused(False)

    places = {}
    signs = {}

    for mode in (OverlayMode.STOPPED, OverlayMode.LOADING, OverlayMode.VIDEO):
        button = _shown_in(overlay, mode)
        places[mode] = (button.x(), button.y())
        signs[mode] = _sign_box(button)

    assert len(set(places.values())) == 1

    pause = signs[OverlayMode.VIDEO]
    for mode in (OverlayMode.STOPPED, OverlayMode.LOADING):
        assert signs[mode].left() == pause.left()
        assert abs(signs[mode].right() - pause.right()) <= 1
        assert signs[mode].height() >= pause.height() - 2


def test_leaving_stopped_shows_timecode_without_resize():
    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.show()
    overlay.set_mode(OverlayMode.STOPPED)
    overlay.set_mode(OverlayMode.VIDEO)
    overlay.set_position(1500, 10_000)

    assert overlay.progress_bar.isEnabled()
    assert not overlay.progress_bar.isHidden()
    assert not overlay.label_progress.isHidden()
    assert "/" in overlay.label_progress.text


def test_loading_overlay_offers_stop_only():
    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.show()
    overlay.set_position(1000, 10_000)

    overlay.set_mode(OverlayMode.LOADING)

    assert not overlay.stop_button.isHidden()
    assert overlay.play_pause_button.isHidden()
    assert overlay.progress_bar.isHidden()
    assert overlay.volume_button.isHidden()
    assert overlay.retry_button.isHidden()

    # the top bar stays, to close the cell
    assert not overlay.exit_button.isHidden()

    stop = overlay.stop_button
    assert stop.x() < 40
    assert stop.y() > overlay.height() * 0.6


def test_error_overlay_offers_what_the_cell_can_do():
    overlay = OverlayBlock()
    # room for all three, in the tests' wide font
    overlay.resize(640, 300)
    overlay.show()

    overlay.set_mode(OverlayMode.ERROR)

    assert not overlay.retry_button.isHidden()
    assert overlay.details_button.isHidden()
    assert overlay.next_button.isHidden()
    assert overlay.stop_button.isHidden()

    overlay.set_error_actions(has_details=True, can_go_next=True)

    assert not overlay.details_button.isHidden()
    assert not overlay.next_button.isHidden()

    # Next on the right, the rest on the left
    assert overlay.next_button.x() > overlay.width() / 2
    assert overlay.retry_button.x() < overlay.width() / 2


def test_told_what_it_already_shows_it_lays_nothing_out_again(mocker):
    """Told on every move of the mouse over the cell, and the time several
    times a second."""

    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.set_mode(OverlayMode.ERROR)
    overlay.set_error_actions(has_details=True, can_go_next=False)
    overlay.set_position(1000, 10_000)

    laid_out = mocker.spy(overlay, "_sync_bottom_bar")

    overlay.set_mode(OverlayMode.ERROR)
    overlay.set_error_actions(has_details=True, can_go_next=False)
    overlay.set_position(2000, 10_000)

    assert laid_out.call_count == 0

    overlay.set_position(0, 0)

    assert laid_out.call_count == 1


def _active_overlay(size):
    overlay = OverlayBlock()
    overlay.resize(*size)
    overlay.show()
    overlay.set_is_active(True)
    QApplication.processEvents()
    return overlay


def _set_on_chrome(overlay, is_on_chrome):
    overlay.set_is_on_chrome(is_on_chrome)
    QApplication.processEvents()


CHROME_SIZES = [(200, 120), (640, 360), (1920, 1080)]


@pytest.mark.parametrize("size", CHROME_SIZES)
def test_chrome_overlay_drops_its_border_for_as_long(size):
    overlay = _active_overlay(size)
    assert not overlay.border_widget.isHidden()

    _set_on_chrome(overlay, True)
    assert overlay.border_widget.isHidden()

    _set_on_chrome(overlay, False)
    assert not overlay.border_widget.isHidden()


@pytest.mark.parametrize("size", CHROME_SIZES)
def test_chrome_overlay_stays_where_it_is_over_a_video(size):
    overlay = _active_overlay(size)
    over_video = overlay.exit_button.geometry()

    _set_on_chrome(overlay, True)
    assert overlay.exit_button.geometry() == over_video

    _set_on_chrome(overlay, False)
    assert overlay.exit_button.geometry() == over_video


@pytest.mark.parametrize("size", CHROME_SIZES)
def test_chrome_overlay_has_room_to_spare_inside_the_frames_line(size):
    overlay = _active_overlay(size)
    _set_on_chrome(overlay, True)
    button = overlay.exit_button.geometry()

    rect, stroke, _ = dashed_frame(overlay)
    frame_inner = rect.top() + stroke / 2
    assert button.top() - frame_inner >= 4
    assert (rect.right() - stroke / 2) - (button.right() + 1) >= 4


def test_play_pause_button_tracks_paused_state():
    overlay = OverlayBlock()

    overlay.set_is_paused(False)

    assert overlay.play_pause_button.is_off is True

    overlay.set_is_paused(True)

    assert overlay.play_pause_button.is_off is False


def test_cmd_active_shows_overlay_when_stopped_uninitialized(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = True
    manager = ActiveBlockManager(context=SimpleNamespace())
    manager._block = block

    manager.cmd_active("overlay_control.show")

    block.overlay_control.show.assert_called_once()


def _active_manager(block):
    manager = ActiveBlockManager(context=SimpleNamespace())
    manager._block = block
    return manager


def test_cmd_active_set_end_action_when_stopped(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = True
    manager = _active_manager(block)

    manager.cmd_active("ending.set_action", VideoEndAction.STOP)

    block.ending.set_action.assert_called_once_with(VideoEndAction.STOP)


def test_cmd_active_reload_while_loading(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = False
    mark_for_loading(block, "reload")
    manager = _active_manager(block)

    manager.cmd_active("reload")

    block.reload.assert_called_once()


def test_cmd_active_ignores_play_pause_while_loading(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = False
    mark_for_loading(block, "play_pause")
    manager = _active_manager(block)

    manager.cmd_active("play_pause")

    block.play_pause.assert_not_called()


def test_cmd_active_next_video_when_stopped(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = True
    manager = _active_manager(block)

    manager.cmd_active("navigation.next")

    block.navigation.next.assert_called_once()


def test_is_active_local_file_when_stopped(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_stopped = True
    block.is_playable = True
    block.video_params.uri = Path("/tmp/a.mp4")
    manager = _active_manager(block)

    assert manager.is_active_local_file() is True


def test_is_active_local_file_false_while_loading(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_stopped = False
    block.is_playable = False
    block.video_params.uri = Path("/tmp/a.mp4")
    manager = _active_manager(block)

    assert manager.is_active_local_file() is False


def test_is_active_seekable_false_when_stopped(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_stopped = True
    block.is_live = False
    manager = _active_manager(block)

    assert manager.is_active_seekable() is False


def test_any_local_file_includes_stopped(mocker):
    stopped = mocker.Mock(
        is_local_file=True,
        is_video_initialized=False,
        is_stopped=True,
        is_playable=True,
        is_live=False,
    )
    manager = mocker.Mock()
    manager._ctx.video_blocks = [stopped]

    assert VideoBlocksManager.is_any_videos_local_file(manager) is True
    assert VideoBlocksManager.is_any_videos_playable_not_live(manager) is True


def _cell_not_playing(mocker, *, is_stopped):
    """Loading, reconnecting or failed, or else stopped."""

    block = mocker.Mock(is_video_initialized=False, is_stopped=is_stopped)
    block.is_stoppable = VideoBlock.is_stoppable.fget(block)
    return block


def test_every_cell_with_a_video_not_stopped_yet_can_be_stopped(mocker):
    """Loading, reconnecting or failed as well as playing: Stop was there only
    once the video played."""

    empty = mocker.Mock(is_stopped=False, has_video=False)

    assert _cell_not_playing(mocker, is_stopped=False).is_stoppable is True
    assert _cell_not_playing(mocker, is_stopped=True).is_stoppable is False
    assert VideoBlock.is_stoppable.fget(empty) is False


@pytest.mark.parametrize("is_stopped", [False, True])
def test_stop_is_in_the_menu_unless_the_cell_is_stopped(mocker, is_stopped):
    block = _cell_not_playing(mocker, is_stopped=is_stopped)

    assert ACTIONS["playback.stop"]["show_if"] == "active_block.is_stoppable"
    assert _active_manager(block).is_active_stoppable() is not is_stopped


def test_stop_all_is_in_the_menu_unless_every_cell_is_stopped(mocker):
    loading = _cell_not_playing(mocker, is_stopped=False)
    stopped = _cell_not_playing(mocker, is_stopped=True)
    manager = mocker.Mock()

    assert ACTIONS["playback.stop.all"]["show_if"] == "video_blocks.any_is_stoppable"
    manager._ctx.video_blocks = [stopped]
    assert VideoBlocksManager.is_any_videos_stoppable(manager) is False
    manager._ctx.video_blocks = [stopped, loading]
    assert VideoBlocksManager.is_any_videos_stoppable(manager) is True


def test_cmd_active_stops_while_loading(mocker):
    block = mocker.Mock()
    block.is_video_initialized = False
    block.is_playable = False
    mark_for_loading(block, "stop_playback")
    manager = _active_manager(block)

    manager.cmd_active("stop_playback")

    block.stop_playback.assert_called_once()


def test_any_local_file_excludes_loading(mocker):
    loading = mocker.Mock(
        is_local_file=True,
        is_video_initialized=False,
        is_stopped=False,
        is_playable=False,
        is_live=False,
    )
    manager = mocker.Mock()
    manager._ctx.video_blocks = [loading]

    assert VideoBlocksManager.is_any_videos_local_file(manager) is False
    assert VideoBlocksManager.is_any_videos_playable_not_live(manager) is False


def test_show_overlay_while_loading(mocker):
    """To close the cell or stop it, or open its list, while it loads."""

    block = mocker.Mock()
    block.ctx.is_drag_ui = False
    block.ctx.is_overlay_suppressed = False
    block.ctx.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )
    block.is_loading = True
    block._is_error = False
    block.isVisible.return_value = True

    overlay_part_of(block).show()

    block.status.sync_overlay_mode.assert_called_once()
    block.overlay.show.assert_called_once()


def test_show_overlay_on_error(mocker):
    block = mocker.Mock()
    block.ctx.is_drag_ui = False
    block.ctx.is_overlay_suppressed = False
    block.ctx.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )
    block.is_loading = False
    block._is_error = True
    block.isVisible.return_value = True

    overlay_part_of(block).show()

    block.status.sync_overlay_mode.assert_called_once()
    block.overlay.show.assert_called_once()


@pytest.mark.parametrize(
    ("is_error", "is_stopped", "is_initialized", "is_kept", "is_status", "mode"),
    [
        (True, False, False, False, True, OverlayMode.ERROR),
        (False, True, False, False, False, OverlayMode.STOPPED),
        (False, False, False, False, True, OverlayMode.LOADING),
        (False, False, True, True, True, OverlayMode.LOADING),
        (False, False, True, False, False, OverlayMode.VIDEO),
        # a reload: the status up, the old player not let go yet
        (False, False, True, False, True, OverlayMode.LOADING),
    ],
)
def test_overlay_mode_follows_the_cell(
    mocker, is_error, is_stopped, is_initialized, is_kept, is_status, mode
):
    block = mocker.Mock()
    block.is_error = is_error
    block.is_stopped = is_stopped
    block.is_video_initialized = is_initialized
    block.is_loading = not is_initialized and not is_stopped and not is_error
    block.video_status.isHidden.return_value = not is_status
    block.video_status.is_holding = False
    status = StatusControl(block)
    status.is_kept_for_picture = is_kept

    assert status._overlay_mode() is mode


def test_overlay_over_what_is_held_is_held(mocker):
    block = mocker.Mock()
    block.is_error = False
    block.is_stopped = False
    block.is_loading = True
    block.video_status.isHidden.return_value = False
    block.video_status.is_holding = True

    assert StatusControl(block)._overlay_mode() is OverlayMode.HELD

    # failed, it says so
    block.is_error = True
    assert StatusControl(block)._overlay_mode() is OverlayMode.ERROR


def test_the_overlay_turns_along_with_the_status(mocker):
    """Not once the event loop comes round, which a reload holds up while
    the old player is let go."""

    block = mocker.Mock()
    order = []

    status = StatusControl(block)
    status.sync_overlay_mode = lambda: order.append("mode")
    block.overlay.lay_out_now.side_effect = lambda: order.append("laid out")
    block.repaint.side_effect = lambda: order.append("cell")
    block.overlay.isWindow.return_value = True
    block.overlay.isVisible.return_value = True
    block.overlay.repaint.side_effect = lambda: order.append("overlay")

    status.show("processing")

    assert order == ["mode", "laid out", "cell", "overlay"]


def test_the_overlay_laid_out_at_once():
    overlay = OverlayBlock()
    overlay.resize(400, 300)
    overlay.show()
    overlay.set_position(1000, 10_000)
    overlay.set_volume_button_visible(True)
    QApplication.processEvents()

    # Next goes to the right end as the volume button is hidden after it is
    # shown: in place before anything else is done
    overlay.set_error_actions(has_details=True, can_go_next=True)
    overlay.set_mode(OverlayMode.ERROR)
    overlay.lay_out_now()

    laid_out_at = overlay.next_button.geometry()
    QApplication.processEvents()

    assert overlay.next_button.geometry() == laid_out_at

    overlay.close()


def test_overlay_on_chrome_but_over_a_video(mocker):
    block = mocker.Mock()
    status = StatusControl(block)

    for mode in OverlayMode:
        status._overlay_mode = Mock(return_value=mode)

        status.sync_overlay_mode()

        block.overlay.set_mode.assert_called_with(mode)
        block.overlay.set_is_on_chrome.assert_called_with(
            mode not in {OverlayMode.VIDEO, OverlayMode.HELD}
        )


@pytest.mark.parametrize(
    ("is_drag_ui", "show"), [(False, OverlayShow.NEVER), (True, OverlayShow.ALWAYS)]
)
def test_overlay_mode_kept_while_it_stays_hidden(mocker, is_drag_ui, show):
    """A playlist opened with the overlay off: its drop disc let the
    picture through once the video played, not solid as while it loaded."""

    block = mocker.Mock()
    block.ctx.is_drag_ui = is_drag_ui
    block.ctx.is_overlay_suppressed = False
    block.ctx.overlay = OverlayRules(show=show)
    block.isVisible.return_value = True

    overlay_part_of(block).show()

    block.status.sync_overlay_mode.assert_called_once()
    block.overlay.show.assert_not_called()


def test_show_overlay_skipped_when_cell_hidden(mocker):
    block = mocker.Mock()
    block.ctx.is_drag_ui = False
    block.ctx.is_overlay_suppressed = False
    block.is_loading = False
    block._is_error = False
    block.status.is_kept_for_picture = False
    block.isVisible.return_value = False

    overlay_part_of(block).show()

    block.overlay.show.assert_not_called()


def test_hide_event_unmaps_overlay_even_when_timeout_disabled(mocker):
    block = mocker.Mock()
    block.ctx.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )

    VideoBlock.hideEvent(block, mocker.Mock())

    block.overlay_control.hide_timer.stop.assert_called_once()
    block.overlay.hide.assert_called_once()


def test_start_load_keeps_overlay(mocker):
    """Up while the next file loads, for its Stop."""

    block = mocker.Mock(_parts=(), is_closing=False, is_file_let_go=False)
    block.video_params = mocker.Mock(
        is_http_url=False, uri="file.mp4", read_as_list=None
    )
    block.size_tuple = (100, 100)
    block.ctx.lists.is_waiting.return_value = False
    block.navigation.is_list_file_gone = False
    mocker.patch("gridplayer.widgets.video_block_opening.MediaInput")
    opening = opening_part_of(block)
    mocker.patch.object(opening, "ensure_driver")

    opening.start()

    block.overlay.hide.assert_not_called()
    opening.ensure_driver.assert_called_once()


def test_mouse_move_shows_overlay_on_stopped_cell(mocker):
    block = mocker.Mock()
    event = mocker.Mock()

    VideoBlock.mouseMoveEvent(block, event)

    block.hover.pointer_moved.assert_called_once()
    event.ignore.assert_called_once()


def test_stopped_cell_paints_solid_outline_and_idle_disc(mocker):
    block = mocker.Mock()
    block.is_stopped = True
    block.is_active_shown = False
    block._drop_indicator = DropIndicator.NONE
    solid = mocker.patch("gridplayer.widgets.video_block.paint_solid_outline")
    disc = mocker.patch("gridplayer.widgets.video_block.paint_idle_disc")

    VideoBlock._paint_stopped_chrome(block)

    solid.assert_called_once_with(block, is_active=False)
    disc.assert_called_once_with(block)


def test_stopped_cell_has_its_idle_disc_back_as_a_drag_goes_on_to_another(
    mocker, make_video_block
):
    block = make_video_block()
    block.video_params = Video(uri="http://a/b.mp4", is_stopped=True)
    block.ctx.is_drag_ui = True
    block.set_drag_ui(True)
    solid = mocker.patch("gridplayer.widgets.video_block.paint_solid_outline")
    disc = mocker.patch("gridplayer.widgets.video_block.paint_idle_disc")

    block.set_drop_indicator(DropIndicator.DOT)
    block._paint_stopped_chrome()
    disc.assert_not_called()
    solid.reset_mock()

    block.set_drop_indicator(DropIndicator.NONE)
    block._paint_stopped_chrome()
    solid.assert_called_once_with(block, is_active=False)
    disc.assert_called_once_with(block)


def test_stopped_cell_hides_idle_disc_on_drop_target(mocker):
    block = mocker.Mock()
    block.is_stopped = True
    block.is_active_shown = True
    block._drop_indicator = DropIndicator.DOT
    solid = mocker.patch("gridplayer.widgets.video_block.paint_solid_outline")
    disc = mocker.patch("gridplayer.widgets.video_block.paint_idle_disc")

    VideoBlock._paint_stopped_chrome(block)

    solid.assert_called_once_with(block, is_active=True)
    disc.assert_not_called()


def test_set_drop_indicator_repaints_stopped_cell(mocker):
    block = mocker.Mock()
    block.ctx.is_drag_ui = True
    block.is_stopped = True

    VideoBlock.set_drop_indicator(block, DropIndicator.DOT)

    assert block._drop_indicator is DropIndicator.DOT
    block.update.assert_called()
    block.overlay.show.assert_called()


def test_set_drop_indicator_does_not_repaint_playing_cell(mocker):
    block = mocker.Mock()
    block.ctx.is_drag_ui = True
    block.is_stopped = False

    VideoBlock.set_drop_indicator(block, DropIndicator.DOT)

    block.update.assert_not_called()
    block.overlay.show.assert_called()


def test_drop_indicator_default_circle_is_black():
    badge = OverlayDropIndicator()

    assert badge.circle_color.getRgb()[:3] == (0, 0, 0)


def _badge_pixels(badge, size=120) -> QImage:
    badge.resize(size, size)
    badge.set_indicator(DropIndicator.ARROW_RIGHT)

    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    badge.render(image, QPoint(0, 0), QRegion(), QWidget.RenderFlag.DrawChildren)

    return image


def test_drop_indicator_over_a_video_lets_it_through_evenly():
    badge = OverlayDropIndicator(opacity=DISC_OPACITY)

    image = _badge_pixels(badge)
    middle = image.height() // 2
    covered = [
        color
        for color in (image.pixelColor(x, middle) for x in range(image.width()))
        if color.alpha()
    ]
    inside = [color for color in covered if color.alpha() >= 127]

    # disc and glyph alike, the glyph's strokes where they cross too: no
    # part of it covers the picture more than the rest
    assert max(color.alpha() for color in covered) <= 128
    assert {color.lightness() > 128 for color in inside} == {True, False}

    # an empty cell's own is solid
    solid = OverlayDropIndicator()

    assert solid.opacity == 1.0
    assert _badge_pixels(solid).pixelColor(middle, middle).alpha() == 255


def test_drop_indicator_on_chrome_is_the_cells_own_disc():
    badge = OverlayDropIndicator(opacity=DISC_OPACITY)
    badge.set_chrome_colors(QColor("#a0a0a0"), QColor("#eeeeee"))

    badge.set_on_chrome(True)

    assert badge.circle_color == QColor("#a0a0a0")
    assert badge.glyph_color == QColor("#eeeeee")
    assert badge.opacity == 1.0

    badge.set_on_chrome(False)

    assert badge.circle_color.getRgb()[:3] == (0, 0, 0)


@pytest.mark.parametrize(
    ("indicator", "is_shown"),
    [(DropIndicator.DOT, False), (DropIndicator.NONE, True)],
)
def test_drop_indicator_hides_what_the_cell_says(mocker, indicator, is_shown):
    block = mocker.Mock()
    block.ctx.is_drag_ui = True

    VideoBlock.set_drop_indicator(block, indicator)

    block._sync_drop_chrome.assert_called_once_with(indicator)

    cell = QWidget()
    block = mocker.Mock()
    block.palette = cell.palette
    block.foregroundRole = cell.foregroundRole
    block.backgroundRole = cell.backgroundRole

    VideoBlock._sync_drop_chrome(block, indicator)

    block.video_status.set_is_content_shown.assert_called_once_with(is_shown)
    block.overlay.drop_indicator.set_chrome_colors.assert_called_once()


def test_sync_cell_background_only_fills_when_stopped(mocker):
    block = mocker.Mock()
    block.is_stopped = True
    VideoBlock.sync_cell_background(block)
    block.setAttribute.assert_called_with(Qt.WidgetAttribute.WA_StyledBackground, True)
    block.setAutoFillBackground.assert_called_with(True)

    block.reset_mock()
    block.is_stopped = False
    VideoBlock.sync_cell_background(block)
    block.setAttribute.assert_called_with(Qt.WidgetAttribute.WA_StyledBackground, False)
    block.setAutoFillBackground.assert_called_with(False)


def test_overlays_are_hidden_while_a_tile_is_dragged_and_shown_again(mocker):
    block = mocker.Mock()
    block.overlay.is_shown = True
    control = overlay_part_of(block, show=True)

    control.set_layout_drag(True)

    block.overlay.set_out_of_sight.assert_called_once_with(True)
    control.hide_timer.stop.assert_called_once()

    control.set_layout_drag(False)

    block.overlay.set_out_of_sight.assert_called_with(False)
    control.show.assert_called_once()
    assert not control._is_layout_drag


@pytest.fixture
def floating():
    holder = QWidget()
    holder.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    holder.resize(320, 180)
    overlay = OverlayBlockFloating(holder)
    overlay.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    overlay.resize(320, 180)
    holder.show()
    overlay.show()
    opacity = overlay.windowOpacity()

    yield overlay, opacity

    overlay.close()
    holder.close()


def test_a_floating_overlay_dragged_over_stays_up_see_through(mocker, floating):
    overlay, opacity = floating
    mocker.patch(
        "gridplayer.widgets.video_overlay.is_compositor_running", return_value=True
    )
    mocker.patch.object(env, "IS_LINUX", True)

    overlay.set_out_of_sight(True)

    # not taken away: the press may be its, held still (see set_out_of_sight)
    assert overlay.isVisible()
    assert overlay.windowOpacity() == 0
    assert not overlay.is_shown

    overlay.set_out_of_sight(False)

    assert overlay.windowOpacity() == pytest.approx(opacity)
    assert overlay.is_shown


def test_a_floating_overlay_hidden_meanwhile_is_hidden_once_it_is_over(
    mocker, floating
):
    overlay, _opacity = floating
    mocker.patch(
        "gridplayer.widgets.video_overlay.is_compositor_running", return_value=True
    )
    mocker.patch.object(env, "IS_LINUX", True)
    overlay.set_out_of_sight(True)

    overlay.hide()
    assert overlay.isVisible()

    overlay.set_out_of_sight(False)
    assert not overlay.isVisible()


def test_a_floating_overlay_goes_without_the_systems_window_animation(mocker, floating):
    # macOS: AppKit's fade as it hides held the GUI some 30 ms a window
    overlay, _opacity = floating
    no_animation = mocker.patch(
        "gridplayer.widgets.video_overlay.without_window_animation"
    )
    overlay.hide()

    overlay.show()

    no_animation.assert_called_once_with(overlay)


def test_with_no_compositor_a_floating_overlay_dragged_over_is_hidden(mocker, floating):
    overlay, opacity = floating
    mocker.patch(
        "gridplayer.widgets.video_overlay.is_compositor_running", return_value=False
    )
    mocker.patch.object(env, "IS_LINUX", True)
    mocker.patch.object(env, "IS_MACOS", False)

    overlay.set_out_of_sight(True)

    assert not overlay.isVisible()
    assert overlay.windowOpacity() == pytest.approx(opacity)


def test_on_windows_a_floating_overlay_dragged_over_is_hidden(mocker, floating):
    overlay, _opacity = floating
    mocker.patch(
        "gridplayer.widgets.video_overlay.is_compositor_running", return_value=True
    )
    mocker.patch.object(env, "IS_LINUX", False)
    mocker.patch.object(env, "IS_MACOS", False)

    overlay.set_out_of_sight(True)

    assert not overlay.isVisible()


def test_on_macos_a_floating_overlay_dragged_over_stays_up_see_through(
    mocker, floating
):
    # macOS has no mouse grab: hidden, it would drop the rest of the drag
    overlay, opacity = floating
    mocker.patch(
        "gridplayer.widgets.video_overlay.is_compositor_running", return_value=False
    )
    mocker.patch.object(env, "IS_LINUX", False)
    mocker.patch.object(env, "IS_MACOS", True)

    overlay.set_out_of_sight(True)

    assert overlay.isVisible()
    assert overlay.windowOpacity() == 0

    overlay.set_out_of_sight(False)

    assert overlay.windowOpacity() == pytest.approx(opacity)


def test_an_overlay_not_to_be_shown_once_a_tile_is_let_go_of_is_hidden(mocker):
    block = mocker.Mock()
    block.overlay.is_shown = True
    # the overlay turned off meanwhile, say
    control = overlay_part_of(block, show=False, put_away=None)
    order = []
    # hidden, with no marks to keep it up for
    control.put_away.side_effect = lambda: order.append("hide")
    block.overlay.set_out_of_sight.side_effect = lambda is_out: order.append(is_out)

    control.set_layout_drag(True)
    control.set_layout_drag(False)

    # hidden while still out of sight: never seen again
    assert order == [True, "hide", False]


def test_an_overlay_hidden_before_a_tile_is_dragged_stays_hidden(mocker):
    block = mocker.Mock()
    block.overlay.is_shown = False
    control = overlay_part_of(block, show=True, put_away=None)

    control.set_layout_drag(True)
    control.set_layout_drag(False)

    control.show.assert_not_called()
