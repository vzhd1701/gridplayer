"""When a cell's overlay is up, and when it goes: shown for a while or for
good, faded in and out, kept for what stays of it, put out of sight while the
layout is dragged.

The overlay itself is `block.overlay`, an OverlayBlock or one of the windows
standing in for it; which one, and what its buttons do, is said here. When the
pointer brings it up is OverlayHover's.
"""

from functools import partial
from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.settings import Settings
from gridplayer.utils.qt import qt_connect
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_overlay import (
    OverlayBlock,
    OverlayBlockChild,
    OverlayBlockFloating,
    OverlayFakeInvisible,
    OverlayMode,
    is_layered_child_supported,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class OverlayControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # a tile, or a line between cells, dragged; the overlay hidden
        # for it, to be shown again after
        self._is_layout_drag = False
        self._is_held_back = False

        # kept up for what stays of it alone, its controls out of sight:
        # see put_away
        self._is_trace = False

        self.hide_timer = QTimer(block)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self._timed_out)

    def cleaning_up(self) -> None:
        self.hide_timer.stop()

    def make(self) -> OverlayBlock:
        """Its overlay, made for how its video is drawn, and wired to it."""

        block = self._block

        if not block.has_native_surface():
            overlay = OverlayBlock(block)
        elif is_layered_child_supported():
            overlay = OverlayBlockChild(block)
        elif Settings().get("internal/fake_overlay_invisibility"):
            overlay = OverlayFakeInvisible(block)
        else:
            overlay = OverlayBlockFloating(block)

        if isinstance(overlay, OverlayBlockFloating):
            block.installEventFilter(overlay)

        # nothing played yet: no marks or line for a video not there
        overlay.set_mode(OverlayMode.LOADING)
        overlay.apply_rules(block.ctx.overlay)

        qt_connect(
            (overlay.set_vid_pos, partial(block.manual_seek, "seek.to_percent")),
            (overlay.set_volume, block.audio.set_volume),
            (overlay.exit_clicked, block.close),
            (overlay.controls_pressed, block.hover.pressed),
            (overlay.play_pause_clicked, block.play_pause),
            (overlay.mute_unmute_clicked, block.audio.mute_unmute),
            (overlay.bookmark_clicked, block.bookmarker.jump_to_marker),
            (overlay.bookmark_menu_requested, block.bookmarker.show_marker_menu),
            (overlay.list_place_clicked, block.navigation.show_list_window),
            (overlay.cell_bigger_clicked, partial(block.cell_size.step, "bigger")),
            (overlay.cell_smaller_clicked, partial(block.cell_size.step, "smaller")),
            (overlay.cell_size_clicked, block.cell_size.pick),
            (overlay.fill_space_clicked, block.cell_size.fill_tile),
            (overlay.fit_video_clicked, block.cell_size.fit_tile),
            (overlay.lock_tile_clicked, block.cell_size.lock_tile),
            (overlay.parameters_clicked, block.open_parameters),
            (overlay.previous_file_clicked, block.navigation.previous),
            (overlay.next_file_clicked, block.navigation.next),
            (overlay.stop_clicked, block.stop_playback),
            (overlay.retry_clicked, block.reload),
            (overlay.next_clicked, block.recovery.skip_now),
            (overlay.details_clicked, block.status.show_error_details),
            (block.time_change, overlay.set_position),
            (block.time_shown_change, overlay.set_position),
            (block.volume_change, overlay.set_volume_position),
            (block.label_change, overlay.set_label),
            (block.list_place_change, overlay.set_list_place),
            (block.color_change, overlay.set_color),
            (block.loop_start_change, overlay.set_loop_start),
            (block.loop_end_change, overlay.set_loop_end),
            (block.seek_marks_change, overlay.set_seek_marks),
            (block.is_paused_change, overlay.set_is_paused),
            # what it shows is the cell's to say, stopped or not
            (block.is_stopped_change, block.status.sync_overlay_mode),
            (block.is_in_progress_change, overlay.set_is_in_progress),
            (block.is_muted_change, overlay.set_is_muted),
            (block.info_change, overlay.set_info_label),
            (block.sync_offset_note_change, overlay.set_offset_tag),
            (block.still_txt_change, overlay.set_still_txt),
            (block.is_active_change, overlay.set_is_active),
            (overlay.trace_changed, self.keep_marks),
            (block.is_audio_present_change, overlay.set_volume_button_visible),
        )

        return overlay

    @property
    def is_up(self) -> bool:
        """Its overlay shown with its controls, not only what stays of it."""

        return self._block.overlay.is_shown and not self._is_trace

    def show(self) -> bool:
        """Its overlay shown, unless it is not to be now. Returns whether it
        was."""

        # shown while loading too, and once it failed: for what it shows.
        # Kept in step even while it stays hidden: dragging shows it, and
        # its drop disc is solid over a cell with no picture, see-through
        # over a playing one
        self._block.status.sync_overlay_mode()
        if self._block.ctx.is_drag_ui or self._block.ctx.is_overlay_suppressed:
            return False
        if self._block.ctx.overlay.is_never:
            return False
        if self._is_layout_drag:
            return False
        # Hardware overlays are windows of their own; do not remap them while
        # this cell is hidden (single-mode background, minimized, etc.).
        if not self._block.isVisible():
            return False

        was_up = self.is_up

        self._set_trace(False)
        self._block.overlay.show()
        self._block.cell_size.sync_steps()

        if not self._block.ctx.overlay.is_fade:
            self._block.overlay.stop_fade()
        elif not was_up or self._block.overlay.is_fading_out:
            self._block.overlay.fade_in(is_from_nothing=not was_up)

        if not self._block.ctx.overlay.is_always:
            self.hide_timer.start(1000 * self._block.ctx.overlay.timeout_s)
        return True

    def offer(self) -> bool:
        """Something happened to it by itself: loaded, moved on along its
        list, paused or stopped with the others. Its overlay shown for it
        only under the pointer, or where Show on load and play/pause says so,
        rather than every cell's at once; kept in step either way.
        Returns whether it was shown."""

        rules = self._block.ctx.overlay

        if rules.is_on_load or rules.is_always or self._block.is_pointed_at():
            return self.show()

        self._block.status.sync_overlay_mode()
        self.keep_marks()
        return False

    def hide(self) -> None:
        if self._is_held_up():
            return

        if self._block.ctx.is_overlay_suppressed:
            self.hide_timer.stop()
            self._block.overlay.hide()
            return

        if self._block.ctx.overlay.is_fade and self.is_up and self._block.isVisible():
            self.hide_timer.stop()
            self._block.overlay.fade_out(self._faded_out)
            return

        self.put_away()

    def put_away(self) -> None:
        """The overlay hidden, or kept up with what stays of it alone: the
        line, the marks, the active cell's border (OverlayBlock.has_trace),
        and the cell's own marks (video_block_marks.py)."""

        self._block.overlay.stop_fade()

        is_kept = (
            (self._block.marks.is_kept or self._block.overlay.has_trace())
            and self._block.isVisible()
            and not self._block.ctx.is_drag_ui
            and not self._block.ctx.is_overlay_suppressed
            and not self._is_layout_drag
        )

        if not is_kept:
            self._block.overlay.hide()
            return

        self.hide_timer.stop()
        self._set_trace(True)
        self._block.overlay.show()

    def settle(self) -> None:
        """The overlay as it is to be with nothing going on: up for good,
        or put away, with what stays of it; none at all while the layout
        is edited."""

        self.hide_timer.stop()

        if self._block.ctx.is_overlay_suppressed:
            self._block.overlay.hide()
            return

        is_kept_up = (
            self._block.ctx.overlay.is_always
            or self._block.navigation.is_list_window_shown
        )
        if is_kept_up and self.show():
            return

        self.put_away()

    def keep_marks(self) -> None:
        """The marks changed: the overlay up for them, or put away with
        none left. One with its controls shown has them already. Left as it
        is during a drag: hiding the window that got the press ends it, and
        the drag's end puts it away (set_layout_drag, set_drag_ui)."""

        if self.is_up:
            return

        if self._is_layout_drag or self._block.ctx.is_drag_ui:
            return

        self.put_away()

    def _timed_out(self) -> None:
        # the pointer resting on its controls: looked at again as long later
        if self.is_kept_by_pointer():
            self.hide_timer.start()
            return

        self.hide()

    def _faded_out(self) -> None:
        """Its controls gone: put away, unless something came meanwhile
        that holds it up, its controls back for it."""

        if self._is_held_up():
            self._block.overlay.stop_fade()
            return

        self.put_away()

    def is_kept_by_pointer(self) -> bool:
        """Its overlay kept up past its time by the pointer resting on its
        controls (Keep while pointing at controls)."""

        rules = self._block.ctx.overlay

        return (
            rules.is_kept_pointed
            and rules.is_on_pointer
            and self.is_up
            and self._block.hover.is_resting_on_controls
        )

    def _is_held_up(self) -> bool:
        """Something on its overlay that is not to go: a drag (hiding the
        window that got the press would end it), a selection to zoom to or
        how to make one, the List window playing in it, or Always."""

        if (
            self._block.ctx.is_drag_ui
            or self._is_layout_drag
            or self._block.view.is_zoom_ui()
        ):
            return True

        if self._block.ctx.is_overlay_suppressed:
            return False

        rules = self._block.ctx.overlay
        return rules.is_always or (
            not rules.is_never and self._block.navigation.is_list_window_shown
        )

    def set_layout_drag(self, is_layout_drag: bool) -> None:
        """A tile, or a line between cells, dragged: no overlay shown, for
        the pointer to go over on its way, nor drawn anew under it (see
        LayoutDragManager); shown again after, if it was."""

        self._is_layout_drag = is_layout_drag
        if is_layout_drag:
            self._is_held_back = self.is_up
            self.hide_timer.stop()
            self._block.overlay.set_out_of_sight(True)
            return

        # shown again while still out of sight, or hidden, if it is not
        # to be now: not seen a moment at the drag's end, either way; or
        # with its marks alone
        if self._is_held_back:
            self._is_held_back = False
            if not self.show():
                self.put_away()
        else:
            self.put_away()
        self._block.overlay.set_out_of_sight(False)

    def sync_chrome(self) -> None:
        """The overlay's controls in sight, but while something else is
        shown on it alone: a drag, a selection to zoom to, what stays of it."""

        is_busy = self._block.ctx.is_drag_ui or self._block.view.is_zoom_ui()

        self._block.overlay.set_is_chrome_visible(not is_busy and not self._is_trace)
        self._block.overlay.set_is_trace(not is_busy and self._is_trace)

    def _set_trace(self, is_trace: bool) -> None:
        if is_trace != self._is_trace:
            self._is_trace = is_trace
            self.sync_chrome()

    def sync_mark_state(self) -> None:
        """What its marks tell that the overlay hears of nowhere else: how
        far it is zoomed, and whether its picture or sound is changed."""

        if not self._block.has_video:
            return

        params = self._block.video_params

        self._block.overlay.set_mark_state(
            zoom=params.scale,
            has_effects=params.picture.is_changed or params.audio_effects.is_on,
        )

    def apply_rules(self) -> None:
        """The playlist's overlay settings changed: its overlay as they
        have it now; left up a while longer with the pointer on it, as it
        is after a change in a menu over it."""

        self._block.overlay.apply_rules(self._block.ctx.overlay)
        self._block.refresh_overlay_border()

        if (
            self.is_up
            and self._block.ctx.overlay.is_on_pointer
            and self._block.is_pointed_at()
        ):
            self.show()
            return

        self.settle()
