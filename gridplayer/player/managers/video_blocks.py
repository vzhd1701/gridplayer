import contextlib
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping
from functools import partial
from operator import attrgetter
from typing import Any
from uuid import UUID

from PyQt6.QtCore import QRect, Qt, pyqtSignal

from gridplayer.dialogs.audio_delay import SetAudioDelayDialog
from gridplayer.dialogs.subtitle_delay import SetSubtitleDelayDialog
from gridplayer.models.overlay_rules import OVERLAY_SETTINGS, OverlayRules
from gridplayer.models.video import Video
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import unavailable_effects
from gridplayer.params.static import (
    OverlayShow,
    SeekSyncMode,
)
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.wiring import connect_block
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.gl_window_size import repaint_now
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.utils.there import there
from gridplayer.utils.video.aspect_calc import SyncedView
from gridplayer.utils.video.step_sizes import seek_step_label, seek_step_ms
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.video_block import VideoBlock

# what [ALL] does to the views, which leaves the one synced to out of date
_VIEW_COMMANDS = frozenset(
    {
        "view.scale_increase",
        "view.scale_decrease",
        "view.scale_reset",
        "view.set_anchor",
        "view.shift_by",
        "view.shift_reset",
    }
)

# what [ALL] seeks: made by the one the others follow where seeks are synced
# by the time (see _seek_by_leader)
_ALL_SEEKS = frozenset({"seek.to_percent", "seek.to_random"})


class VideoBlocks:
    """Widget registry. Layout order lives on FlowLayout / GridLayout."""

    def __init__(self) -> None:
        self._by_instance: dict[str, VideoBlock] = {}
        self._by_video_id: dict[str, VideoBlock] = {}

    def __iter__(self) -> Iterator[VideoBlock]:
        return iter(self._by_instance.values())

    def __len__(self) -> int:
        return len(self._by_instance)

    def __contains__(self, block: VideoBlock) -> bool:
        return self._by_instance.get(block.id) is block

    def append(self, block: VideoBlock) -> None:
        self._by_instance[block.id] = block
        if block.has_video:
            self._by_video_id[block.video_id] = block

    def remove(self, block: VideoBlock) -> None:
        self._by_instance.pop(block.id, None)
        if block.has_video:
            vid = block.video_id
            if self._by_video_id.get(vid) is block:
                del self._by_video_id[vid]

    def clear(self) -> None:
        self._by_instance.clear()
        self._by_video_id.clear()

    def reindex(self, block: VideoBlock) -> None:
        """Refresh video_id key after set_video."""
        stale = [vid for vid, vb in self._by_video_id.items() if vb is block]
        for vid in stale:
            del self._by_video_id[vid]
        if block.has_video:
            self._by_video_id[block.video_id] = block

    @property
    def unpaused(self) -> list[VideoBlock]:
        # held out of the time it follows to play once let go: playing
        return [v for v in self._by_instance.values() if v.is_meant_to_play]

    @property
    def initialized(self) -> list[VideoBlock]:
        return [v for v in self._by_instance.values() if v.is_video_initialized]

    @property
    def is_all_initialized(self) -> bool:
        return all(v.is_video_initialized for v in self._by_instance.values())

    @property
    def videos(self) -> list[Video]:
        return [v.video_params for v in self._by_instance.values()]

    @property
    def video_ids(self) -> list[str]:
        return [vb.video_id for vb in self]

    def by_id(self, _id: str) -> VideoBlock | None:
        return self._by_instance.get(_id)

    def by_video_id(self, _id: UUID | str) -> VideoBlock | None:
        return self._by_video_id.get(str(_id))

    def blocks_for_ids(self, video_ids: list[str]) -> list[VideoBlock]:
        return [
            block
            for video_id in video_ids
            if (block := self.by_video_id(video_id)) is not None
        ]


def _start_cleanup(video_blocks: Iterable[VideoBlock]) -> None:
    """Start releasing every player before waiting on any of them.

    Closing a block waits for its player to let go of the video output, which
    takes a noticeable moment in hardware mode. Done block by block that wait
    is serial, and closing a full grid reads as the videos going dark one
    after another. Starting them all first makes the waits overlap.
    """
    for video_block in list(video_blocks):
        video_block.cleanup_start()


