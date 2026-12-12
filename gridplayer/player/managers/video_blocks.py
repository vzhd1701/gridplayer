import contextlib
from functools import partial
from operator import attrgetter

from PyQt6.QtCore import Qt, pyqtSignal

from gridplayer.dialogs.audio_delay import SetAudioDelayDialog
from gridplayer.dialogs.input_dialog import QCustomSpinboxInput, QCustomSpinboxTimeInput
from gridplayer.dialogs.subtitle_delay import SetSubtitleDelayDialog
from gridplayer.models.audio_effects import Levelling
from gridplayer.models.video import Video
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import unavailable_effects
from gridplayer.params.static import (
    MAX_LIST_FAIL_WAIT_SEC,
    AudioChannelMode,
    FolderKinds,
    ListEndAction,
    ListFailAction,
    PictureScaling,
    SeekSyncMode,
    VideoAnchor,
    VideoCellViewMode,
    VideoEndAction,
    VideoTransform,
)
from gridplayer.player.managers.base import ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.aspect_calc import SyncedView
from gridplayer.utils.gl_window_size import repaint_now
from gridplayer.utils.media_libs import MediaLib
from gridplayer.utils.qt import MILLISECONDS, qt_connect, translate
from gridplayer.utils.step_sizes import seek_step_label, seek_step_ms
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_still import picture_time_dialog

# what [ALL] does to the views, which leaves the one synced to out of date
_VIEW_COMMANDS = frozenset(
    {
        "scale_increase",
        "scale_decrease",
        "scale_reset",
        "set_anchor",
        "shift_by",
        "shift_reset",
    }
)

# what [ALL] seeks: made by the one the others follow where seeks are synced
# by the time (see _seek_by_leader)
_ALL_SEEKS = frozenset({"seek_percent", "seek_random"})


class VideoBlocks:
    """Widget registry. Layout order lives on FlowLayout / GridLayout."""

    def __init__(self):
        self._by_instance: dict[str, VideoBlock] = {}
        self._by_video_id: dict[str, VideoBlock] = {}

    def __iter__(self):
        return iter(self._by_instance.values())

    def __len__(self):
        return len(self._by_instance)

    def append(self, block):
        self._by_instance[block.id] = block
        if block.video_params is not None:
            self._by_video_id[block.video_id] = block

    def remove(self, block):
        self._by_instance.pop(block.id, None)
        if block.video_params is not None:
            vid = block.video_id
            if self._by_video_id.get(vid) is block:
                del self._by_video_id[vid]

    def clear(self):
        self._by_instance.clear()
        self._by_video_id.clear()

    def reindex(self, block):
        """Refresh video_id key after set_video."""
        stale = [vid for vid, vb in self._by_video_id.items() if vb is block]
        for vid in stale:
            del self._by_video_id[vid]
        if block.video_params is not None:
            self._by_video_id[block.video_id] = block

    @property
    def unpaused(self):
        # held out of the time it follows to play once let go: playing
        return [v for v in self._by_instance.values() if v.is_meant_to_play]

    @property
    def initialized(self):
        return [v for v in self._by_instance.values() if v.is_video_initialized]

    @property
    def is_all_initialized(self):
        return all(v.is_video_initialized for v in self._by_instance.values())

    @property
    def videos(self) -> list[Video]:
        return [v.video_params for v in self._by_instance.values()]

    @property
    def video_ids(self) -> list[str]:
        return [vb.video_id for vb in self]

    def by_id(self, _id) -> VideoBlock | None:
        return self._by_instance.get(_id)

    def by_video_id(self, _id) -> VideoBlock | None:
        return self._by_video_id.get(str(_id))

    def blocks_for_ids(self, video_ids: list[str]) -> list[VideoBlock]:
        return [
            block
            for video_id in video_ids
            if (block := self.by_video_id(video_id)) is not None
        ]


def _start_cleanup(video_blocks) -> None:
    """Start releasing every player before waiting on any of them.

    Closing a block waits for its player to let go of the video output, which
    takes a noticeable moment in hardware mode. Done block by block that wait
    is serial, and closing a full grid reads as the videos going dark one
    after another. Starting them all first makes the waits overlap.
    """
    for video_block in list(video_blocks):
        video_block.cleanup_start()


class VideoBlocksManager(ManagerBase):
    video_count_changed = pyqtSignal(int)
    # the videos taken out of the grid, at once, in a batch too
    videos_removed = pyqtSignal(list)
    # a video's picture_shape is known now, or changed
    picture_shape_changed = pyqtSignal()
    playings_videos_count_changed = pyqtSignal(int)

    reload_all_closed = pyqtSignal()

    hide_overlay = pyqtSignal()
    show_overlay = pyqtSignal()
    set_drag_ui = pyqtSignal(bool)
    set_layout_drag = pyqtSignal(bool)
    set_pause = pyqtSignal(bool)
    all_stop_playback = pyqtSignal()

    close_all_signal = pyqtSignal()

    all_previous_video = pyqtSignal()
    all_next_video = pyqtSignal()
    all_shuffle_video = pyqtSignal()

    all_seek_shift_percent = pyqtSignal(int)
    all_seek_shift_ms = pyqtSignal(MILLISECONDS)
    all_seek_random = pyqtSignal()
    all_seek_percent = pyqtSignal(float)
    all_seek = pyqtSignal(MILLISECONDS)
    all_next_frame = pyqtSignal()
    all_previous_frame = pyqtSignal()
    all_next_chapter = pyqtSignal()
    all_previous_chapter = pyqtSignal()
    all_next_bookmark = pyqtSignal()
    all_previous_bookmark = pyqtSignal()

    all_set_loop_random = pyqtSignal(bool)
    all_set_loop_start = pyqtSignal()
    all_set_loop_end = pyqtSignal()
    all_loop_chapter = pyqtSignal()
    all_reset_loop = pyqtSignal()
    all_set_end_action = pyqtSignal(VideoEndAction)
    all_set_dir_recursive = pyqtSignal(bool)
    all_set_list_end_action = pyqtSignal(ListEndAction)
    all_set_list_fail_action = pyqtSignal(ListFailAction)
    all_set_list_fail_wait = pyqtSignal(int)
    all_set_picture_time = pyqtSignal(int)
    all_set_folder_kinds = pyqtSignal(FolderKinds)

    all_rate_increase = pyqtSignal()
    all_rate_decrease = pyqtSignal()
    all_rate_reset = pyqtSignal()

    all_scale_increase = pyqtSignal()
    all_scale_decrease = pyqtSignal()
    all_scale_reset = pyqtSignal()
    all_set_zoom_to_cursor = pyqtSignal(bool)
    all_set_picture_scaling = pyqtSignal(PictureScaling)

    all_crop = pyqtSignal(int, int, int, int)
    all_crop_off = pyqtSignal()
    all_set_crop_ratio = pyqtSignal(str)

    all_set_anchor = pyqtSignal(VideoAnchor)
    all_shift_by = pyqtSignal(int, int)
    all_shift_reset = pyqtSignal()
    all_set_shift_past_edges = pyqtSignal(bool)

    all_set_cell_view_mode = pyqtSignal(VideoCellViewMode)
    all_set_aspect_ratio = pyqtSignal(str)
    all_set_aspect_ratio_own = pyqtSignal()
    all_set_transform = pyqtSignal(VideoTransform)
    all_take_screenshot = pyqtSignal(bool)
    all_set_auto_reload_timer = pyqtSignal(int)
    all_set_audio_channel_mode = pyqtSignal(AudioChannelMode)

    all_set_audio_delay = pyqtSignal(int)
    all_audio_delay_increase = pyqtSignal()
    all_audio_delay_decrease = pyqtSignal()
    all_audio_delay_reset = pyqtSignal()

    all_set_subtitle_delay = pyqtSignal(int)
    all_subtitle_delay_increase = pyqtSignal()
    all_subtitle_delay_decrease = pyqtSignal()
    all_subtitle_delay_reset = pyqtSignal()

    all_volume_increase = pyqtSignal()
    all_volume_decrease = pyqtSignal()
    all_set_volume_max = pyqtSignal(int)
    all_set_levelling = pyqtSignal(Levelling)
    all_set_night_mode = pyqtSignal(bool)
    all_set_eq_preset = pyqtSignal(str)
    all_set_muted = pyqtSignal(bool)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._ctx.seek_sync_mode = Settings().get("playlist/seek_sync_mode")
        self._ctx.is_view_sync = Settings().get("playlist/view_sync")
        self._ctx.is_pause_sync = Settings().get("playlist/pause_sync")
        self._ctx.is_rate_sync = Settings().get("playlist/rate_sync")
        # the view the videos were last synced to, for one that loads after
        # to show as well; None with their views not synced
        self._ctx.synced_view = None
        self._view_leader_id: str | None = None
        self._ctx.is_disable_mouse_click_events = Settings().get(
            "playlist/disable_mouse_click_events"
        )
        self._ctx.is_disable_mouse_wheel_events = Settings().get(
            "playlist/disable_mouse_wheel_events"
        )
        self._ctx.is_disable_overlay = Settings().get("playlist/disable_overlay")
        self._ctx.is_show_overlay_border = Settings().get(
            "playlist/show_overlay_border"
        )
        self._ctx.is_overlay_hide_on_timeout = Settings().get(
            "playlist/overlay_hide_on_timeout"
        )
        self._ctx.overlay_timeout = Settings().get("playlist/overlay_timeout")
        self._ctx.is_drag_ui = False
        # a tile, or a line between cells, dragged
        self._is_layout_drag = False

        self._ctx.video_blocks = VideoBlocks()

        # the picture of every video switched off, the player in the tray
        self._ctx.is_video_decoding_stopped = False

        self._count_batch_depth = 0

    @property
    def commands(self):
        return {
            "all": self.cmd_all,
            "set_layout_drag": self.cmd_set_layout_drag,
            "all_play_pause": self.cmd_all_play_pause,
            "all_play": self.cmd_all_play,
            "all_pause": self.cmd_all_pause,
            "set_video_decoding_stopped": self.set_video_decoding_stopped,
            "all_seek_timecode": self.cmd_seek_timecode,
            "all_seek_step": self.cmd_seek_step,
            "seek_step_label": seek_step_label,
            "all_set_auto_reload_timer": self.cmd_set_auto_reload_timer,
            "all_set_audio_delay": self.cmd_set_audio_delay,
            "all_set_list_fail_wait": self.cmd_set_list_fail_wait,
            "all_set_picture_time": self.cmd_set_picture_time,
            "all_set_subtitle_delay": self.cmd_set_subtitle_delay,
            "is_videos": lambda: bool(self._ctx.video_blocks),
            "is_any_videos_initialized": self.is_any_videos_initialized,
            "is_any_videos_playable": self.is_any_videos_playable,
            "is_any_videos_stoppable": self.is_any_videos_stoppable,
            "is_any_videos_playable_not_live": self.is_any_videos_playable_not_live,
            "is_any_videos_seekable": self.is_any_videos_seekable,
            "is_any_videos_local_file": self.is_any_videos_local_file,
            "is_any_videos_navigable": self.is_any_videos_navigable,
            "is_any_videos_live": self.is_any_videos_live,
            "is_any_videos_still": self.is_any_videos_still,
            "is_any_videos_picture": self.is_any_videos_picture,
            "is_any_videos_have_audio": self.is_any_videos_have_audio,
            "is_all_audio_effect_possible": self.is_all_audio_effect_possible,
            "is_any_videos_have_subtitles": self.is_any_videos_have_subtitles,
            "is_any_videos_have_video": self.is_any_videos_have_video,
            "is_any_videos_have_chapters": self.is_any_videos_have_chapters,
            "is_any_videos_have_bookmarks": self.is_any_videos_have_bookmarks,
            "is_all_videos_param_set_to": self.is_all_videos_param_set_to,
            "is_seek_sync_mode_set_to": self.is_seek_sync_mode_set_to,
            "set_seek_sync_mode": self.set_seek_sync_mode,
            "line_up_offsets": self.line_up_offsets,
            "is_line_up_possible": self.is_line_up_possible,
            "clear_offsets": self.clear_offsets,
            "has_offsets": self.has_offsets,
            "is_view_sync": lambda: self._ctx.is_view_sync,
            "set_view_sync": self.set_view_sync,
            "toggle_view_sync": self.toggle_view_sync,
            "is_pause_sync": lambda: self._ctx.is_pause_sync,
            "set_pause_sync": self.set_pause_sync,
            "toggle_pause_sync": self.toggle_pause_sync,
            "is_rate_sync": lambda: self._ctx.is_rate_sync,
            "set_rate_sync": self.set_rate_sync,
            "toggle_rate_sync": self.toggle_rate_sync,
            "forget_synced_view": self.forget_synced_view,
            "reload_all": self.reload_videos,
            "is_disable_mouse_click_events": lambda: (
                self._ctx.is_disable_mouse_click_events
            ),
            "set_disable_mouse_click_events": self.set_disable_mouse_click_events,
            "toggle_disable_mouse_click_events": self.toggle_disable_mouse_click_events,
            "is_disable_mouse_wheel_events": lambda: (
                self._ctx.is_disable_mouse_wheel_events
            ),
            "set_disable_mouse_wheel_events": self.set_disable_mouse_wheel_events,
            "toggle_disable_mouse_wheel_events": self.toggle_disable_mouse_wheel_events,
            "is_disable_overlay": lambda: self._ctx.is_disable_overlay,
            "set_disable_overlay": self.set_disable_overlay,
            "toggle_disable_overlay": self.toggle_disable_overlay,
            "is_show_overlay_border": lambda: self._ctx.is_show_overlay_border,
            "set_show_overlay_border": self.set_show_overlay_border,
            "toggle_show_overlay_border": self.toggle_show_overlay_border,
            "is_overlay_hide_on_timeout": lambda: self._ctx.is_overlay_hide_on_timeout,
            "set_overlay_hide_on_timeout": self.set_overlay_hide_on_timeout,
            "toggle_overlay_hide_on_timeout": self.toggle_overlay_hide_on_timeout,
            "set_overlay_timeout": self.set_overlay_timeout,
            "add_video_blocks": self.add_videos,
            "remove_video_blocks": self.remove_videos,
            "video_count_batch": self.batch,
        }

    def cmd_all(self, command, *args):
        if command in _ALL_SEEKS and self._seek_by_leader(command, *args):
            return

        getattr(self, f"all_{command}").emit(*args)

        if command in _VIEW_COMMANDS:
            self._refresh_synced_view()

    def cmd_all_play_pause(self):
        is_at_least_one_unpaused = bool(self._ctx.video_blocks.unpaused)

        if is_at_least_one_unpaused:
            self.set_pause.emit(True)
        else:
            self.set_pause.emit(False)

    def cmd_all_play(self):
        self.set_pause.emit(False)

    def cmd_all_pause(self):
        self.set_pause.emit(True)

    def set_video_decoding_stopped(self, is_stopped: bool) -> None:
        """The pictures off while the player is in the tray, and back on."""

        self._ctx.is_video_decoding_stopped = is_stopped

        for vb in self._ctx.video_blocks:
            vb.set_video_decoding_stopped(is_stopped)

    def update_on_show(self, *_) -> None:
        """The window minimized, put in the tray or back: what's drawn goes by it."""

        for vb in self._ctx.video_blocks:
            if vb.video_driver is not None:
                vb.video_driver.update_on_show()

    def cmd_seek_timecode(self):
        time_ms = QCustomSpinboxTimeInput.get_time_ms_int(
            self.parent(),
            translate("Dialog - Enter timecode", "Enter timecode", "Header"),
        )

        if time_ms is None:
            return

        if self._seek_by_leader("seek", time_ms):
            return

        self.all_seek.emit(time_ms)

    def cmd_seek_step(self, slot, direction):
        """Every video by one of the playlist's seek steps; see
        VideoBlock.seek_step."""

        shift_ms = direction * seek_step_ms(slot)

        if self._seek_by_leader("seek_shift_ms", shift_ms):
            return

        self.all_seek_shift_ms.emit(shift_ms)

    def _seek_by_leader(self, command, *args) -> bool:
        """A seek of them all, where seeks are synced by the time: the
        active one's (else the first that can lead), the others following
        to the same moment, each in its own file, held where it is out of
        it. Each sent its own way, they'd be out of step. Whether it was."""

        if self._ctx.seek_sync_mode != SeekSyncMode.TIMECODE:
            return False

        leader = next(
            (
                vb
                for vb in (self._ctx.active_block, *self._ctx.video_blocks)
                if vb is not None and vb.is_video_initialized and vb.is_seekable
            ),
            None,
        )

        if leader is None:
            return False

        leader.manual_seek(command, *args)
        return True

    def cmd_set_auto_reload_timer(self):
        time_minutes = QCustomSpinboxInput.get_int(
            parent=self.parent(),
            title=translate(
                "Dialog - Set auto reload timer", "Set auto reload timer", "Header"
            ),
            special_text=translate("Auto Reload Timer", "Disabled"),
            _min=0,
            _max=1000,
        )

        self.all_set_auto_reload_timer.emit(time_minutes)

    def cmd_set_audio_delay(self):
        # nothing to hear it against while it is being set, so this one is
        # typed rather than found by ear the way a single video's is
        delay_ms = SetAudioDelayDialog.get_delay_ms(parent=self.parent())

        if delay_ms is None:
            return

        self.all_set_audio_delay.emit(delay_ms)

    def cmd_set_list_fail_wait(self):
        wait_sec = QCustomSpinboxInput.get_int(
            parent=self.parent(),
            title=translate("When Video Fails", "Play next after (sec)"),
            #: value of "Next after" at 0: the next video plays without waiting
            special_text=translate("When Video Fails", "At once"),
            initial_value=PlaylistSettings().get("video_defaults/list_fail_wait"),
            _min=0,
            _max=MAX_LIST_FAIL_WAIT_SEC,
            cancel_value=None,
        )

        if wait_sec is None:
            return

        self.all_set_list_fail_wait.emit(wait_sec)

    def cmd_set_picture_time(self):
        seconds = picture_time_dialog(
            self.parent(), PlaylistSettings().get("video_defaults/picture_time")
        )

        if seconds is None:
            return

        self.all_set_picture_time.emit(seconds)

    def cmd_set_subtitle_delay(self):
        # nothing to see it against while it is being set, so this one is
        # typed rather than found by eye the way a single video's is
        delay_ms = SetSubtitleDelayDialog.get_delay_ms(parent=self.parent())

        if delay_ms is None:
            return

        self.all_set_subtitle_delay.emit(delay_ms)

    def set_disable_mouse_click_events(self, is_disabled):
        self._ctx.is_disable_mouse_click_events = is_disabled

    def toggle_disable_mouse_click_events(self):
        self._ctx.is_disable_mouse_click_events = (
            not self._ctx.is_disable_mouse_click_events
        )
        PlaylistSettings().set(
            "playlist/disable_mouse_click_events",
            self._ctx.is_disable_mouse_click_events,
        )

    def set_disable_mouse_wheel_events(self, is_disabled):
        self._ctx.is_disable_mouse_wheel_events = is_disabled

    def toggle_disable_mouse_wheel_events(self):
        self._ctx.is_disable_mouse_wheel_events = (
            not self._ctx.is_disable_mouse_wheel_events
        )
        PlaylistSettings().set(
            "playlist/disable_mouse_wheel_events",
            self._ctx.is_disable_mouse_wheel_events,
        )

    def set_disable_overlay(self, is_disabled):
        self._ctx.is_disable_overlay = is_disabled
        if is_disabled:
            self.hide_overlay.emit()
            return

        if not self._ctx.is_overlay_hide_on_timeout:
            self.show_overlay.emit()
            return

        # up as long as the List window is open on it, the others once the
        # mouse is over them
        for vb in self._ctx.video_blocks:
            if vb.navigation.is_list_window_shown:
                vb.show_overlay()

    def toggle_disable_overlay(self):
        value = not self._ctx.is_disable_overlay
        PlaylistSettings().set("playlist/disable_overlay", value)
        self.set_disable_overlay(value)

    def set_show_overlay_border(self, is_show):
        self._ctx.is_show_overlay_border = is_show
        for vb in self._ctx.video_blocks:
            vb.refresh_overlay_border()

    def toggle_show_overlay_border(self):
        value = not self._ctx.is_show_overlay_border
        PlaylistSettings().set("playlist/show_overlay_border", value)
        self.set_show_overlay_border(value)

    def set_overlay_hide_on_timeout(self, is_hide):
        self._ctx.is_overlay_hide_on_timeout = is_hide
        if is_hide:
            self.hide_overlay.emit()
            return
        self.show_overlay.emit()

    def toggle_overlay_hide_on_timeout(self):
        value = not self._ctx.is_overlay_hide_on_timeout
        PlaylistSettings().set("playlist/overlay_hide_on_timeout", value)
        self.set_overlay_hide_on_timeout(value)

    def set_overlay_timeout(self, timeout):
        self._ctx.overlay_timeout = timeout
        if not self._ctx.is_overlay_hide_on_timeout:
            return
        self.show_overlay.emit()

    def cmd_set_drag_ui(self, is_drag_ui: bool):
        if self._ctx.is_drag_ui == is_drag_ui:
            return
        self._ctx.is_drag_ui = is_drag_ui
        self.set_drag_ui.emit(is_drag_ui)

    def cmd_set_layout_drag(self, is_layout_drag: bool):
        if self._is_layout_drag == is_layout_drag:
            return
        self._is_layout_drag = is_layout_drag
        self.set_layout_drag.emit(is_layout_drag)

    def seek_sync_percent(self, leader: VideoBlock, percent):
        """The others to where the leader went, by percent, where seeks are
        synced that way. Not the leader, already on its way there: a second
        seek of each move doubles what a quick drag asks of it, and VLC
        lands so much later that the two play on apart."""

        if self._ctx.seek_sync_mode != SeekSyncMode.PERCENT:
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.seek_percent(percent)

    def seek_sync_timecode(self, leader: VideoBlock, timecode):
        """The others to where the leader went, by its time; see
        seek_sync_percent."""

        if self._ctx.seek_sync_mode != SeekSyncMode.TIMECODE:
            return

        self.seek_others_timecode(leader, timecode)

    def seek_others_timecode(self, leader: VideoBlock, timecode):
        """The others to the moment the leader is at, by its time, each as
        far into its file as its offset says (see SyncControl). Not a live
        one's: its time is the stream's, nothing the files go by.

        Where seeks don't go by the time (Seek Others, once), to the same
        time: the offsets are of no use there, and not shown.
        """

        if not leader.is_seekable or not leader.is_video_initialized:
            return

        others = [vb for vb in self._ctx.video_blocks if vb is not leader]

        if self._ctx.seek_sync_mode != SeekSyncMode.TIMECODE:
            for vb in others:
                vb.seek(timecode)
            return

        shared_ms = leader.sync.shared_time(timecode)

        for vb in others:
            vb.sync.go_to(shared_ms)

    def is_seek_sync_mode_set_to(self, mode):
        return self._ctx.seek_sync_mode == mode

    def set_seek_sync_mode(self, mode):
        PlaylistSettings().set("playlist/seek_sync_mode", mode)
        self._ctx.seek_sync_mode = mode

        # the offsets on the bars, there only where seeks go by the time;
        # nothing held out of a time no longer shared
        for vb in self._ctx.video_blocks:
            vb.sync.show_offset()
            if mode != SeekSyncMode.TIMECODE:
                vb.sync.let_go()

    def _lined_up(self) -> list:
        return [
            vb
            for vb in self._ctx.video_blocks
            if vb.is_video_initialized and vb.is_seekable
        ]

    def is_line_up_possible(self) -> bool:
        return len(self._lined_up()) > 1

    def line_up_offsets(self):
        """What each video shows now is the same moment: their offsets
        from where they are, the active one's kept (the first's, with none
        active), and seeks synced by the time from now on."""

        blocks = self._lined_up()
        if len(blocks) < 2:
            return

        active = self._ctx.active_block
        first = active if active in blocks else blocks[0]
        shared_ms = first.sync.shared_time(first.arriving_time)

        for vb in blocks:
            # where it is now, held there or not: in the shared time there,
            # playing again if the others it follows are
            vb.sync.take_offset(vb.arriving_time - shared_ms, is_silent=False)
            vb.sync.let_go()

        if self._ctx.seek_sync_mode != SeekSyncMode.TIMECODE:
            self.set_seek_sync_mode(SeekSyncMode.TIMECODE)

    def has_offsets(self) -> bool:
        return any(vb.sync.offset for vb in self._ctx.video_blocks)

    def clear_offsets(self):
        """Seeks synced by the time to go to the same time in every video
        again, each one left where it is."""

        for vb in self._ctx.video_blocks:
            if vb.sync.offset:
                vb.sync.take_offset(0, is_silent=False)

    def set_view_sync(self, is_sync: bool):
        """Have the others show the part of their pictures one is zoomed or
        moved to, or not. From the next zoom or move on: switched on, the
        videos are left as they are until then."""

        if is_sync == self._ctx.is_view_sync:
            return

        self._ctx.is_view_sync = is_sync
        self.forget_synced_view()

    def toggle_view_sync(self):
        value = not self._ctx.is_view_sync
        PlaylistSettings().set("playlist/view_sync", value)
        self.set_view_sync(value)

    def set_pause_sync(self, is_sync: bool):
        self._ctx.is_pause_sync = is_sync

    def toggle_pause_sync(self):
        value = not self._ctx.is_pause_sync
        PlaylistSettings().set("playlist/pause_sync", value)
        self.set_pause_sync(value)

    def set_rate_sync(self, is_sync: bool):
        self._ctx.is_rate_sync = is_sync

    def toggle_rate_sync(self):
        value = not self._ctx.is_rate_sync
        PlaylistSettings().set("playlist/rate_sync", value)
        self.set_rate_sync(value)

    def forget_synced_view(self):
        """Let a video that loads from now on show its own view, as it has
        it, until the next zoom or move is synced. Once a snapshot's views
        are put in place, say."""

        self._ctx.synced_view = None
        self._view_leader_id = None

    def sync_view(self, leader: VideoBlock, synced: SyncedView):
        """The others to show the part of their pictures the leader does,
        zoomed or moved by the viewer, where their views are synced."""

        if not self._ctx.is_view_sync:
            return

        self._ctx.synced_view = synced
        self._view_leader_id = leader.id

        self._follow_view(leader, synced)

    def sync_view_single(self, leader: VideoBlock, synced: SyncedView):
        """The others to show the part of their pictures the leader does,
        this once, synced or not."""

        if self._ctx.is_view_sync:
            self.sync_view(leader, synced)
            return

        self._follow_view(leader, synced)

    def _follow_view(self, leader: VideoBlock, synced: SyncedView):
        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.view.follow(synced)

    def _refresh_synced_view(self):
        """The view to sync to as the one it was taken from now has it, all
        of them zoomed or moved alike: else one that loads after would go
        back to the view before."""

        if self._ctx.synced_view is None:
            return

        leader = self._ctx.video_blocks.by_id(self._view_leader_id)
        synced = leader.view.synced() if leader is not None else None

        if synced is not None:
            self._ctx.synced_view = synced

    def sync_pause(self, leader: VideoBlock, is_paused: bool):
        """The others to play or pause as the leader was by the viewer,
        where that is synced.

        Not those single mode keeps paused out of sight: they stay paused,
        to take up where they were once it is left.

        Played where seeks are synced by the time with offsets, the others
        go to its moment first: each was left where it was when opened.
        """

        if not is_paused and self._is_lined_up_on_play():
            self.seek_others_timecode(leader, leader.time)

        if not self._ctx.is_pause_sync:
            return

        is_kept_paused = getattr(self._ctx, "is_single_mode", False) and getattr(
            self._ctx, "is_pause_background_videos", False
        )

        for vb in self._ctx.video_blocks:
            if vb is leader or (is_kept_paused and vb.isHidden()):
                continue

            vb.set_pause(is_paused)

    def _is_lined_up_on_play(self) -> bool:
        return self._ctx.seek_sync_mode == SeekSyncMode.TIMECODE and self.has_offsets()

    def follow_clock(self, clock: VideoBlock, time_ms: int, _length: int):
        """A time one playing is at, for those held out of the shared time
        to go back into it by (see SyncControl). Not one whose seek is
        still on its way: it says where it was until it lands; nor a live
        one, whose time is the stream's, nor a still, whose clock runs on
        (VLC's)."""

        if (
            self._ctx.seek_sync_mode != SeekSyncMode.TIMECODE
            or not clock.is_seekable
            or clock.sync.is_held
            or clock.video_params.is_paused
            or clock.is_seek_on_its_way
        ):
            return

        for vb in self._ctx.video_blocks:
            if vb is not clock and vb.sync.is_held:
                vb.sync.follow_clock(clock, time_ms)

    def sync_frame_step_pause(self, is_paused: bool):
        """All paused for a step to another frame, where the others follow:
        their play and pause synced, or the seek that comes with the step."""

        if self._ctx.is_pause_sync or self._ctx.seek_sync_mode != SeekSyncMode.DISABLED:
            self.set_pause.emit(is_paused)

    def sync_frame_step(self, leader: VideoBlock):
        """The others to where the leader's step by its own frames landed, where
        seeks are synced. Not the leader, whom a seek by the time could take off
        the frame it stepped to: its frames come at no steady rate."""

        mode = self._ctx.seek_sync_mode

        if mode == SeekSyncMode.TIMECODE:
            self.seek_others_timecode(leader, leader.time)
            return

        if mode != SeekSyncMode.PERCENT:
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.seek_percent(leader.position)

    def sync_rate(self, leader: VideoBlock, rate: float):
        """The others to play at the leader's speed, where that is synced."""

        if not self._ctx.is_rate_sync:
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.follow_rate(rate)

    def apply_subtitle_encoding(self, encoding: str):
        """Give the videos already open a subtitle encoding that has changed.

        What a subtitle file is read as is settled when the input opens, so
        a video that is already playing has to be opened again to take a new
        one. Handing it a video that differs is enough -- set_video reopens
        on its own account once it does.
        """

        for vb in self._ctx.video_blocks:
            vb.subtitles.set_encoding(encoding)

    def apply_sponsorblock_settings(self):
        """Mark and skip in the videos already open as the settings now say.

        Switched on, a video looks itself up; switched off, it drops what it
        marked. What was found is kept either way.
        """

        for vb in self._ctx.video_blocks:
            vb.sponsorblock.apply_settings()

    def is_any_videos_initialized(self):
        return bool(self._ctx.video_blocks.initialized)

    def is_any_videos_playable(self):
        return any(vb.is_playable for vb in self._ctx.video_blocks)

    def is_any_videos_stoppable(self):
        return any(vb.is_stoppable for vb in self._ctx.video_blocks)

    def is_any_videos_playable_not_live(self):
        return any(vb.is_playable and not vb.is_live for vb in self._ctx.video_blocks)

    def is_any_videos_seekable(self):
        return any(vb.is_seekable for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_still(self):
        return any(vb.is_still for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_live(self):
        return any(vb.is_live for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_audio(self):
        return any(vb.audio.tracks for vb in self._ctx.video_blocks.initialized)

    def is_all_audio_effect_possible(self, name):
        """Greyed out where a video plays on an MPV without the effect's
        filters, by its name in AudioEffects. VLC has them all."""

        is_on_mpv = any(
            vb.video_driver.media_lib == MediaLib.MPV
            for vb in self._ctx.video_blocks.initialized
        )

        return not is_on_mpv or name not in unavailable_effects(abilities.known())

    def is_any_videos_picture(self):
        return any(vb.is_picture for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_video(self):
        return any(vb.video_tracks for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_subtitles(self):
        return any(vb.subtitles.has_any for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_chapters(self):
        # a live stream never has any; see ChapterControl.update
        return any(vb.chapters.all for vb in self._ctx.video_blocks.initialized)

    def is_all_videos_param_set_to(self, param_name, param_value):
        """Whether every video has it so, which ticks the choice for all.

        Every one, stopped and loading too: a choice for all is made for
        them as well. Neither choice is ticked while they differ.
        """

        params = [
            vb.video_params
            for vb in self._ctx.video_blocks
            if vb.video_params is not None
        ]

        # a part of one, as "audio_effects.levelling", by its dotted name
        value_of = attrgetter(param_name)
        return bool(params) and all(value_of(p) == param_value for p in params)

    def is_any_videos_have_bookmarks(self):
        return any(
            vb.bookmarks and not vb.is_live for vb in self._ctx.video_blocks.initialized
        )

    def is_any_videos_local_file(self):
        return any(vb.is_local_file and vb.is_playable for vb in self._ctx.video_blocks)

    def is_any_videos_navigable(self):
        return any(
            vb.media_list is not None or (vb.is_local_file and vb.is_playable)
            for vb in self._ctx.video_blocks
        )

    def reload_videos(self):
        """Open every video again, in players started afresh.

        The cells stay on screen while their players let go, each saying it
        loads again, and new ones take their places once the players are
        started again. Closed first, the grid was shown empty, its empty cell
        and all, until the new ones came.
        """
        video_blocks = list(self._ctx.video_blocks)
        videos = self._ctx.video_blocks.videos

        self._log.debug("Reload: letting the players go")

        # said by all of them before any lets go: a hardware video's cell,
        # once its player has, shows what was there before its picture came
        for video_block in video_blocks:
            video_block.show_reloading()

        _start_cleanup(video_blocks)

        for video_block in video_blocks:
            video_block.release_player()

        self._log.debug("Reload: terminating driver")

        self.reload_all_closed.emit()

        if not video_blocks:
            return

        self._log.debug("Reload: adding videos back")

        # the new ones laid out in their places and shown, the old ones gone,
        # all before the window is painted again
        with self.batch():
            self._take_off_screen(video_blocks)
            self.forget_synced_view()

            # before the new ones come: closing one stops its list being read
            # for its video, theirs too
            for video_block in video_blocks:
                video_block.close_silently()

            self.add_videos(videos)

    @contextlib.contextmanager
    def batch(self):
        self._count_batch_depth += 1
        try:
            yield
        finally:
            self._count_batch_depth -= 1
            if self._count_batch_depth == 0:
                self._emit_video_count()

    def _in_count_batch(self):
        return self._count_batch_depth > 0

    def _emit_video_count(self):
        self.video_count_changed.emit(len(self._ctx.video_blocks))

    def add_videos(self, videos):
        videos = list(videos)
        added = [self._add_video_block(v) for v in videos]
        if not self._in_count_batch():
            self._emit_video_count()
        return added

    def remove_videos(self, video_ids):
        leftover_set = set(video_ids)
        if not leftover_set:
            return
        removed = [vb for vb in self._ctx.video_blocks if vb.video_id in leftover_set]

        self._take_off_screen(removed)

        _start_cleanup(removed)
        for vb in removed:
            vb.close_silently()

    def close_single(self, _id):
        closing_block = self._ctx.video_blocks.by_id(_id)
        if closing_block.can_reopen:
            self._ctx.commands.remember_closed([closing_block])
        self._ctx.video_blocks.remove(closing_block)
        self.videos_removed.emit([closing_block])

        if not self._in_count_batch():
            self._emit_video_count()

    def close_all(self):
        """Close every video, off screen all at once before any wait.

        The waits for the players overlap (see _start_cleanup), but the
        window is not painted while they run, and each block was hidden only
        as it closed: hardware videos still on show played on, each going
        black the moment its player let go, in whatever order the players
        did, and the grid's empty cell came up only once the last wait was
        over, the window blank until then. So every block is hidden, and the
        grid laid out without them, and that painted, before the first wait.
        """
        video_blocks = list(self._ctx.video_blocks)

        self._log.debug("Clearing video blocks array")

        self.forget_synced_view()
        self._take_off_screen(video_blocks)

        _start_cleanup(video_blocks)

        self.close_all_signal.emit()

    def _take_off_screen(self, video_blocks):
        """Hidden and out of the grid, and the window painted without them,
        before any of their players is waited on: it is not painted while
        they are, and a hardware video's cell, once its player lets go,
        shows what was painted there before its picture came.

        In a batch, laid out and painted once it is over, along with what
        else it brings.
        """

        is_any_shown = any(vb.isVisible() for vb in video_blocks)

        for vb in video_blocks:
            vb.hide()
            self._ctx.video_blocks.remove(vb)

        self.videos_removed.emit(list(video_blocks))

        if self._in_count_batch():
            return

        self._emit_video_count()

        if is_any_shown:
            repaint_now(self.parent())

    def playing_count_change(self):
        playing_videos_count = len(self._ctx.video_blocks.unpaused)
        self.playings_videos_count_changed.emit(playing_videos_count)

    def _add_video_block(self, video):
        vb = VideoBlock(
            video_driver=self._ctx.video_driver,
            context=self._ctx,
            parent=self.parent(),
        )

        vb.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        qt_connect(
            (vb.about_to_close, self.close_single),
            (vb.is_paused_change, self.playing_count_change),
            (vb.picture_shape_change, self.picture_shape_changed),
            (vb.sync_percent, partial(self.seek_sync_percent, vb)),
            (vb.sync_time, partial(self.seek_sync_timecode, vb)),
            (vb.sync_percent_single, self.all_seek_percent),
            (vb.sync_time_single, partial(self.seek_others_timecode, vb)),
            (vb.sync_paused, self.sync_frame_step_pause),
            (vb.sync_stepped, partial(self.sync_frame_step, vb)),
            (vb.sync_pause, partial(self.sync_pause, vb)),
            (vb.sync_view, partial(self.sync_view, vb)),
            (vb.sync_view_single, partial(self.sync_view_single, vb)),
            (vb.sync_rate, partial(self.sync_rate, vb)),
            (vb.time_change, partial(self.follow_clock, vb)),
            (self.set_pause, vb.set_pause),
            (self.all_stop_playback, vb.stop_playback),
            (self.all_seek_shift_percent, vb.seek_shift_percent),
            (self.all_seek_shift_ms, vb.seek_shift_ms),
            (self.all_seek_random, vb.seek_random),
            (self.all_seek_percent, vb.seek_percent),
            (self.all_seek, vb.seek),
            (self.all_next_frame, vb.next_frame),
            (self.all_previous_frame, vb.previous_frame),
            (self.all_next_chapter, vb.chapters.next),
            (self.all_previous_chapter, vb.chapters.previous),
            (self.all_next_bookmark, vb.bookmarker.next),
            (self.all_previous_bookmark, vb.bookmarker.previous),
            (self.all_set_loop_random, vb.loop.set_random),
            (self.all_set_loop_start, vb.loop.set_start),
            (self.all_set_loop_end, vb.loop.set_end),
            (self.all_loop_chapter, vb.chapters.loop),
            (self.all_reset_loop, vb.loop.reset),
            (self.all_set_end_action, vb.set_end_action),
            (self.all_set_dir_recursive, vb.navigation.set_dir_recursive),
            (self.all_set_list_end_action, vb.navigation.set_list_end_action),
            (self.all_set_list_fail_action, vb.recovery.set_fail_action),
            (self.all_set_list_fail_wait, vb.recovery.set_fail_wait),
            (self.all_set_picture_time, vb.still.set_time),
            (self.all_set_folder_kinds, vb.navigation.set_folder_kinds),
            (self.all_rate_increase, vb.rate_increase),
            (self.all_rate_decrease, vb.rate_decrease),
            (self.all_rate_reset, vb.rate_reset),
            (self.all_scale_increase, vb.view.scale_increase),
            (self.all_scale_decrease, vb.view.scale_decrease),
            (self.all_scale_reset, vb.view.scale_reset),
            (self.all_set_zoom_to_cursor, vb.view.set_zoom_to_cursor),
            (self.all_set_picture_scaling, vb.view.set_picture_scaling),
            (self.all_crop, vb.view.crop),
            (self.all_crop_off, vb.view.crop_off),
            (self.all_set_crop_ratio, vb.view.set_crop_ratio),
            (self.all_set_anchor, vb.view.set_anchor),
            (self.all_shift_by, vb.view.shift_by),
            (self.all_shift_reset, vb.view.shift_reset),
            (self.all_set_shift_past_edges, vb.view.set_shift_past_edges),
            (self.all_set_cell_view_mode, vb.view.set_cell_view_mode),
            (self.all_set_aspect_ratio, vb.view.set_aspect_ratio),
            (self.all_set_aspect_ratio_own, vb.view.set_aspect_ratio_own),
            (self.all_set_transform, vb.set_transform),
            (self.all_take_screenshot, vb.screenshot.take),
            (self.all_set_auto_reload_timer, vb.stream.set_reload_timer),
            (self.all_set_audio_channel_mode, vb.audio.set_channel_mode),
            (self.all_set_audio_delay, vb.audio.set_delay),
            (self.all_audio_delay_increase, vb.audio.delay_increase),
            (self.all_audio_delay_decrease, vb.audio.delay_decrease),
            (self.all_audio_delay_reset, vb.audio.delay_reset),
            (self.all_set_subtitle_delay, vb.subtitles.set_delay),
            (self.all_subtitle_delay_increase, vb.subtitles.delay_increase),
            (self.all_subtitle_delay_decrease, vb.subtitles.delay_decrease),
            (self.all_subtitle_delay_reset, vb.subtitles.delay_reset),
            (self.all_volume_increase, vb.audio.volume_increase),
            (self.all_volume_decrease, vb.audio.volume_decrease),
            (self.all_set_volume_max, vb.audio.set_volume_max),
            (self.all_set_levelling, vb.audio.set_levelling),
            (self.all_set_night_mode, vb.audio.set_night_mode),
            (self.all_set_eq_preset, vb.audio.set_eq_preset),
            (self.all_set_muted, vb.audio.set_muted),
            (self.all_previous_video, vb.navigation.previous),
            (self.all_next_video, vb.navigation.next),
            (self.all_shuffle_video, vb.navigation.shuffle),
            (self.hide_overlay, vb.hide_overlay),
            (self.show_overlay, vb.show_overlay),
            (self.set_drag_ui, vb.set_drag_ui),
            (self.set_layout_drag, vb.set_layout_drag),
            (self.close_all_signal, vb.close_silently),
        )

        vb.set_video(video)

        self._ctx.video_blocks.append(vb)

        return vb