class VideoBlocksManager(ManagerBase):
    name = "video_blocks"

    video_count_changed = pyqtSignal(int)
    # the videos taken out of the grid, at once, in a batch too
    videos_removed = pyqtSignal(list)
    # a video's picture_shape is known now, or changed
    picture_shape_changed = pyqtSignal()
    playings_videos_count_changed = pyqtSignal(int)
    # a video's player broke in a way the app can't go on from: the traceback
    player_crashed = pyqtSignal(str)

    reload_all_closed = pyqtSignal()
    # the same videos in new cells, by the old one of each: no change of
    # count, which would leave Single Mode and forget the snapshots
    videos_reloaded = pyqtSignal(object)

    set_drag_ui = pyqtSignal(bool)
    set_layout_drag = pyqtSignal(bool)
    set_pause = pyqtSignal(bool)

    close_all_signal = pyqtSignal()

    connections = (("reload_all_closed", "video_driver.cleanup"),)

    block_connections = (
        ("block.about_to_close", "close_single"),
        ("block.is_paused_change", "playing_count_change"),
        ("block.is_meant_to_play_change", "playing_count_change"),
        ("block.picture_shape_change", "picture_shape_changed"),
        ("block.crashed", "player_crashed"),
        ("block.sync_percent", "seek_sync_percent(block)"),
        ("block.sync_time", "seek_sync_timecode(block)"),
        ("block.sync_percent_single", "seek_all_percent"),
        ("block.sync_time_single", "seek_others_timecode(block)"),
        ("block.sync_paused", "sync_frame_step_pause"),
        ("block.sync_stepped", "sync_frame_step(block)"),
        ("block.sync_pause", "sync_pause(block)"),
        ("block.sync_view", "sync_view(block)"),
        ("block.sync_view_single", "sync_view_single(block)"),
        ("block.sync_rate", "sync_rate(block)"),
        ("block.time_change", "follow_clock(block)"),
        ("set_pause", "block.set_pause"),
        ("set_drag_ui", "block.set_drag_ui"),
        ("set_layout_drag", "block.set_layout_drag"),
        ("close_all_signal", "block.close_silently"),
    )

    on_settings = (
        ("playlist/seek_sync_mode", "apply_seek_sync_mode"),
        # what was synced till now is no view to go by
        ("playlist/view_sync", "forget_synced_view"),
        ("video_defaults/subtitle_encoding", "apply_subtitle_encoding"),
        (OVERLAY_SETTINGS, "apply_overlay_settings"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # the view the videos were last synced to, for one that loads after
        # to show as well; None with their views not synced
        self._ctx.synced_view = None
        self._view_leader_id: str | None = None
        self._ctx.overlay = OverlayRules.from_settings(Settings().get)
        # none shown, nor anything left of one, while the layout is edited
        self._ctx.is_overlay_suppressed = False
        self._ctx.is_drag_ui = False
        # a tile, or a line between cells, dragged
        self._is_layout_drag = False

        self._ctx.video_blocks = VideoBlocks()

        # the picture of every video switched off, the player in the tray
        self._ctx.is_video_decoding_stopped = False

        self._count_batch_depth = 0

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "do": self.cmd_all,
            "play_pause": self.cmd_all_play_pause,
            "play": self.cmd_all_play,
            "pause": self.cmd_all_pause,
            "ask_timecode": self.cmd_seek_timecode,
            "seek_step": self.cmd_seek_step,
            "ask_auto_reload_timer": self.cmd_set_auto_reload_timer,
            "ask_audio_delay": self.cmd_set_audio_delay,
            "ask_list_fail_wait": self.cmd_set_list_fail_wait,
            "ask_picture_time": self.cmd_set_picture_time,
            "ask_play_time": self.cmd_set_play_time,
            "ask_subtitle_delay": self.cmd_set_subtitle_delay,
            "set_seek_sync": self.choose_seek_sync_mode,
            "line_up_offsets": self.line_up_offsets,
            "clear_offsets": self.clear_offsets,
            "toggle_view_sync": self.toggle_view_sync,
            "toggle_pause_sync": self.toggle_pause_sync,
            "toggle_rate_sync": self.toggle_rate_sync,
            "reload": self.reload_videos,
            "toggle_mouse_click_off": self.toggle_mouse_click_off,
            "toggle_mouse_wheel_off": self.toggle_mouse_wheel_off,
            "set_overlay_show": self.choose_overlay_show,
            "toggle_overlay_off": partial(self._toggle_overlay_show, OverlayShow.NEVER),
            "toggle_overlay_hide_on_timeout": partial(
                self._toggle_overlay_show, OverlayShow.ALWAYS
            ),
            "toggle_overlay_border": self.toggle_show_overlay_border,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "get_seek_step_label": seek_step_label,
            "has_videos": lambda: bool(self._ctx.video_blocks),
            "any_is_initialized": self.is_any_videos_initialized,
            "any_is_playable": self.is_any_videos_playable,
            "any_is_stoppable": self.is_any_videos_stoppable,
            "any_is_playable_not_live": self.is_any_videos_playable_not_live,
            "any_is_seekable": self.is_any_videos_seekable,
            "any_is_local_file": self.is_any_videos_local_file,
            "any_is_navigable": self.is_any_videos_navigable,
            "any_is_live": self.is_any_videos_live,
            "any_is_still": self.is_any_videos_still,
            "any_is_picture": self.is_any_videos_picture,
            "any_has_audio": self.is_any_videos_have_audio,
            "can_all_have_audio_effect": self.is_all_audio_effect_possible,
            "any_has_subtitles": self.is_any_videos_have_subtitles,
            "any_has_video": self.is_any_videos_have_video,
            "any_has_chapters": self.is_any_videos_have_chapters,
            "any_has_bookmarks": self.is_any_videos_have_bookmarks,
            "all_have_param": self.is_all_videos_param_set_to,
            "is_seek_sync": self.is_seek_sync_mode_set_to,
            "can_line_up_offsets": self.is_line_up_possible,
            "has_offsets": self.has_offsets,
            "is_view_sync": self.is_view_sync,
            "is_pause_sync": self.is_pause_sync,
            "is_rate_sync": self.is_rate_sync,
            "is_mouse_click_off": self.is_mouse_click_off,
            "is_mouse_wheel_off": self.is_mouse_wheel_off,
            "is_overlay_show": lambda show: self._ctx.overlay.show == show,
            # the keymap's, from before Show overlay took their place
            "is_overlay_off": lambda: self._ctx.overlay.is_never,
            "is_overlay_hide_on_timeout": lambda: not self._ctx.overlay.is_always,
            "is_overlay_border": lambda: self._ctx.overlay.is_border,
        }

    def cmd_all(self, command: str, *args: object) -> None:
        if command in _ALL_SEEKS and self._seek_by_leader(command, *args):
            return

        self._to_each(command, *args)

        if command in _VIEW_COMMANDS:
            self._refresh_synced_view()

    def _to_each(self, command: str, *args: object) -> None:
        """The command to every video, in the order they were added. A dotted
        name, "chapters.next", reaches a part of each block, as it does of the
        active one's. One closed on the way is left out."""

        blocks = self._ctx.video_blocks
        for vb in list(blocks):
            if vb in blocks:
                attrgetter(command)(vb)(*args)

    def cmd_all_play_pause(self) -> None:
        is_at_least_one_unpaused = bool(self._ctx.video_blocks.unpaused)

        if is_at_least_one_unpaused:
            self.set_pause.emit(True)
        else:
            self.set_pause.emit(False)

    def cmd_all_play(self) -> None:
        self.set_pause.emit(False)

    def cmd_all_pause(self) -> None:
        self.set_pause.emit(True)

    def set_video_decoding_stopped(self, is_stopped: bool) -> None:
        """The pictures off while the player is in the tray, and back on."""

        self._ctx.is_video_decoding_stopped = is_stopped

        for vb in self._ctx.video_blocks:
            vb.set_video_decoding_stopped(is_stopped)

    def update_on_show(self, *_: object) -> None:
        """The window minimized, put in the tray or back: what's drawn goes by it."""

        for vb in self._ctx.video_blocks:
            if vb.has_driver:
                vb.video_driver.update_on_show()

    def cmd_seek_timecode(self) -> None:
        time_ms = self._ctx.dialogs.ask_timecode(self.parent())

        if time_ms is None:
            return

        if self._seek_by_leader("seek.to", time_ms):
            return

        self._to_each("seek.to", time_ms)

    def cmd_seek_step(self, slot: str, direction: int) -> None:
        """Every video by one of the playlist's seek steps; see
        SeekControl.by_step."""

        shift_ms = direction * seek_step_ms(slot)

        if self._seek_by_leader("seek.by", shift_ms):
            return

        self._to_each("seek.by", shift_ms)

    def _seek_by_leader(self, command: str, *args: object) -> bool:
        """A seek of them all, where seeks are synced by the time: the
        active one's (else the first that can lead), the others following
        to the same moment, each in its own file, held where it is out of
        it. Each sent its own way, they'd be out of step. Whether it was."""

        if self.seek_sync_mode() != SeekSyncMode.TIMECODE:
            return False

        leader = next(
            (
                vb
                for vb in (self._app.active_block.block, *self._ctx.video_blocks)
                if vb is not None and vb.is_video_initialized and vb.is_seekable
            ),
            None,
        )

        if leader is None:
            return False

        leader.manual_seek(command, *args)
        return True

    def cmd_set_auto_reload_timer(self) -> None:
        time_minutes = self._ctx.dialogs.ask_auto_reload(self.parent(), 0)

        if time_minutes is None:
            return

        self._to_each("stream.set_reload_timer", time_minutes)

    def cmd_set_audio_delay(self) -> None:
        # nothing to hear it against while it is being set, so this one is
        # typed rather than found by ear the way a single video's is
        delay_ms = SetAudioDelayDialog.get_delay_ms(parent=self.parent())

        if delay_ms is None:
            return

        self._to_each("audio.set_delay", delay_ms)

    def cmd_set_list_fail_wait(self) -> None:
        wait_sec = self._ctx.dialogs.ask_fail_wait(
            self.parent(), PlaylistSettings().get("video_defaults/list_fail_wait")
        )

        if wait_sec is None:
            return

        self._to_each("recovery.set_fail_wait", wait_sec)

    def cmd_set_picture_time(self) -> None:
        seconds = self._ctx.dialogs.ask_picture_time(
            self.parent(), PlaylistSettings().get("video_defaults/picture_time")
        )

        if seconds is None:
            return

        self._to_each("still.set_time", seconds)

    def cmd_set_play_time(self) -> None:
        seconds = self._ctx.dialogs.ask_play_time(
            self.parent(), PlaylistSettings().get("video_defaults/play_time")
        )

        if seconds is None:
            return

        self._to_each("rotation.set_time", seconds)

    def cmd_set_subtitle_delay(self) -> None:
        # nothing to see it against while it is being set, so this one is
        # typed rather than found by eye the way a single video's is
        delay_ms = SetSubtitleDelayDialog.get_delay_ms(parent=self.parent())

        if delay_ms is None:
            return

        self._to_each("subtitles.set_delay", delay_ms)

    def is_mouse_click_off(self) -> bool:
        return PlaylistSettings().get("playlist/disable_mouse_click_events")

    def toggle_mouse_click_off(self) -> None:
        PlaylistSettings().set(
            "playlist/disable_mouse_click_events", not self.is_mouse_click_off()
        )

    def is_mouse_wheel_off(self) -> bool:
        return PlaylistSettings().get("playlist/disable_mouse_wheel_events")

    def toggle_mouse_wheel_off(self) -> None:
        PlaylistSettings().set(
            "playlist/disable_mouse_wheel_events", not self.is_mouse_wheel_off()
        )

    def apply_overlay_settings(self) -> None:
        """The overlays as the playlist's settings have them now."""

        rules = OverlayRules.from_settings(PlaylistSettings().get)
        if rules == self._ctx.overlay:
            return

        self._ctx.overlay = rules
        for vb in self._ctx.video_blocks:
            vb.overlay_control.apply_rules()

    def choose_overlay_show(self, show: OverlayShow) -> None:
        PlaylistSettings().set("playlist/overlay_show", show)

    def _toggle_overlay_show(self, show: OverlayShow) -> None:
        """Show overlay set to it, or back to the pointer from it."""

        is_set = self._ctx.overlay.show is show
        self.choose_overlay_show(OverlayShow.POINTER if is_set else show)

    def toggle_show_overlay_border(self) -> None:
        PlaylistSettings().set(
            "playlist/show_overlay_border", not self._ctx.overlay.is_border
        )

    def set_overlays_suppressed(self, is_suppressed: bool) -> None:
        """No overlay, nor anything left of one, while the layout is
        edited; back as they are to be after."""

        self._ctx.is_overlay_suppressed = is_suppressed
        for vb in self._ctx.video_blocks:
            vb.overlay_control.settle()

    def cmd_set_drag_ui(self, is_drag_ui: bool) -> None:
        if self._ctx.is_drag_ui == is_drag_ui:
            return
        self._ctx.is_drag_ui = is_drag_ui
        self.set_drag_ui.emit(is_drag_ui)

    def cmd_set_layout_drag(self, is_layout_drag: bool) -> None:
        if self._is_layout_drag == is_layout_drag:
            return
        self._is_layout_drag = is_layout_drag
        self.set_layout_drag.emit(is_layout_drag)

    def seek_all_percent(self, percent: float) -> None:
        """Every video, once, to where one is: Sync Others, by percent."""

        self._to_each("seek.to_percent", percent)

    def seek_sync_percent(self, leader: VideoBlock, percent: float) -> None:
        """The others to where the leader went, by percent, where seeks are
        synced that way. Not the leader, already on its way there: a second
        seek of each move doubles what a quick drag asks of it, and VLC
        lands so much later that the two play on apart."""

        if self.seek_sync_mode() != SeekSyncMode.PERCENT:
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.seek.to_percent(percent)

    def seek_sync_timecode(self, leader: VideoBlock, timecode: int) -> None:
        """The others to where the leader went, by its time; see
        seek_sync_percent."""

        if self.seek_sync_mode() != SeekSyncMode.TIMECODE:
            return

        self.seek_others_timecode(leader, timecode)

    def seek_others_timecode(self, leader: VideoBlock, timecode: int) -> None:
        """The others to the moment the leader is at, by its time, each as
        far into its file as its offset says (see SyncControl). Not a live
        one's: its time is the stream's, nothing the files go by.

        Where seeks don't go by the time (Seek Others, once), to the same
        time: the offsets are of no use there, and not shown.
        """

        if not leader.is_seekable or not leader.is_video_initialized:
            return

        others = [vb for vb in self._ctx.video_blocks if vb is not leader]

        if self.seek_sync_mode() != SeekSyncMode.TIMECODE:
            for vb in others:
                vb.seek.to(timecode)
            return

        shared_ms = leader.sync.shared_time(timecode)

        # where it went is where the others are to be, caught up to it
        leader.sync.stop_catching_up()

        for vb in others:
            vb.sync.go_to(shared_ms)

    def seek_sync_mode(self) -> SeekSyncMode:
        return PlaylistSettings().get("playlist/seek_sync_mode")

    def is_seek_sync_mode_set_to(self, mode: SeekSyncMode) -> bool:
        return self.seek_sync_mode() == mode

    def choose_seek_sync_mode(self, mode: SeekSyncMode) -> None:
        PlaylistSettings().set("playlist/seek_sync_mode", mode)

    def apply_seek_sync_mode(self) -> None:
        mode = self.seek_sync_mode()

        # the offsets on the bars, there only where seeks go by the time;
        # nothing held out of a time no longer shared
        for vb in self._ctx.video_blocks:
            vb.sync.show_offset()
            if mode != SeekSyncMode.TIMECODE:
                vb.sync.let_go()

    def _lined_up(self) -> list[VideoBlock]:
        return [
            vb
            for vb in self._ctx.video_blocks
            if vb.is_video_initialized and vb.is_seekable
        ]

    def is_line_up_possible(self) -> bool:
        return len(self._lined_up()) > 1

    def line_up_offsets(self) -> None:
        """What each video shows now is the same moment: their offsets
        from where they are, the active one's kept (the first's, with none
        active), and seeks synced by the time from now on."""

        blocks = self._lined_up()
        if len(blocks) < 2:
            return

        active = self._app.active_block.block
        first = active if active is not None and active in blocks else blocks[0]
        shared_ms = first.sync.shared_time(first.seek.arriving_time)

        for vb in blocks:
            # where it is now, held there or not: in the shared time there,
            # playing again if the others it follows are
            vb.sync.take_offset(vb.seek.arriving_time - shared_ms, is_silent=False)
            vb.sync.let_go()

        if self.seek_sync_mode() != SeekSyncMode.TIMECODE:
            self.choose_seek_sync_mode(SeekSyncMode.TIMECODE)

    def has_offsets(self) -> bool:
        return any(vb.sync.offset for vb in self._ctx.video_blocks)

    def clear_offsets(self) -> None:
        """Seeks synced by the time to go to the same time in every video
        again, each one left where it is."""

        for vb in self._ctx.video_blocks:
            if vb.sync.offset:
                vb.sync.take_offset(0, is_silent=False)

    def is_view_sync(self) -> bool:
        """Whether the others show the part of their pictures one is zoomed
        or moved to."""

        return PlaylistSettings().get("playlist/view_sync")

    def toggle_view_sync(self) -> None:
        """From the next zoom or move on: switched on, the videos are left
        as they are until then."""

        PlaylistSettings().set("playlist/view_sync", not self.is_view_sync())

    def is_pause_sync(self) -> bool:
        return PlaylistSettings().get("playlist/pause_sync")

    def toggle_pause_sync(self) -> None:
        PlaylistSettings().set("playlist/pause_sync", not self.is_pause_sync())

    def is_rate_sync(self) -> bool:
        return PlaylistSettings().get("playlist/rate_sync")

    def toggle_rate_sync(self) -> None:
        PlaylistSettings().set("playlist/rate_sync", not self.is_rate_sync())

    def forget_synced_view(self) -> None:
        """Let a video that loads from now on show its own view, as it has
        it, until the next zoom or move is synced. Once a snapshot's views
        are put in place, say."""

        self._ctx.synced_view = None
        self._view_leader_id = None

    def sync_view(self, leader: VideoBlock, synced: SyncedView) -> None:
        """The others to show the part of their pictures the leader does,
        zoomed or moved by the viewer, where their views are synced."""

        if not self.is_view_sync():
            return

        self._ctx.synced_view = synced
        self._view_leader_id = leader.id

        self._follow_view(leader, synced)

    def sync_view_single(self, leader: VideoBlock, synced: SyncedView) -> None:
        """The others to show the part of their pictures the leader does,
        this once, synced or not."""

        if self.is_view_sync():
            self.sync_view(leader, synced)
            return

        self._follow_view(leader, synced)

    def _follow_view(self, leader: VideoBlock, synced: SyncedView) -> None:
        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.view.follow(synced)

    def _refresh_synced_view(self) -> None:
        """The view to sync to as the one it was taken from now has it, all
        of them zoomed or moved alike: else one that loads after would go
        back to the view before."""

        if self._ctx.synced_view is None or self._view_leader_id is None:
            return

        leader = self._ctx.video_blocks.by_id(self._view_leader_id)
        synced = leader.view.synced() if leader is not None else None

        if synced is not None:
            self._ctx.synced_view = synced

    def sync_pause(self, leader: VideoBlock, is_paused: bool) -> None:
        """The others to play or pause as the leader was by the viewer,
        where that is synced.

        Not those single mode keeps paused out of sight: they stay paused,
        to take up where they were once it is left.

        Played where seeks are synced by the time with offsets, the others
        go to its moment first: each was left where it was when opened.
        """

        # where it is going: a seek made while paused says nothing of
        # landing until it plays (VLC's)
        if not is_paused and self._is_lined_up_on_play():
            self.seek_others_timecode(leader, leader.seek.arriving_time)

        if not self.is_pause_sync():
            return

        for vb in self._ctx.video_blocks:
            if vb is leader or CellHold.SINGLE_MODE in vb.holds:
                continue

            vb.set_pause(is_paused)

    def _is_lined_up_on_play(self) -> bool:
        return self.seek_sync_mode() == SeekSyncMode.TIMECODE and self.has_offsets()

    def follow_clock(self, clock: VideoBlock, time_ms: int, _length: int) -> None:
        """A time one playing is at, for those held out of the shared time
        to go back into it by, and those just put into it to be caught up
        by (see SyncControl). Not one whose seek is still on its way: it
        says where it was until it lands; nor a live one, whose time is the
        stream's, nor a still, whose clock runs on (VLC's). Nor, to catch
        up by, one catching up itself, left out of step or looping a part of
        its own."""

        clock.sync.note_own_time(time_ms)

        if (
            self.seek_sync_mode() != SeekSyncMode.TIMECODE
            or not clock.is_seekable
            or clock.sync.is_held
            or clock.is_paused
            or clock.seek.is_on_its_way
        ):
            return

        is_caught_up_to = clock.sync.is_clock_to_catch_up_to and not clock.is_live

        for vb in self._ctx.video_blocks:
            if vb is clock:
                continue

            if vb.sync.is_held:
                vb.sync.follow_clock(clock, time_ms)
            elif is_caught_up_to:
                vb.sync.note_clock(clock, time_ms)

    def sync_frame_step_pause(self, is_paused: bool) -> None:
        """All paused for a step to another frame, where the others follow:
        their play and pause synced, or the seek that comes with the step. Not
        those Single Mode keeps paused out of sight, as in sync_pause."""

        if self.is_pause_sync() or self.seek_sync_mode() != SeekSyncMode.DISABLED:
            for vb in self._ctx.video_blocks:
                if CellHold.SINGLE_MODE not in vb.holds:
                    vb.set_pause(is_paused)

    def sync_frame_step(self, leader: VideoBlock) -> None:
        """The others to where the leader's step by its own frames landed, where
        seeks are synced. Not the leader, whom a seek by the time could take off
        the frame it stepped to: its frames come at no steady rate."""

        mode = self.seek_sync_mode()

        if mode == SeekSyncMode.TIMECODE:
            self.seek_others_timecode(leader, leader.time)
            return

        if mode != SeekSyncMode.PERCENT:
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.seek.to_percent(leader.position)

    def sync_rate(self, leader: VideoBlock, rate: float) -> None:
        """The others to play at the leader's speed, where that is synced."""

        if not self.is_rate_sync():
            return

        for vb in self._ctx.video_blocks:
            if vb is not leader:
                vb.follow_rate(rate)

    def apply_subtitle_encoding(self) -> None:
        """Give the videos already open the subtitle encoding, once changed.

        What a subtitle file is read as is settled when the input opens, so
        a video that is already playing has to be opened again to take a new
        one. Handing it a video that differs is enough -- set_video reopens
        on its own account once it does.
        """

        encoding = PlaylistSettings().get("video_defaults/subtitle_encoding")
        for vb in self._ctx.video_blocks:
            vb.subtitles.set_encoding(encoding)

    def is_any_videos_initialized(self) -> bool:
        return bool(self._ctx.video_blocks.initialized)

    def is_any_videos_playable(self) -> bool:
        return any(vb.is_playable for vb in self._ctx.video_blocks)

    def is_any_videos_stoppable(self) -> bool:
        return any(vb.is_stoppable for vb in self._ctx.video_blocks)

    def is_any_videos_playable_not_live(self) -> bool:
        return any(vb.is_playable and not vb.is_live for vb in self._ctx.video_blocks)

    def is_any_videos_seekable(self) -> bool:
        return any(vb.is_seekable for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_still(self) -> bool:
        return any(vb.is_still for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_live(self) -> bool:
        return any(vb.is_live for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_audio(self) -> bool:
        return any(vb.audio.tracks for vb in self._ctx.video_blocks.initialized)

    def is_all_audio_effect_possible(self, name: str) -> bool:
        """Greyed out where a video plays on an MPV without the effect's
        filters, by its name in AudioEffects. VLC has them all."""

        is_on_mpv = any(
            vb.video_driver.media_lib == MediaLib.MPV
            for vb in self._ctx.video_blocks.initialized
        )

        return not is_on_mpv or name not in unavailable_effects(abilities.known())

    def is_any_videos_picture(self) -> bool:
        return any(vb.is_picture for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_video(self) -> bool:
        return any(vb.video_tracks for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_subtitles(self) -> bool:
        return any(vb.subtitles.has_any for vb in self._ctx.video_blocks.initialized)

    def is_any_videos_have_chapters(self) -> bool:
        # a live stream never has any; see ChapterControl.update
        return any(vb.chapters.all for vb in self._ctx.video_blocks.initialized)

    def is_all_videos_param_set_to(self, param_name: str, param_value: object) -> bool:
        """Whether every video has it so, which ticks the choice for all.

        Every one, stopped and loading too: a choice for all is made for
        them as well. Neither choice is ticked while they differ.
        """

        params = [vb.video_params for vb in self._ctx.video_blocks if vb.has_video]

        # a part of one, as "audio_effects.levelling", by its dotted name
        value_of = attrgetter(param_name)
        return bool(params) and all(value_of(p) == param_value for p in params)

    def is_any_videos_have_bookmarks(self) -> bool:
        return any(
            vb.bookmarks and not vb.is_live for vb in self._ctx.video_blocks.initialized
        )

    def is_any_videos_local_file(self) -> bool:
        return any(vb.is_local_file and vb.is_playable for vb in self._ctx.video_blocks)

    def is_any_videos_navigable(self) -> bool:
        return any(
            vb.media_list is not None or (vb.is_local_file and vb.is_playable)
            for vb in self._ctx.video_blocks
        )

    def reload_videos(self) -> None:
        """Open every video again, in players started afresh.

        The cells stay on screen while their players let go, each saying it
        loads again, and new ones take their places once the players are
        started again. Closed first, the grid was shown empty, its empty cell
        and all, until the new ones came.
        """
        video_blocks = list(self._ctx.video_blocks)
        videos = self._ctx.video_blocks.videos
        places = [vb.geometry() for vb in video_blocks]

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
        with self._count_held():
            self._take_off_screen(video_blocks)
            self.forget_synced_view()

            # before the new ones come: closing one stops its list being read
            # for its video, theirs too
            for video_block in video_blocks:
                video_block.close_silently()

            # as big as they were: a stream picks its size by its cell's, and
            # one out of sight in Single Mode is not laid out till it's left
            added = [
                self._add_video_block(video, place, vb.holds)
                for video, place, vb in zip(videos, places, video_blocks, strict=True)
            ]

        self.playing_count_change()

        self.videos_reloaded.emit(dict(zip(video_blocks, added, strict=True)))

    @contextlib.contextmanager
    def _count_held(self) -> Generator[None]:
        """Nothing said of the videos' count meanwhile, nor of how many play."""

        self._count_batch_depth += 1
        try:
            yield
        finally:
            self._count_batch_depth -= 1

    @contextlib.contextmanager
    def batch(self) -> Generator[None]:
        self._count_batch_depth += 1
        try:
            yield
        finally:
            self._count_batch_depth -= 1
            if self._count_batch_depth == 0:
                self._emit_video_count()

    def _in_count_batch(self) -> bool:
        return self._count_batch_depth > 0

    def _emit_video_count(self) -> None:
        self.video_count_changed.emit(len(self._ctx.video_blocks))
        # one closed says nothing more itself
        self.playing_count_change()

    def add_videos(self, videos: Iterable[Video]) -> list[VideoBlock]:
        videos = list(videos)
        added = [self._add_video_block(v) for v in videos]
        if not self._in_count_batch():
            self._emit_video_count()
        return added

    def remove_videos(self, video_ids: Iterable[str]) -> None:
        leftover_set = set(video_ids)
        if not leftover_set:
            return
        removed = [vb for vb in self._ctx.video_blocks if vb.video_id in leftover_set]

        self._take_off_screen(removed)

        _start_cleanup(removed)
        for vb in removed:
            vb.close_silently()

    def close_single(self, _id: str) -> None:
        closing_block = there(
            self._ctx.video_blocks.by_id(_id), "The video is not open"
        )
        if closing_block.can_reopen:
            self._app.closed_videos.remember([closing_block])
        self._ctx.video_blocks.remove(closing_block)
        self.videos_removed.emit([closing_block])

        if not self._in_count_batch():
            self._emit_video_count()

    def close_all(self) -> None:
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

    def _take_off_screen(self, video_blocks: list[VideoBlock]) -> None:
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

    def playing_count_change(self) -> None:
        if self._in_count_batch():
            return

        playing_videos_count = len(self._ctx.video_blocks.unpaused)
        self.playings_videos_count_changed.emit(playing_videos_count)

    def _add_video_block(
        self,
        video: Video,
        place: QRect | None = None,
        holds: Iterable[CellHold] = (),
    ) -> VideoBlock:
        vb = VideoBlock(
            video_driver=self._app.video_driver.video_driver(),
            context=self._ctx,
            parent=self.parent(),
        )

        vb.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if place is not None:
            vb.setGeometry(place)

        connect_block(self, vb)

        # opened paused where it is held
        vb.hold(*holds)
        vb.set_video(video)

        self._ctx.video_blocks.append(vb)

        return vb
