import logging
import random
import secrets
from functools import partial
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Any, Never, cast

from pydantic_extra_types.color import Color
from PyQt6.QtCore import QEvent, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QCloseEvent,
    QCursor,
    QHideEvent,
    QMouseEvent,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
    QWheelEvent,
)
from PyQt6.QtWidgets import QStackedLayout, QWidget

from gridplayer.drivers.seek_landing import (
    SEEK_ARRIVAL_MS,
    SEEK_LANDING_MS,
    SeekLanding,
    arriving_time,
    is_loop_wrapped,
    seek_landing,
)
from gridplayer.exceptions import PlayerException
from gridplayer.models.audio_selection import AudioDisabled
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.media import DISABLED_TRACK, MediaInput, VideoTrack
from gridplayer.models.media_list import (
    ListItem,
    MediaList,
)
from gridplayer.models.seek_mark import SeekMark
from gridplayer.models.stream import Streams
from gridplayer.models.subtitle_style import STYLE_FIELDS, style_of
from gridplayer.models.video import (
    Video,
    VideoBlockMime,
    is_http_url,
)
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import (
    LIST_STEP_END_ACTIONS,
    MAX_RATE,
    MIN_RATE,
    OVERLAY_ACTIVITY_EVENT,
    OWN_ASPECT_RATIO,
    PLAYER_ID_LENGTH,
    SeekAim,
    SeekSyncMode,
    VideoCrop,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoEndAction,
    VideoInitialState,
    VideoTransform,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.canvas import take_canvas_color
from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.utils.gl_window_size import repaint_now
from gridplayer.utils.libvlc_options_parser import (
    get_vlc_options,
    is_deinterlace_reload_needed,
    is_reopen_needed,
)
from gridplayer.utils.pictures import is_qt_picture
from gridplayer.utils.qt import MILLISECONDS, qt_connect, topmost, translate
from gridplayer.utils.step_sizes import seek_step_ms
from gridplayer.utils.strm import is_strm_file
from gridplayer.utils.url_resolve.static import ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.cell_chrome import (
    chrome_color_on_cell,
    paint_idle_disc,
    paint_solid_outline,
)
from gridplayer.widgets.stacked_layout_floating import QStackedLayoutFloating
from gridplayer.widgets.video_block_guards import (
    only_initialized,
    only_seekable,
    only_with_video_tacks,
    while_loading,
)
from gridplayer.widgets.video_block_parts import VideoBlockParts
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_frame_picture import VideoFramePicture
from gridplayer.widgets.video_overlay import (
    OverlayBlock,
    OverlayBlockChild,
    OverlayBlockFloating,
    OverlayFakeInvisible,
    OverlayMode,
    is_layered_child_supported,
)
from gridplayer.widgets.video_status import (
    LoadStage,
    VideoStatus,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block_context import BlockContext


IN_PROGRESS_THRESHOLD_MS = 500

# the video's fields of its subtitle style
_STYLE_FIELDS = frozenset(STYLE_FIELDS.values())

# A seek sends the time backwards the same way the end of a pass does, and the
# player takes a few time updates to settle on the new position. Loop detection
# stays off for this long after one, so an update sent before the seek landed
# is not mistaken for the video wrapping around.
SEEK_SETTLE_MS = 500

# On VLC, a seek of the viewer's made while the one before is still landing
# waits for it, the newest taking the place of any waiting, as mpv does of
# itself: VLC makes every seek asked (VideoDriverBase.makes_every_seek). A
# drag shows more of where it goes, 17 pictures against 4 for one of 60
# moves, and on a machine short of CPU 6 seeks of 20 are made. One that never
# says it landed -- VLC says no time while paused -- is given up on after
# this long, playing or paused.
SEEK_HOLD_MAX_MS = 1000
SEEK_HOLD_PAUSED_MS = 300

# A time from before a seek, reported after it, can be a little short of
# where the video was taken to be: VLC says a paused frame's own time, 19740
# for one sent to 19750.
SEEK_FROM_SHORT_MS = 50

# The seek waited for counts as made once the time is about where it went: VLC
# says the old place's until it gets to it. Exact, it lands a frame or so
# short on a file, seconds short on a stream (SEEK_LANDING_MS).
SEEK_MADE_SHORT_MS = 1000

# what the viewer's seeks are for, by the command that makes them; any other is exact
_MANUAL_SEEK_AIMS = {
    "seek_percent": SeekAim.HAND,
    "seek_shift_percent": SeekAim.HAND,
    "seek_step": SeekAim.HAND,
    "seek_random": SeekAim.HAND,
    # a time typed in
    "seek": SeekAim.MARK,
}

_FRAME_STEP_COMMANDS = {"next_frame", "previous_frame"}

# VLC's adaptive demuxer turns a seek down while it is still restarting its
# streams for the one before -- "not seekable" in its own log, and nothing
# else to say so -- and plays on from where that one took it. Made again once
# the time shows up where the seek could never have landed, it takes.
SEEK_RETRIES = 2

# the end actions that take the video out of its cell: closed, or another
# file put in its place
LEAVING_END_ACTIONS = frozenset(
    {
        VideoEndAction.NEXT_FILE,
        VideoEndAction.PREVIOUS_FILE,
        VideoEndAction.SHUFFLE_FILE,
        VideoEndAction.CLOSE,
    }
)


def _needs_deinterlace_reload(
    block: "VideoBlock",
    params: Video,
    deinterlace: VideoDeinterlace,
    mode: VideoDeinterlaceMode,
) -> bool:
    return (
        is_deinterlace_reload_needed(params, deinterlace, mode)
        and block.video_driver.must_reload_for_automatic_deinterlace
    )


# When finished's choices for one that isn't live, and for one with other
# files to go on to: of its folder, or of its list, live or not
_ENDING_HERE = frozenset(
    {
        VideoEndAction.LOOP_FILE,
        VideoEndAction.PAUSE,
        VideoEndAction.STOP,
        VideoEndAction.CLOSE,
    }
)


def end_actions_for(block: "VideoBlock") -> frozenset[VideoEndAction]:
    """When finished's choices for a video, as the menu offers them: none
    for a live stream off a list, which never ends that way."""

    actions = frozenset() if block.is_live else _ENDING_HERE
    if block.is_navigable:
        actions |= LIST_STEP_END_ACTIONS
    return actions


class VideoBlock(QWidget, VideoBlockParts):
    load_video = pyqtSignal(MediaInput)

    about_to_close = pyqtSignal(str)

    sync_percent_single = pyqtSignal(float)
    sync_time_single = pyqtSignal(MILLISECONDS)
    sync_percent = pyqtSignal(float)
    sync_time = pyqtSignal(MILLISECONDS)
    # the others paused for a step to the next or the previous frame
    sync_paused = pyqtSignal(bool)
    # A step to the next or the previous frame by the player's own frames
    # landed, for the others to go where it did (see step_frame)
    sync_stepped = pyqtSignal()
    # what the viewer had this one do, for the others to follow where that
    # is synced: played or paused, zoomed or moved (a SyncedView), the speed
    sync_pause = pyqtSignal(bool)
    sync_view = pyqtSignal(object)
    sync_rate = pyqtSignal(float)
    # the view, for the others to follow this once
    sync_view_single = pyqtSignal(object)

    time_change = pyqtSignal(MILLISECONDS, MILLISECONDS)
    # a short video's time moved on between reports, for the bar only (see
    # ShortTimeControl)
    time_shown_change = pyqtSignal(MILLISECONDS, MILLISECONDS)
    # the volume as it plays, and the most it may be set to (1.0 for 100%)
    volume_change = pyqtSignal(float, float)
    label_change = pyqtSignal(str)
    # the cell is closing, for a window open on it to close with it
    closing = pyqtSignal()
    # which item of its list it plays, "3/12", empty for a cell with no list
    list_place_change = pyqtSignal(str)
    color_change = pyqtSignal(str)
    loop_start_change = pyqtSignal(float)
    loop_end_change = pyqtSignal(float)
    seek_marks_change = pyqtSignal(tuple)
    is_paused_change = pyqtSignal(bool)
    is_stopped_change = pyqtSignal(bool)
    is_muted_change = pyqtSignal(bool)
    info_change = pyqtSignal(str)
    # the offset beside the time, or "" for none; see SyncControl.show_offset
    sync_offset_note_change = pyqtSignal(str)
    # what a still picture shows of its time left, "" for nothing; None for
    # no still on show; and whether it has a time to pause (see StillControl)
    still_txt_change = pyqtSignal(object, bool)
    is_in_progress_change = pyqtSignal()
    is_active_change = pyqtSignal(bool)
    is_audio_present_change = pyqtSignal(bool)
    # picture_shape is known now, or changed
    picture_shape_change = pyqtSignal()

    # How wide the picture is for its height on screen, the last its video
    # said (see VideoFrameBase.picture_shape): kept through a reload, and
    # until the next video says, None before any has.
    picture_shape: float | None = None

    # stopped, in the colour picked for behind the videos (see
    # utils/canvas.py); what it says loading or failed is its
    # VideoStatus's, which is too
    is_on_canvas = True

    if TYPE_CHECKING:
        # a widget's is always a widget
        def parent(self) -> QWidget | None: ...

    def __init__(
        self,
        video_driver: "type[VideoFrameBase] | partial[VideoFrameBase]",
        context: "BlockContext",
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        take_canvas_color(self)

        self.log = logging.getLogger(self.__class__.__name__)

        # Internal
        self.video_driver_cls = video_driver
        self.id = secrets.token_hex(PLAYER_ID_LENGTH)
        self.ctx = context

        # Static Params
        self._video_params: Video | None = None

        # Runtime Params
        self._is_error = False
        self._is_active = False
        self._is_closing = False
        # once closing, whether Reopen Closed Video can open it again
        self.can_reopen = True
        self._drop_indicator = DropIndicator.NONE

        self._title: str | None = None
        self._color: str | None = None
        self._default_title: str | None = None
        self.is_live = False
        self.streams = Streams()

        self._is_state_change_in_progress = False
        # a play or pause asked for while another was on its way: the last
        # one, sent once that one has landed (None for none)
        self._wanted_pause: bool | None = None
        # the play or pause sent and not yet reported, a load to play
        # among them (None for none)
        self._pause_on_its_way: bool | None = None
        # that one sent again, the player having said otherwise first
        self._is_pause_asked_again = False

        # last time update seen, to tell a finished pass from a running one
        self._last_time: int | None = None

        # how long the site a URL resolved on says the video is, to know its
        # chapters and SponsorBlock's segments by; and the ID SponsorBlock
        # knows a YouTube video by
        self._site_length_ms = 0
        self._youtube_id: str | None = None

        # what is played: the link in a .strm file the cell is on, read
        # each time it loads; else the file or link itself. None until
        # the load knows
        self._played_uri: Path | str | None = None

        # what the seek bar was last told to mark
        self._seek_marks: tuple[SeekMark, ...] = ()

        # the picture switched off while the player is in the tray, to be
        # switched back on as it comes back; see set_video_decoding_stopped
        self._is_video_stopped_in_tray = False

        # shared with other cells, the bookmarks may change in any of them
        self.ctx.bookmarks.changed.connect(self.update_seek_marks)

        # Components
        # a tile, or a line between cells, dragged; the overlay hidden
        # for it, to be shown again after
        self._is_layout_drag = False
        # the picture the video was opened with: one changed while it loads
        # is sent once it's up (load_video_finish)
        self._picture_opened_with: VideoPicture | None = None
        self._transform_opened_with: VideoTransform | None = None
        self._is_overlay_held_back = False
        self.overlay_hide_timer = QTimer(self)
        self.overlay_hide_timer.setSingleShot(True)
        self.overlay_hide_timer.timeout.connect(self._overlay_timed_out)

        self._in_progress_timer = QTimer(self)
        self._in_progress_timer.setSingleShot(True)
        self._in_progress_timer.setInterval(IN_PROGRESS_THRESHOLD_MS)
        self._in_progress_timer.timeout.connect(self.is_in_progress_change)

        self._seek_settle_timer = QTimer(self)
        self._seek_settle_timer.setSingleShot(True)
        self._seek_settle_timer.setInterval(SEEK_SETTLE_MS)

        # running while the last seek made has yet to land; a seek of the
        # viewer's made meanwhile waits, see SEEK_HOLD_MAX_MS
        self._seek_hold_timer = QTimer(self)
        self._seek_hold_timer.setSingleShot(True)
        self._seek_hold_timer.timeout.connect(self._make_held_seek)
        self._held_seek: tuple[int, bool, SeekAim] | None = None
        # where the last seek made went, and where the player said it was as
        # it was made, for telling when it is made
        self._seek_made_ms: int | None = None
        self._seek_from_ms: int | None = None
        self._reported_ms: int | None = None
        self._is_stepping = False

        # where the last seek was aimed, until the video is seen to get there;
        # the first time reported short of it; whether a time of its own has
        # been reported; and how many more times it may be made again. See
        # _follow_seek
        self._seek_target: int | None = None
        self._seek_landed_at: int | None = None
        self._is_seek_heard = False
        self._seek_retries = 0

        # the seek before the last, when the last was made before it landed
        self._seek_behind: int | None = None

        # a step by the player's own frames on its way, for the others to
        # follow once it lands
        self._is_step_sync_due = False

        self._video_driver: VideoFrameBase | None = None

        # before the resolver, which is wired to them as it is made
        self._parts = self._make_parts()

        self.url_resolver = self.init_url_resolver()

        # the item playing has played since it was put in the cell: a
        # reload may yet bring it back, whatever it failed with
        self.has_item_played = False

        self.ctx.lists.waiting_progress.connect(self.status.on_waiting_progress)

        self.overlay = self.init_overlay()

        self.ui_setup()

        self.video_status.show()
        self.overlay.hide()

        # its overlay kept up for what stays of it alone, its controls out
        # of sight: see put_overlay_away
        self._is_overlay_trace = False

    @property
    def has_video(self) -> bool:
        """Given a video to play, playing or not; without one, asking for its
        `video_params` is an error."""

        return self._video_params is not None

    @property
    def video_params(self) -> Video:
        if self._video_params is None:
            raise RuntimeError("The cell has no video yet")

        return self._video_params

    @video_params.setter
    def video_params(self, video_params: Video | None) -> None:
        self._video_params = video_params

    @property
    def has_driver(self) -> bool:
        """Its video opened, or on its way to: there is something that plays
        it; without, asking for its `video_driver` is an error."""

        return self._video_driver is not None

    @property
    def video_driver(self) -> VideoFrameBase:
        if self._video_driver is None:
            raise RuntimeError("The cell has no video opened")

        return self._video_driver

    @video_driver.setter
    def video_driver(self, video_driver: VideoFrameBase | None) -> None:
        self._video_driver = video_driver

    @property
    def driver_class(self) -> type[VideoFrameBase]:
        """What it plays with, there being a driver at the moment or not."""

        cls = self.video_driver_cls

        if isinstance(cls, partial):
            # what a partial keeps is any callable to its types: here, the class
            return cast("type[VideoFrameBase]", cls.func)

        return cls

    def has_native_surface(self) -> bool:
        """Its video is drawn by the player into a window of its own (VLC's
        Hardware, MPV's Direct)."""

        return bool(getattr(self.driver_class, "is_native_surface", False))

    def _is_picture_wanted(self) -> bool:
        """Whether what is to be opened is shown by Qt, not by the player: a
        picture of a kind Qt reads (see utils/pictures.py)."""

        return self.has_video and is_qt_picture(self.video_params.uri)

    @property
    def is_picture(self) -> bool:
        """Showing a picture drawn by Qt, with no player behind it."""

        return isinstance(self._video_driver, VideoFramePicture)

    @property
    def is_still(self) -> bool:
        """Showing a still picture, whatever draws it: no time to it,
        nothing to seek in (see StillControl)."""

        if not self.is_video_initialized:
            return False

        media = self.video_driver.media
        return media is not None and media.is_still

    @property
    def is_seekable(self) -> bool:
        """Nothing says there is no seeking in it: not live, not a still.
        One still loading is neither, as far as it says."""

        return not self.is_live and not self.is_still

    def init_video_driver(self) -> VideoFrameBase:
        vlc_options = get_vlc_options(self.video_params)
        self.log.debug(f"vlc_options: {vlc_options}")

        frame_class = (
            VideoFramePicture if self._is_picture_wanted() else self.video_driver_cls
        )
        video_driver = frame_class(vlc_options=vlc_options, parent=self)

        qt_connect(
            (video_driver.video_ready, self.load_video_finish),
            (video_driver.picture_shown, self._picture_shown),
            (video_driver.view_followed, self.view.take_followed),
            (video_driver.picture_shape_changed, self._picture_shape_changed),
            (video_driver.tracks_changed, self.audio.tracks_changed),
            (video_driver.tracks_changed, self.subtitles.tracks_changed),
            (video_driver.chapters_changed, self.chapters.update),
            (video_driver.time_changed, self.time_changed),
            (video_driver.frame_stepped, self._frame_stepped),
            (video_driver.playback_status_changed, self.playback_status_changed),
            (video_driver.error, self.video_driver_error),
            (video_driver.crash, self.crash),
            (video_driver.update_status, self.status.on_driver_status),
            # Left connected when the driver is let go: a frame asked for
            # before a reload is still the one that was wanted, and a PNG
            # nobody receives would be left behind in the temp folder.
            (video_driver.screenshot_taken, self.screenshot.taken),
            (self.load_video, video_driver.load_video),
        )

        return video_driver

    def ensure_video_driver(self) -> VideoFrameBase:
        # a picture's frame is not a video's, nor the other way round
        if self.has_driver and (self.is_picture != self._is_picture_wanted()):
            self._destroy_video_driver()

        if self.has_driver:
            return self.video_driver

        self.video_driver = self.init_video_driver()
        overlay_index = self.layout_main.indexOf(self.overlay)
        if overlay_index < 0:
            self.layout_main.addWidget(self.video_driver)
        else:
            self.layout_main.insertWidget(overlay_index, self.video_driver)

        # the frame's native window is made after the overlay's, and a child
        # overlay only shows over the video stacked above it
        if isinstance(self.overlay, OverlayBlockChild):
            self.overlay.raise_()

        self.hide_video_driver()
        return self.video_driver

    def hide_video_driver(self) -> None:
        if not self.has_driver:
            return

        if self.video_driver.is_shown_while_loading:
            return

        self.video_driver.hide()

    def _destroy_video_driver(self) -> None:
        self._is_state_change_in_progress = False
        self._wanted_pause = None
        self._pause_on_its_way = None
        self._in_progress_timer.stop()

        # before it is let go, which paints the cell without it
        for part in self._parts:
            part.player_gone()

        # a seek made on it has nothing left to land on
        self._seek_target = None
        self._seek_behind = None
        self._held_seek = None
        self._seek_hold_timer.stop()
        self._reported_ms = None
        self._is_step_sync_due = False

        self._release_video_driver()

        # nothing to mark, once every part has let go; the bookmarks are only
        # marked where there is a length to mark them on
        self.update_seek_marks()

    def _release_video_driver(self) -> None:
        if not self.has_driver:
            return

        self.status.is_kept_for_picture = False

        self.load_video.disconnect()
        self.video_driver.video_ready.disconnect()
        self.video_driver.picture_shown.disconnect()
        self.video_driver.view_followed.disconnect()
        self.video_driver.picture_shape_changed.disconnect()
        self.video_driver.time_changed.disconnect()
        self.video_driver.frame_stepped.disconnect()
        self.video_driver.playback_status_changed.disconnect()
        self.video_driver.error.disconnect()
        self.video_driver.crash.disconnect()
        self.video_driver.update_status.disconnect()

        old_driver = self.video_driver
        self.video_driver = None
        self.layout_main.removeWidget(old_driver)
        old_driver.hide()

        # painted without it before its player is waited on: a hardware
        # video's window, gone, shows what was painted under it before its
        # picture came, the loading status, until the cell is painted again
        if self.isVisible():
            repaint_now(self)

        old_driver.cleanup()
        old_driver.deleteLater()

    def init_url_resolver(self) -> VideoURLResolver:
        url_resolver = VideoURLResolver(parent=self)
        url_resolver.error.connect(self.network_error)
        url_resolver.link_read.connect(self._link_read)
        url_resolver.unplayable.connect(self.error)
        url_resolver.url_resolved.connect(self.set_video_url)
        url_resolver.list_resolved.connect(self.navigation.link_was_a_list)
        url_resolver.resolving.connect(self.status.on_resolving)
        url_resolver.reading.connect(self.status.on_link_list_reading)
        url_resolver.failed.connect(self.status.resolve_failed)

        return url_resolver

    def reset_url_resolver(self) -> None:
        self.url_resolver.error.disconnect()
        self.url_resolver.url_resolved.disconnect()
        self.url_resolver.list_resolved.disconnect()
        self.url_resolver.link_read.disconnect()
        self.url_resolver.unplayable.disconnect()

        self.url_resolver.cleanup()

        self.url_resolver = self.init_url_resolver()

    def reset(self, is_link_kept: bool = False) -> None:
        """Ready the cell for a load begun afresh, its old player let go.

        is_link_kept: the link already resolved, its stream opened again.
        """

        self._is_error = False

        # shown while the old player is let go: where the load to come
        # starts, not how far the one before it got; a list read for it
        # is where it started already
        if self.status.load_stage is not LoadStage.LIST:
            if is_link_kept:
                self.status.show_opening()
            else:
                self.status.show_load_start()

        self.status.show("processing")

        self._destroy_video_driver()
        self.reset_url_resolver()

    def init_overlay(self) -> OverlayBlock:
        if not self.has_native_surface():
            overlay = OverlayBlock(self)
        elif is_layered_child_supported():
            overlay = OverlayBlockChild(self)
        elif Settings().get("internal/fake_overlay_invisibility"):
            overlay = OverlayFakeInvisible(self)
        else:
            overlay = OverlayBlockFloating(self)

        if isinstance(overlay, OverlayBlockFloating):
            self.installEventFilter(overlay)

        # nothing played yet: no marks or line for a video not there
        overlay.set_mode(OverlayMode.LOADING)
        overlay.apply_rules(self.ctx.overlay)

        qt_connect(
            (overlay.set_vid_pos, partial(self.manual_seek, "seek_percent")),
            (overlay.set_volume, self.audio.set_volume),
            (overlay.exit_clicked, self.close),
            (overlay.controls_pressed, self.hover.pressed),
            (overlay.play_pause_clicked, self.play_pause),
            (overlay.mute_unmute_clicked, self.audio.mute_unmute),
            (overlay.bookmark_clicked, self.bookmarker.jump_to_marker),
            (overlay.bookmark_menu_requested, self.bookmarker.show_marker_menu),
            (overlay.list_place_clicked, self.navigation.show_list_window),
            (overlay.cell_bigger_clicked, partial(self.cell_size.step, "bigger")),
            (overlay.cell_smaller_clicked, partial(self.cell_size.step, "smaller")),
            (overlay.cell_size_clicked, self.cell_size.pick),
            (overlay.fill_space_clicked, self.cell_size.fill_tile),
            (overlay.fit_video_clicked, self.cell_size.fit_tile),
            (overlay.lock_tile_clicked, self.cell_size.lock_tile),
            (overlay.parameters_clicked, self.open_parameters),
            (overlay.previous_file_clicked, self.navigation.previous),
            (overlay.next_file_clicked, self.navigation.next),
            (overlay.stop_clicked, self.stop_playback),
            (overlay.retry_clicked, self.reload),
            (overlay.next_clicked, self.recovery.skip_now),
            (overlay.details_clicked, self.status.show_error_details),
            (self.time_change, overlay.set_position),
            (self.time_shown_change, overlay.set_position),
            (self.volume_change, overlay.set_volume_position),
            (self.label_change, overlay.set_label),
            (self.list_place_change, overlay.set_list_place),
            (self.color_change, overlay.set_color),
            (self.loop_start_change, overlay.set_loop_start),
            (self.loop_end_change, overlay.set_loop_end),
            (self.seek_marks_change, overlay.set_seek_marks),
            (self.is_paused_change, overlay.set_is_paused),
            # what it shows is the cell's to say, stopped or not
            (self.is_stopped_change, self.status.sync_overlay_mode),
            (self.is_in_progress_change, overlay.set_is_in_progress),
            (self.is_muted_change, overlay.set_is_muted),
            (self.info_change, overlay.set_info_label),
            (self.sync_offset_note_change, overlay.set_offset_tag),
            (self.still_txt_change, overlay.set_still_txt),
            (self.is_active_change, overlay.set_is_active),
            (overlay.trace_changed, self.keep_overlay_marks),
            (self.is_audio_present_change, overlay.set_volume_button_visible),
        )

        return overlay

    def ui_setup(self) -> None:
        self.setMouseTracking(True)

        if isinstance(self.overlay, OverlayBlockFloating):
            self.layout_main = QStackedLayoutFloating(self)
        else:
            self.layout_main = QStackedLayout(self)

        self.layout_main.setSpacing(0)
        self.layout_main.setContentsMargins(0, 0, 0, 0)
        self.layout_main.setStackingMode(QStackedLayout.StackingMode.StackAll)

        self.video_status = VideoStatus(parent=self, is_framed=True)
        self.video_status.setMouseTracking(True)
        self.video_status.setWindowFlags(Qt.WindowType.WindowTransparentForInput)
        # the overlay as over a video while it held what was shown
        self.video_status.hold_ended.connect(self.status.sync_overlay_mode)
        self.video_status.hold_is_slow.connect(self.overlay.set_held_is_slow)

        self.layout_main.addWidget(self.video_status)
        self.layout_main.addWidget(self.overlay)

        if type(self.overlay) is OverlayBlock:
            self.overlay.raise_()

    def crash(self, traceback_txt: str) -> Never:
        raise PlayerException(traceback_txt)

    def cleanup_start(self) -> None:
        """Ask the video driver to release itself, without waiting for it.

        Closing a grid goes through here first so every pane starts releasing
        at once; the waiting happens later, in cleanup().
        """
        if self.has_driver:
            self.video_driver.cleanup_start()

    def cleanup(self) -> None:
        self.overlay_hide_timer.stop()
        self._in_progress_timer.stop()

        for part in self._parts:
            part.cleaning_up()

        self.log.debug(f"{self.id}: cleaning up resolver")
        self.url_resolver.cleanup()

        self.log.debug(f"{self.id}: cleaning up driver ")
        self._destroy_video_driver()

        self.log.debug(f"{self.id}: cleaning up done")

    def video_driver_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None:
        # marked for translation where the player process says it, which
        # has no translator of its own
        message = translate("Video Error", error)

        self.status.last_error = self.status.player_error(message, vlc_lines)
        self.status.set_text(message)

        if not self.is_playing_file:
            return self.network_error()

        return self.error()

    def error(self) -> None:
        self._is_error = True
        self._is_state_change_in_progress = False
        self._wanted_pause = None
        self._pause_on_its_way = None
        self.status.show("error")
        self.cleanup()
        self.recovery.schedule_skip()
        self.status.show_error_card()

    def network_error(self) -> None:
        if not self.recovery.is_reload_futile and self.recovery.schedule_retry():
            return

        tries = self.recovery.retries
        self.recovery.drop_retries()

        self._is_error = True
        self._is_state_change_in_progress = False
        self._wanted_pause = None
        self._pause_on_its_way = None
        self.status.show("network-error")
        self.cleanup()
        self.recovery.schedule_skip()
        self.status.show_error_card(tries)

    @while_loading
    def reload(self) -> None:
        self.recovery.stop_retry_countdown()
        self.stream.stop_adapting()

        self.is_live = False
        self.overlay.set_is_live(False)
        self._is_error = False
        self.streams = Streams()
        self.forget_title()

        self.reset()

        video_params = self.video_params
        self.video_params = None

        self.set_video(video_params)

    def show_reloading(self) -> None:
        """Say it loads again, over the video, as a cell opening it afresh
        does at first, its player about to be let go for all of them to be
        opened again (VideoBlocksManager.reload_videos)."""

        if not self.has_driver:
            return

        self._is_error = False
        self.status.show_load_start()
        self.status.show("processing")

    def release_player(self) -> None:
        """Let its player go, waiting until it has."""

        self._destroy_video_driver()

    def close_silently(self) -> None:
        self.close(notify=False)

    def open_parameters(self) -> None:
        """The Video Parameters window, for this video: turned to it, if it
        is open for others."""

        self.ctx.commands.open_video_parameters_for(self.video_id)

    @while_loading
    def close(self, notify: bool = True, can_reopen: bool = True) -> bool:
        """Closed, and with notify, the player told: for Reopen Closed Video
        to open it again, unless it cannot be (see ClosedVideosManager)."""

        if self._is_closing:
            return True

        self._is_closing = True
        self.can_reopen = can_reopen

        for part in self._parts:
            part.closing()

        self.closing.emit()

        # what the cell looked like, for the bookmarks it leaves behind, if
        # each cell keeps its own, to be told apart by; and the list it
        # waited for no longer read for it
        if self.has_video:
            self.ctx.lists.stop_waiting(self.video_params.id)
            self.ctx.bookmarks.remember_cell(
                self.video_params.id,
                self.title or self.video_params.uri_name,
                self.video_params.color.as_hex(),
            )

        self.log.debug(f"Closing video block {self.id}")

        if notify:
            self.about_to_close.emit(self.id)

        # off screen, and the window painted without it, before its player is
        # waited on (closeEvent): a hardware video's cell, once its player
        # lets go, shows what was painted there before its picture came, the
        # loading status, until the window is painted again
        if self.isVisible():
            self.hide()

            window_part = self.parentWidget()
            if window_part is not None:
                repaint_now(window_part)

        return super().close()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.cleanup()
        event.accept()

    def wheelEvent(self, event: QWheelEvent) -> None:
        if PlaylistSettings().get("playlist/disable_mouse_wheel_events"):
            event.ignore()
            return

        if self._dispatch_mouse_action(event):
            # Accept so the event does not bubble to Player and re-trigger
            # the same mouse shortcut (e.g. open Settings twice).
            event.accept()
            return

        event.ignore()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if Settings().get("internal/fake_overlay_invisibility"):
            self.window().raise_()

        self.hover.pressed()

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        # from the cell itself, a stopped one with no player too, and passed
        # on by an overlay that is a window of its own
        self.hover.pointer_moved()
        event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if PlaylistSettings().get("playlist/disable_mouse_click_events"):
            event.ignore()
            return

        if self._dispatch_mouse_action(event):
            event.accept()
            return

        event.ignore()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if PlaylistSettings().get("playlist/disable_mouse_click_events"):
            event.ignore()
            return

        if self._dispatch_mouse_action(event):
            event.accept()
            return

        event.ignore()

    def _dispatch_mouse_action(self, event: QMouseEvent | QWheelEvent) -> bool:
        return self.ctx.actions_manager.handle_mouse_event(event)

    def sync_overlay_chrome(self) -> None:
        """The overlay's controls in sight, but while something else is
        shown on it alone: a drag, a selection to zoom to, what stays of it."""

        is_busy = self.ctx.is_drag_ui or self.view.is_zoom_ui()

        self.overlay.set_is_chrome_visible(not is_busy and not self._is_overlay_trace)
        self.overlay.set_is_trace(not is_busy and self._is_overlay_trace)

    def _set_overlay_trace(self, is_trace: bool) -> None:
        if is_trace != self._is_overlay_trace:
            self._is_overlay_trace = is_trace
            self.sync_overlay_chrome()

    def put_overlay_away(self) -> None:
        """The overlay hidden, or kept up with what stays of it alone: the
        line, the marks, the active cell's border (OverlayBlock.has_trace),
        and the cell's own marks (video_block_marks.py)."""

        self.overlay.stop_fade()

        is_kept = (
            (self.marks.is_kept or self.overlay.has_trace())
            and self.isVisible()
            and not self.ctx.is_drag_ui
            and not self.ctx.is_overlay_suppressed
            and not self._is_layout_drag
        )

        if not is_kept:
            self.overlay.hide()
            return

        self.overlay_hide_timer.stop()
        self._set_overlay_trace(True)
        self.overlay.show()

    def keep_overlay_marks(self) -> None:
        """The marks changed: the overlay up for them, or put away with
        none left. One with its controls shown has them already. Left as it
        is during a drag: hiding the window that got the press ends it, and
        the drag's end puts it away (set_layout_drag, set_drag_ui)."""

        if self.is_overlay_up:
            return

        if self._is_layout_drag or self.ctx.is_drag_ui:
            return

        self.put_overlay_away()

    def hideEvent(self, event: QHideEvent) -> None:
        # The overlay of a hardware video is a window of its own, floating
        # or a child one, so hiding this cell does not hide it as far as Qt
        # knows. Always unmap it here — hide_overlay() is chrome-timeout
        # policy and is a no-op when overlays stay visible.
        self.overlay_hide_timer.stop()
        self.hover.stop()
        self.overlay.stop_fade()
        self.overlay.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        self._paint_stopped_chrome()

    def _paint_stopped_chrome(self) -> None:
        if not self.is_stopped:
            return
        paint_solid_outline(self, is_active=self.is_active_shown)
        if self._drop_indicator == DropIndicator.NONE:
            paint_idle_disc(self)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.stream.schedule_adapt()

    def showEvent(self, event: QShowEvent) -> None:
        if self.ctx.overlay.is_always:
            self.show_overlay()
            return

        # out of sight meanwhile, in Single Mode: its marks back
        self.marks.sync()

    def customEvent(self, event: QEvent) -> None:
        if event.type() == OVERLAY_ACTIVITY_EVENT:
            self.hover.pointer_moved()

    @only_initialized
    @only_seekable
    def manual_seek(self, command: str, *args: Any) -> None:
        seek = attrgetter(command)(self)
        aim = _MANUAL_SEEK_AIMS.get(command)

        # a step still on its way is left behind
        self._is_step_sync_due = False

        # the others go exactly where this one is said to be, so it has to be there
        if aim is not None and self.sync.seek_mode() == SeekSyncMode.DISABLED:
            is_done = seek(*args, aim=aim)
        else:
            is_done = seek(*args)

        # one that went nowhere leaves the others nothing to follow, and
        # one held where it was
        if is_done is False:
            return

        # sought by the viewer, it is where the others go; a frame step
        # leaves it paused, as it pauses the others: not played on the way
        if command in _FRAME_STEP_COMMANDS:
            self.sync.drop()
        else:
            self.sync.let_go()

        # a seek past the end is the end arriving early, and the end action
        # may have taken the player away with it -- stopped, closed, or left
        # loading the next file, with no position to report either way
        if not self.is_video_initialized:
            return

        if command in _FRAME_STEP_COMMANDS:
            if self.video_tracks:
                self.sync_paused.emit(True)

            # a step by the player's own frames, which lands who knows where
            if is_done:
                self._is_step_sync_due = self.sync.seek_mode() != SeekSyncMode.DISABLED
                return

        self.sync_percent.emit(self.position)
        self.sync_time.emit(int(self.video_driver.length * self.position))

    @only_initialized
    @only_seekable
    def sync_others_percent(self) -> None:
        self.sync_percent_single.emit(self.position)

    @only_initialized
    @only_seekable
    def sync_others_time(self) -> None:
        self.sync_time_single.emit(int(self.video_driver.length * self.position))

    @only_initialized
    @only_seekable
    def seek_timecode(self) -> None:
        time_ms = self.ctx.dialogs.ask_timecode(self.parent())

        if time_ms is None:
            return

        self.manual_seek("seek", time_ms)

    def is_under_cursor(self) -> bool:
        return self.rect().contains(self.mapFromGlobal(QCursor.pos()))

    def is_pointed_at(self) -> bool:
        """The pointer on it, and not on a tile in front of it there, where
        Free Tiles has one over another (see get_video_block_at)."""

        if not self.is_under_cursor():
            return False

        parent = self.parentWidget()
        if parent is None:
            return True

        pointer = QCursor.pos()
        under = [
            block
            for block in parent.children()
            if isinstance(block, VideoBlock)
            and block.isVisible()
            and block.rect().contains(block.mapFromGlobal(pointer))
        ]
        return topmost(under) is self

    @property
    def is_active(self) -> bool:
        return self._is_active

    @is_active.setter
    def is_active(self, is_active: bool) -> None:
        self._is_active = is_active

        self._update_chrome()

        if is_active and not self.ctx.overlay.is_border:
            return

        self.is_active_change.emit(is_active)

    def refresh_overlay_border(self) -> None:
        self.is_active_change.emit(self.is_active_shown)
        self._update_chrome()

    @property
    def is_active_shown(self) -> bool:
        """Whether the cell is marked as the active one: by the overlay's
        border over a video, by the frame over a cell with no picture."""

        return self._is_active and self.ctx.overlay.is_border

    def _update_chrome(self) -> None:
        """The frame painted again, of a cell with no picture."""

        if self.is_stopped:
            self.update()

        self.video_status.set_is_active(self.is_active_shown)

    @property
    def drag_data(self) -> VideoBlockMime:
        """What a cell dragged says of itself; the list it plays from goes
        apart from it, see files.cell_mime_data."""

        return VideoBlockMime(
            id=self.id,
            video=self.video_params,
            bookmarks=list(self.bookmarks),
        )

    @property
    def size_tuple(self) -> tuple[int, int]:
        return self.size().width(), self.size().height()

    @property
    def is_video_initialized(self) -> bool:
        if not self.has_driver:
            return False

        return self.video_driver.is_video_initialized

    @property
    def is_local_file(self) -> bool:
        return isinstance(self.video_params.uri, Path)

    @property
    def played_uri(self) -> Path | str:
        """The file or link played: for a .strm file, the link in it, once
        read for the load."""

        if self._played_uri is not None:
            return self._played_uri

        return self.video_params.uri

    @property
    def is_playing_file(self) -> bool:
        """Whether what is played is a file, not a link: one a .strm file
        links to is a link, and one not read yet may be: a share out of
        reach is tried again, as a link down is."""

        if self._played_uri is None and is_strm_file(self.video_params.uri):
            return False

        return isinstance(self.played_uri, Path)

    @property
    def is_resolved_first(self) -> bool:
        """Whether a load begins with resolving: a link, and a .strm file
        read for the link in it."""

        uri = self.video_params.uri

        return is_http_url(uri) or is_strm_file(uri)

    @property
    def media_list(self) -> MediaList | None:
        """The list the cell plays from, None where it has none."""

        if not self.has_video:
            return None

        return self.ctx.lists.get(self.video_params.list_id)

    @property
    def list_item(self) -> ListItem | None:
        """The item of its list the video playing is, None where it is not
        on it, or there is no list."""

        media_list = self.media_list
        place = self.navigation.place()

        if media_list is None or place is None or not place.is_found:
            return None

        return media_list.items[place.index]

    @property
    def is_error(self) -> bool:
        """Failed, and showing why, rather than playing or loading."""

        return self._is_error

    @property
    def is_closing(self) -> bool:
        return self._is_closing

    @property
    def is_state_change_in_progress(self) -> bool:
        """Told to play or pause, its player yet to say it does."""

        return self._is_state_change_in_progress

    def forget_failure(self) -> None:
        """Neither failed nor busy any more: to be loaded again shortly."""

        self._is_error = False
        self._is_state_change_in_progress = False

    @property
    def list_aspect_ratio(self) -> str:
        """The aspect ratio a channel list says to show the item playing in,
        shown where none is picked; empty for none."""

        item = self.list_item
        shape = None if item is None else item.shape

        return "" if shape is None else shape.aspect_ratio or ""

    @property
    def list_crop_ratio(self) -> str:
        """The shape a channel list says to cut the item playing to, cut so
        where it is cut to no shape picked and by no margins; empty for
        none."""

        item = self.list_item
        shape = None if item is None else item.shape

        return "" if shape is None else shape.crop_ratio or ""

    @property
    def shown_aspect_ratio(self) -> str:
        """The aspect ratio the video is shown in: the one picked, or its
        list's; empty for its own."""

        picked = self.video_params.aspect_ratio

        if picked == OWN_ASPECT_RATIO:
            return ""

        return picked or self.list_aspect_ratio

    @property
    def item_headers(self) -> dict[str, str]:
        """What a channel list says to fetch the item playing with."""

        item = self.list_item
        headers = self.video_params.http_headers if item is None else item.http_headers

        return {} if headers is None else headers.as_dict()

    @property
    def is_navigable(self) -> bool:
        return self.media_list is not None or self.is_local_file

    @property
    def _custom_title(self) -> str | None:
        """What the viewer named the video, if anything: the cell's own name,
        or for a cell that plays a list, the item's on the list."""

        if self.media_list is not None:
            item = self.list_item
            return None if item is None else item.title

        return self.video_params.title

    @property
    def youtube_id(self) -> str | None:
        """The YouTube video this URL turned out to be, once resolved."""

        return self._youtube_id

    @property
    def site_length_ms(self) -> int:
        """How long the site this URL resolved on says the video is, 0 for
        one it did not say of, or a file."""

        return self._site_length_ms

    @property
    def video_tracks(self) -> dict[int, VideoTrack]:
        if not self.has_driver or not self.is_video_initialized:
            return {}
        return self.video_driver.video_tracks

    @only_initialized
    def set_video_track(self, track_id: int | None) -> None:
        # only -1 says the sound was switched off; None says it has not been
        # read back, which is no reason to keep the picture
        if track_id == DISABLED_TRACK and isinstance(
            self.video_params.audio_selection, AudioDisabled
        ):
            self.ctx.commands.warning(
                translate("Warning", "Cannot disable both video & audio tracks")
            )
            return

        self.video_params.video_track_id = track_id
        self.video_driver.set_video_track(track_id)

    def set_video_decoding_stopped(self, is_stopped: bool) -> None:
        """Switch the picture off while the player is in the tray, and back on.

        The sound plays on, the picture is not decoded. Only the player is
        told: the video's own track stays as picked, and is what is saved.
        A paused video decodes nothing anyway and is left alone, as is one
        with no sound to play instead.
        """

        if not self.is_video_initialized or not self.video_tracks:
            self._is_video_stopped_in_tray = False
            return

        if is_stopped:
            if self._is_video_stopped_in_tray or self.video_params.is_paused:
                return

            if not self.audio.tracks or isinstance(
                self.video_params.audio_selection, AudioDisabled
            ):
                return

            if self.video_params.video_track_id == DISABLED_TRACK:
                return

            self._is_video_stopped_in_tray = True
            self.video_driver.set_video_track(DISABLED_TRACK)
            return

        if not self._is_video_stopped_in_tray:
            return

        self._is_video_stopped_in_tray = False

        track_id = self.video_params.video_track_id
        if track_id is None:
            track_id = min(self.video_tracks)

        self.video_driver.set_video_track(track_id)

        # Switched back on, the picture is decoded from wherever the stream
        # is, between key frames, and D3D11 hardware decoding of 10-bit HEVC
        # mostly never recovers from that ("hardware acceleration picture
        # allocation failed", black from then on). The same spot asked for
        # again starts it at a key frame. Paused while away, a video gets
        # the picture it has no other way to show that way too.
        if not self.is_live and self.time:
            self.video_driver.set_time(self.time)

    @property
    def video_id(self) -> str:
        return str(self.video_params.id)

    @property
    def title(self) -> str | None:
        return self._title

    @title.setter
    def title(self, title: str | None) -> None:
        self._title = title
        self.label_change.emit(self._title)

    def forget_title(self) -> None:
        """Named anew by what it plays next, nothing shown of it till then."""

        self._title = None
        self._default_title = None

    def refresh_title(self) -> None:
        """As its item on the list is now called, once it has a name at all."""

        if self._default_title is not None:
            self.title = self._custom_title or self._default_title

    @property
    def color(self) -> str | None:
        return self._color

    @color.setter
    def color(self, color: str) -> None:
        self._color = color
        self.color_change.emit(color)

    @property
    def time(self) -> int:
        return self.video_params.current_position

    @time.setter
    @only_initialized
    def time(self, time: int) -> None:
        # a still's clock runs on (VLC's), to no time in it to come back to
        if self.is_seekable:
            self.video_params.current_position = time

        self.time_change.emit(time, self.video_driver.length)
        self.short_time.note(time, self.video_driver.length)

    @property
    def position(self) -> float:
        if not self.time or not self.video_driver.length:
            return 0

        return self.time / self.video_driver.length

    @property
    def loop_start(self) -> int:
        if self.video_params.loop_start is None:
            return 0

        return self.video_params.loop_start

    @property
    def loop_end(self) -> int:
        if self.video_params.loop_end is None:
            length = 0
            if self.has_driver:
                length = self.video_driver.length
            # No margin before the actual end: VLC wraps the input around on
            # its own, and a finished pass is caught after the fact
            return length

        return self.video_params.loop_end

    @property
    def is_end_a_loop(self) -> bool:
        """Whether reaching the end here only starts the video over again.

        A segment is a loop whatever the end action says, and so is the end
        action that loops the file. Everything else leaves the video behind.
        """

        is_segment = (
            self.video_params.loop_start is not None
            or self.video_params.loop_end is not None
        )

        return is_segment or self.video_params.end_action == VideoEndAction.LOOP_FILE

    def set_drop_indicator(self, indicator: DropIndicator) -> None:
        self._drop_indicator = indicator
        self._sync_drop_chrome(indicator)
        self.overlay.set_drop_indicator(indicator)
        if self.is_stopped:
            self.update()
        if indicator != DropIndicator.NONE:
            self.overlay.show()
            self.overlay_hide_timer.stop()

    def _sync_drop_chrome(self, indicator: DropIndicator) -> None:
        """Over a cell with no picture, the drop target is the cell's own
        disc, as the stopped and the empty cells draw theirs, in place of
        what the cell says."""

        self.overlay.drop_indicator.set_chrome_colors(
            chrome_color_on_cell(self), self.palette().color(self.backgroundRole())
        )
        self.video_status.set_is_content_shown(indicator == DropIndicator.NONE)

    def set_drag_ui(self, is_drag_ui: bool) -> None:
        self.sync_overlay_chrome()
        if self.is_stopped:
            self.update()
        if is_drag_ui:
            self.overlay_hide_timer.stop()
            return

        self.set_drop_indicator(DropIndicator.NONE)
        self.settle_overlay()

    def set_layout_drag(self, is_layout_drag: bool) -> None:
        """A tile, or a line between cells, dragged: no overlay shown, for
        the pointer to go over on its way, nor drawn anew under it (see
        LayoutDragManager); shown again after, if it was."""

        self._is_layout_drag = is_layout_drag
        if is_layout_drag:
            self._is_overlay_held_back = self.is_overlay_up
            self.overlay_hide_timer.stop()
            self.overlay.set_out_of_sight(True)
            return

        # shown again while still out of sight, or hidden, if it is not
        # to be now: not seen a moment at the drag's end, either way; or
        # with its marks alone
        if self._is_overlay_held_back:
            self._is_overlay_held_back = False
            if not self.show_overlay():
                self.put_overlay_away()
        else:
            self.put_overlay_away()
        self.overlay.set_out_of_sight(False)

    @property
    def is_stopped(self) -> bool:
        return self.has_video and self.video_params.is_stopped

    def _sync_cell_background(self) -> None:
        # HW vout is a native child. Filling this widget on expose paints
        # QPalette.Window (white) over the whole cell.
        fill = self.is_stopped
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, fill)
        self.setAutoFillBackground(fill)

    @property
    def is_playable(self) -> bool:
        return self.is_video_initialized or self.is_stopped

    @property
    def is_pausable(self) -> bool:
        """Playable, with something to play: not a still that stays, unless
        it is paused, to be played again (paused before it was to stay)."""

        if not self.is_playable:
            return False

        return not self.is_still or self.still.is_timed or self.video_params.is_paused

    @property
    def is_loading(self) -> bool:
        return (
            not self.is_video_initialized and not self.is_stopped and not self._is_error
        )

    @property
    def is_stoppable(self) -> bool:
        """Playing, or on its way to: loading, reconnecting, or failed and
        about to go on to the next item of its list."""

        return self.has_video and not self.is_stopped

    def show_overlay(self) -> bool:
        """Its overlay shown, unless it is not to be now. Returns whether it
        was."""

        # shown while loading too, and once it failed: for what it shows.
        # Kept in step even while it stays hidden: dragging shows it, and
        # its drop disc is solid over a cell with no picture, see-through
        # over a playing one
        self.status.sync_overlay_mode()
        if self.ctx.is_drag_ui or self.ctx.is_overlay_suppressed:
            return False
        if self.ctx.overlay.is_never:
            return False
        if self._is_layout_drag:
            return False
        # Hardware overlays are windows of their own; do not remap them while
        # this cell is hidden (single-mode background, minimized, etc.).
        if not self.isVisible():
            return False

        was_up = self.is_overlay_up

        self._set_overlay_trace(False)
        self.overlay.show()
        self.cell_size.sync_steps()

        if not self.ctx.overlay.is_fade:
            self.overlay.stop_fade()
        elif not was_up or self.overlay.is_fading_out:
            self.overlay.fade_in(is_from_nothing=not was_up)

        if not self.ctx.overlay.is_always:
            self.overlay_hide_timer.start(1000 * self.ctx.overlay.timeout_s)
        return True

    @property
    def is_overlay_up(self) -> bool:
        """Its overlay shown with its controls, not only what stays of it."""

        return self.overlay.is_shown and not self._is_overlay_trace

    def offer_overlay(self) -> bool:
        """Something happened to it by itself: loaded, moved on along its
        list, paused or stopped with the others. Its overlay shown for it
        only under the pointer, or where Show on load and play/pause says so,
        rather than every cell's at once; kept in step either way.
        Returns whether it was shown."""

        rules = self.ctx.overlay

        if rules.is_on_load or rules.is_always or self.is_pointed_at():
            return self.show_overlay()

        self.status.sync_overlay_mode()
        self.keep_overlay_marks()
        return False

    def hide_overlay(self) -> None:
        if self._is_overlay_held_up():
            return

        if self.ctx.is_overlay_suppressed:
            self.overlay_hide_timer.stop()
            self.overlay.hide()
            return

        if self.ctx.overlay.is_fade and self.is_overlay_up and self.isVisible():
            self.overlay_hide_timer.stop()
            self.overlay.fade_out(self._faded_out)
            return

        self.put_overlay_away()

    def _overlay_timed_out(self) -> None:
        # the pointer resting on its controls: looked at again as long later
        if self.is_overlay_kept_by_pointer():
            self.overlay_hide_timer.start()
            return

        self.hide_overlay()

    def is_overlay_kept_by_pointer(self) -> bool:
        """Its overlay kept up past its time by the pointer resting on its
        controls (Keep while pointing at controls)."""

        rules = self.ctx.overlay

        return (
            rules.is_kept_pointed
            and rules.is_on_pointer
            and self.is_overlay_up
            and self.hover.is_resting_on_controls
        )

    def _is_overlay_held_up(self) -> bool:
        """Something on its overlay that is not to go: a drag (hiding the
        window that got the press would end it), a selection to zoom to or
        how to make one, the List window playing in it, or Always."""

        if self.ctx.is_drag_ui or self._is_layout_drag or self.view.is_zoom_ui():
            return True

        if self.ctx.is_overlay_suppressed:
            return False

        rules = self.ctx.overlay
        return rules.is_always or (
            not rules.is_never and self.navigation.is_list_window_shown
        )

    def _faded_out(self) -> None:
        """Its controls gone: put away, unless something came meanwhile
        that holds it up, its controls back for it."""

        if self._is_overlay_held_up():
            self.overlay.stop_fade()
            return

        self.put_overlay_away()

    def settle_overlay(self) -> None:
        """The overlay as it is to be with nothing going on: up for good,
        or put away, with what stays of it; none at all while the layout
        is edited."""

        self.overlay_hide_timer.stop()

        if self.ctx.is_overlay_suppressed:
            self.overlay.hide()
            return

        is_kept_up = self.ctx.overlay.is_always or self.navigation.is_list_window_shown
        if is_kept_up and self.show_overlay():
            return

        self.put_overlay_away()

    def sync_mark_state(self) -> None:
        """What its marks tell that the overlay hears of nowhere else: how
        far it is zoomed, and whether its picture or sound is changed."""

        if not self.has_video:
            return

        params = self.video_params

        self.overlay.set_mark_state(
            zoom=params.scale,
            has_effects=params.picture.is_changed or params.audio_effects.is_on,
        )

    def apply_overlay_rules(self) -> None:
        """The playlist's overlay settings changed: its overlay as they
        have it now; left up a while longer with the pointer on it, as it
        is after a change in a menu over it."""

        self.overlay.apply_rules(self.ctx.overlay)
        self.refresh_overlay_border()

        if (
            self.is_overlay_up
            and self.ctx.overlay.is_on_pointer
            and self.is_pointed_at()
        ):
            self.show_overlay()
            return

        self.settle_overlay()

    @only_initialized
    def time_changed(self, new_time: int) -> None:
        for part in self._parts:
            part.time_reported(new_time)

        is_wrapped = self._is_loop_wrapped(new_time)

        self.time = new_time

        is_seek_on_its_way = self._follow_seek(new_time)

        # VLC says a seek back as it is asked of it, before it is made
        if new_time != self._seek_made_ms:
            self._reported_ms = new_time

        # the seek waiting for it goes now, not from inside the driver's report
        if self._seek_hold_timer.isActive() and self._is_seek_made(new_time):
            self._seek_hold_timer.stop()
            QTimer.singleShot(0, self._make_held_seek)

        # Where the viewer's seek waiting goes is the time meanwhile, for the
        # bar not to jump back; where the one before lands says nothing about
        # the loop.
        if self._held_seek is not None:
            self.time = self._held_seek[0]
            return

        # no end to a still's time, which VLC's clock runs on: see StillControl
        if not self.is_seekable:
            return

        if self.is_stopped:
            return

        # Where a seek has not got to yet says nothing about the loop. On a
        # stream it lands seconds short, as far back as a short video's wrap
        # would go, and short of a loop's start, from where it would be sent
        # back to land short again, over and over.
        if is_seek_on_its_way:
            return

        if is_wrapped:
            self._loop_wrapped()
            return

        # 100ms headspace for slow callbacks
        if self.time < self.loop_start - 100:
            self.seek_loop_start()

        elif self.time > self.loop_end:
            self.loop_end_action()

        else:
            self._tell_played_to()
            self.time_ahead.aim()

    def reach_time(self, time_ms: int) -> None:
        """A mark reached between reports, the loop's end or one of a part's
        (see TimeAhead): what a report of the time would set off there, and
        nothing else of one. The time stays the player's, unless it seeks."""

        if not self.is_seekable or self.is_stopped or self.is_seek_on_its_way:
            return

        reported, self.time = self.time, time_ms

        if self.time > self.loop_end:
            self.loop_end_action()
        else:
            self._tell_played_to()

        if not self.is_seek_on_its_way:
            self.time = reported
            # the bar on from the mark, not back at the report
            self.short_time.reached(time_ms)

    def _tell_played_to(self) -> None:
        for part in self._parts:
            if part.played_to():
                return

    def due_after(self, after_ms: int) -> int | None:
        """The next time a part is to be told of as it is reached."""

        due = (part.due_after(after_ms) for part in self._parts)
        return min((time_ms for time_ms in due if time_ms is not None), default=None)

    def _is_loop_wrapped(self, new_time: int) -> bool:
        """Has the video begun another pass since the last time update?"""

        if self._seek_settle_timer.isActive():
            return False

        last_time, self._last_time = self._last_time, new_time

        return is_loop_wrapped(last_time, new_time, self.video_driver.length)

    def _follow_seek(self, new_time: int) -> bool:
        """Keep up with the last seek, True while the time is its doing.

        That is while it lands, and while it is made again after the stream
        turned it down, the time then being where the one before it went.
        """

        target = self._seek_target

        if target is None:
            return False

        rate = self.video_params.rate

        if self._seek_behind is not None and new_time != target:
            behind, self._seek_behind = self._seek_behind, None

            # the one before it repeated back, which says nothing yet
            if new_time == behind:
                self._seek_behind = behind
                return True

            # The first word since, and it is the one before landing. How far
            # that is from this one's aim cannot tell them apart on a short
            # video: every time there is near enough to be this one landing.
            is_behinds = seek_landing(new_time, behind, None, rate) is not (
                SeekLanding.ASTRAY
            )
            is_this_ones = seek_landing(new_time, target, None, rate) is (
                SeekLanding.ARRIVED
            )

            if is_behinds and not is_this_ones:
                return self._seek_again(new_time)

        landing = seek_landing(new_time, target, self._seek_landed_at, rate)

        if landing is not SeekLanding.ASTRAY:
            self._is_seek_heard = True

        if landing is SeekLanding.LANDING:
            if new_time != target and self._seek_landed_at is None:
                self._seek_landed_at = new_time
            return True

        if landing is SeekLanding.ASTRAY and self._seek_retries > 0:
            return self._seek_again(new_time)

        # A file's time from before the seek, reported after it: the
        # player's reports queue up behind it on a slow machine. Taken as
        # where it went, it would send those following it there by the time;
        # nor is it a pass going round, from where the seek goes. Not once
        # one of the seek's own has come: those after it are later still.
        if (
            landing is SeekLanding.ASTRAY
            and not self._is_seek_heard
            and self._is_played_on_from_before(new_time, SEEK_FROM_SHORT_MS)
        ):
            self._last_time = target
            return True

        self._seek_target = None
        return False

    def _is_played_on_from_before(self, new_time: int, short_ms: int = 0) -> bool:
        """Whether a time reported after the last seek is on from where the
        video was as it was made (or up to short_ms short of it), for as long
        as a seek is waited on at most: where it was played on to, the seek
        not made yet."""

        if self._seek_from_ms is None:
            return False

        played_ms = SEEK_HOLD_MAX_MS * max(self.video_params.rate, 1)

        return -short_ms <= new_time - self._seek_from_ms <= played_ms

    def _seek_again(self, new_time: int) -> bool:
        """Make the last seek again, the stream having turned it down."""

        self._seek_retries -= 1
        self._seek_landed_at = None

        self.log.debug(
            f"Seek to {self._seek_target} did not take, at {new_time} instead"
        )

        # not from in here: the driver would report the time from inside the
        # call, back into this one before it is done
        QTimer.singleShot(0, self._retry_seek)

        return True

    def _retry_seek(self) -> None:
        if self._seek_target is None or not self.is_video_initialized:
            return

        self._last_time = self._seek_target
        self._seek_settle_timer.start()

        self.video_driver.set_time(self._seek_target)

    def _loop_wrapped(self) -> None:
        """The video wrapped around on its own, mind whatever is left to do."""

        is_plain_loop = (
            self.video_params.end_action == VideoEndAction.LOOP_FILE
            and self.video_params.loop_start is None
            and not self.video_params.is_start_random
        )

        # VLC has already looped it seamlessly, which is the whole point;
        # but for one synced by the time, held at its end for the others
        if is_plain_loop:
            self.sync.hold_at_end()
            return

        self.loop_end_action()

    def playback_status_changed(self, is_paused: bool) -> None:
        on_way = self._pause_on_its_way

        self._is_state_change_in_progress = False
        self._pause_on_its_way = None
        self._in_progress_timer.stop()

        self._set_playback_state(
            VideoInitialState.PAUSED if is_paused else VideoInitialState.PLAYING
        )

        self.still.follow_pause()

        if is_paused:
            self.buffering.stop()
        else:
            self.buffering.watch()

        # asked for meanwhile: a hold's pause as it was set playing, a play
        # as it was let go before its pause landed
        wanted, self._wanted_pause = self._wanted_pause, None
        if wanted is not None:
            self.set_own_pause(wanted)
            return

        # Said otherwise than what was sent: lost, as a pause sent while a
        # load's play is still landing is (a held video loaded again), and
        # this the state before it. Sent again, once: a player that keeps
        # to its own stays as it says.
        is_lost = on_way is not None and is_paused != on_way
        if is_lost and not self._is_pause_asked_again:
            self.set_own_pause(on_way)
            self._is_pause_asked_again = True

    def loop_end_action(self) -> None:
        # A loop start without an end is still a segment: start → EOF.
        if (
            self.video_params.loop_end is not None
            or self.video_params.loop_start is not None
        ):
            self._loop_to_start()
            return

        end_action = self.video_params.end_action

        if self.hold_end_for_bookmarks():
            return

        if self.step_at_end(end_action):
            return

        if end_action == VideoEndAction.LOOP_FILE:
            if self.sync.hold_at_end():
                return
            self._loop_to_start()
        elif end_action == VideoEndAction.PAUSE:
            self.pause_at_start()
        elif end_action == VideoEndAction.STOP:
            self.stop_playback()
        elif end_action == VideoEndAction.CLOSE:
            QTimer.singleShot(0, self._close_at_end)

    def _close_at_end(self) -> None:
        # opened again, from its start rather than its end, where it would
        # close at once
        self.video_params.current_position = 0
        self.close()

    def step_at_end(self, end_action: VideoEndAction) -> bool:
        """On to another file, or item of the list, if that is what the
        video does at its end; whether it went."""

        step = {
            VideoEndAction.NEXT_FILE: self.navigation.next,
            VideoEndAction.PREVIOUS_FILE: self.navigation.previous,
            VideoEndAction.SHUFFLE_FILE: self.navigation.shuffle,
        }.get(end_action)

        if step is None:
            return False

        step(is_end=True)

        return True

    def _loop_to_start(self) -> None:
        if self.video_params.is_start_random:
            self.seek_random(is_viewers=False)
        else:
            self.seek_loop_start()

    def seek_loop_start(self) -> None:
        """Back to where a pass starts.

        Where a loop starts is the viewer's choice, a sponsor or not. Where
        the video starts is nobody's, and an intro there is skipped on every
        pass as it was on the first.
        """

        # going round on time, not waiting for the seek before it
        self.seek(
            self.loop_start,
            is_viewers=self.video_params.loop_start is not None,
            can_wait=False,
        )

    def pause_at_start(self) -> None:
        self.seek_loop_start()
        self.set_pause(True)

    def hold_end_for_bookmarks(self) -> bool:
        """Pause at the start in place of an end action that would take the
        video out of its cell, while its bookmarks are being edited, and say
        whether it did.

        The bookmarks manager, or a bookmark's name being typed or its
        colour picked, holds the video in its cell: closed, or another file
        put in its place, it would take the bookmarks being edited away with
        it. The end action is the same again on the next pass.
        """

        end_action = self.video_params.end_action

        if not self.bookmarker.is_editing or end_action not in LEAVING_END_ACTIONS:
            return False

        self.pause_at_start()

        self.bookmarker.tell_end_held(end_action)

        return True

    @while_loading
    def stop_playback(self) -> None:
        # stopped from the menu as from its own Stop, nothing left to start
        # it again by itself: a reconnect counting down, a link still being
        # resolved, a list being read, the next item of its list (below)
        self.recovery.drop_retries()
        self.stream.stop_auto_reload()
        self.time_ahead.cancel()
        self.navigation.is_waiting_for_list_read = False

        if self.url_resolver is not None and self.url_resolver.is_busy:
            self.reset_url_resolver()

        self.navigation.cancel_steps()

        # one that failed, stopped, is a stopped one like any other: played
        # from there, not left on Try Again with its reason gone
        self._is_error = False

        # nor as far as it got loading: played again, its steps start afresh
        self.status.load_stage = None

        # stopped by the viewer: out of the time it followed
        self.sync.drop()

        if self.has_video:
            self.ctx.lists.stop_waiting(self.video_params.id)

            self.video_params.current_position = 0
            self.video_params.loop_start = None
            self.video_params.loop_end = None
            self.loop_start_change.emit(0)
            self.loop_end_change.emit(100.0)

        self._set_playback_state(VideoInitialState.STOPPED)

        # gone before the cell is painted as its player is let go
        self.video_status.hide()
        self._destroy_video_driver()
        self.offer_overlay()

    def _set_playback_state(self, state: VideoInitialState) -> None:
        if not self.has_video:
            return
        if self.video_params.playback_state == state:
            # VLC's status may already match the model (the initial PLAYING
            # state comes from session defaults before any VLC callback, and
            # snapshots can overwrite the model before the callback lands).
            # Still sync the overlay so the play/pause button isn't stuck.
            self.is_paused_change.emit(self.video_params.is_paused)
            if state is VideoInitialState.STOPPED:
                self.is_stopped_change.emit(True)
                self.offer_overlay()
            return

        self.video_params.playback_state = state
        self.is_paused_change.emit(self.video_params.is_paused)
        self.is_stopped_change.emit(self.is_stopped)
        was_filled = self.autoFillBackground()
        self._sync_cell_background()
        if self.is_stopped or was_filled:
            self.update()
        self.offer_overlay()

    def apply_snapshot(self, snapshot: Video) -> None:
        # put where the snapshot has it, played or paused as it says: not
        # held where it was
        self.sync.drop()

        if snapshot.uri != self.video_params.uri:
            self._apply_snapshot_of_another_file(snapshot)
            return

        # the snapshot's view is the one to show
        self.view.forget_view_to_follow()

        self.color = snapshot.color.as_hex()

        if snapshot.is_stopped:
            self._take_snapshot_params(snapshot)
            self._destroy_video_driver()
            self._present_stopped()
            return

        if not self.is_video_initialized:
            self._take_snapshot_params(snapshot)
            self.start_load()
            return

        if self.video_tracks and _needs_deinterlace_reload(
            self,
            self.video_params,
            snapshot.deinterlace,
            snapshot.deinterlace_mode,
        ):
            self._take_snapshot_params(snapshot)
            self.reload()
            return

        self.set_video_track(snapshot.video_track_id)
        self.audio.restore_selection(snapshot.audio_selection)

        self.audio.set_channel_mode(snapshot.audio_channel_mode)
        self.audio.set_delay(snapshot.audio_delay_ms, is_silent=True)
        self.audio.set_effects(snapshot.audio_effects)

        self.subtitles.restore_selection(snapshot.subtitle_selection)
        self.subtitles.set_delay(snapshot.subtitle_delay_ms, is_silent=True)
        self.subtitles.set_style(style_of(snapshot))

        self.view.set_cell_view_mode(snapshot.cell_view_mode)
        self.view.set_aspect_ratio(snapshot.aspect_ratio, is_silent=True)
        self.set_deinterlace_params(snapshot.deinterlace, snapshot.deinterlace_mode)
        self.set_picture(snapshot.picture)
        self.set_transform(snapshot.transform)
        self.audio.set_muted(snapshot.is_muted)
        self.set_pause(snapshot.is_paused)
        self.view.set_scale(snapshot.scale, is_silent=True)
        self.view.set_zoom_to_cursor(snapshot.is_zoom_to_cursor)
        if snapshot.crop_ratio:
            self.view.set_crop_ratio(snapshot.crop_ratio, is_silent=True)
        else:
            self.view.set_crop(snapshot.crop, is_silent=True)
        self.view.set_anchor(snapshot.anchor)
        self.view.set_shift_past_edges(snapshot.is_shift_past_edges)
        self.view.set_shift(snapshot.shift, is_silent=True)
        # its maximum first, which the volume is played to
        self.video_params.volume_max = snapshot.volume_max
        self.audio.set_volume(snapshot.volume)

        self.seek(snapshot.current_position)
        self.loop.set_start_time(snapshot.loop_start)
        self.loop.set_end_time(snapshot.loop_end)
        self.set_rate(snapshot.rate, is_silent=True)

        self.stream.switch_quality(snapshot.stream_quality)
        self.stream.set_reload_timer(snapshot.auto_reload_timer_min)

        self._take_snapshot_params(snapshot)
        # the snapshot's offset on its bar
        self.sync.show_offset()

    def adopt_defaults(self, update: dict) -> None:
        """Settings changed for new videos made this one's too, as asked in
        the Playlist window: by the field of its video, the values, checked.

        What shows is changed as it plays; what is only read when the video
        is opened has it opened again; the rest is read when next needed.
        """

        params = self.video_params

        # cut to a shape or by margins, never both: whichever was set
        if update.get("crop_ratio"):
            update = {**update, "crop": VideoCrop(0, 0, 0, 0)}
        elif "crop" in update:
            update = {**update, "crop_ratio": ""}

        new = params.model_copy(update=update)

        if "color" in update:
            self.color = new.color.as_hex()

        if not self.is_video_initialized:
            self.video_params = new
            return

        if is_reopen_needed(params, new) or (
            self.video_tracks
            and _needs_deinterlace_reload(
                self, params, new.deinterlace, new.deinterlace_mode
            )
        ):
            self.video_params = new
            self.reload()
            return

        live = {
            "cell_view_mode": self.view.set_cell_view_mode,
            "aspect_ratio": lambda ratio: self.view.set_aspect_ratio(
                ratio, is_silent=True
            ),
            "is_muted": self.audio.set_muted,
            "volume": self.audio.set_volume,
            "volume_max": self.audio.set_volume_max,
            "audio_channel_mode": self.audio.set_channel_mode,
            "audio_effects": self.audio.set_effects,
            "audio_selection": self.audio.restore_selection,
            "subtitle_selection": self.subtitles.restore_selection,
            "scale": lambda scale: self.view.set_scale(scale, is_silent=True),
            "is_zoom_to_cursor": self.view.set_zoom_to_cursor,
            "transform": self.set_transform,
            # a shape or margins, whichever is the new one's: a crop comes
            # with its ratio, as above
            "crop_ratio": lambda ratio: (
                self.view.set_crop_ratio(ratio, is_silent=True)
                if ratio
                else self.view.set_crop(new.crop, is_silent=True)
            ),
            "anchor": self.view.set_anchor,
            "is_shift_past_edges": self.view.set_shift_past_edges,
            "rate": lambda rate: self.set_rate(rate, is_silent=True),
            "stream_quality": self.stream.switch_quality,
            "auto_reload_timer_min": self.stream.set_reload_timer,
            "picture_time_sec": self.still.set_time,
            "picture_scaling": self.view.set_picture_scaling,
        }

        if {"deinterlace", "deinterlace_mode"} & update.keys():
            self.set_deinterlace_params(new.deinterlace, new.deinterlace_mode)

        for field in update:
            if field in live:
                live[field](getattr(new, field))

            # what a setter turned away, as one with no tracks to set it on
            setattr(self.video_params, field, getattr(new, field))

        if not _STYLE_FIELDS.isdisjoint(update):
            self.subtitles.send_style()

    def _take_snapshot_params(self, snapshot: Video) -> None:
        """The snapshot's video in place of the cell's, and named as it
        was then."""

        self.video_params = snapshot.model_copy()
        self.marks.sync()

        self.title = self._custom_title or self._default_title

    def _apply_snapshot_of_another_file(self, snapshot: Video) -> None:
        """Put the file the snapshot was taken of back in the cell, as the
        snapshot has it: the cell went on to another file since, the next
        on its list or in its folder."""

        self.bookmarker.close_manager()
        self.navigation.cancel_steps()

        self.view.forget_view_to_follow()
        self.navigation.held_item = None
        self.forget_title()

        self.set_video(snapshot.model_copy())

    def set_video(self, video_params: Video) -> None:
        # what was coming was the old one's, even played anew
        self.time_ahead.forget_reports()

        is_first_video = not self.has_video
        is_reopen = is_reopen_needed(self._video_params, video_params)

        # another video in place of one waiting for its list: not read for it
        if not is_first_video and self.video_params.id != video_params.id:
            self.ctx.lists.stop_waiting(self.video_params.id)

        # a list the playlist does not have, as one edited by hand would
        if self.ctx.lists.get(video_params.list_id) is None:
            video_params.list_id = None
            video_params.list_index = None

        self.video_params = video_params
        self._played_uri = None

        # its picture's mark, for one changed
        self.marks.sync()

        if video_params.list_id is not None:
            self.ctx.lists.take_up(video_params.list_id)

        self.navigation.show_list_place()

        # known by its item from now on, the list read again at the latest
        # as the playlist opens
        self.navigation.held_item = self.list_item

        # a file's bookmarks left from when they were shared, if this is the
        # first cell to open it since
        self.ctx.bookmarks.claim(self.video_params.uri, self.video_params.id)

        # another video in the cell's place, or this one given to it again:
        # a reload of the one before still to come is not for it, and it
        # may be reloaded as many times as any; one that is reloaded comes
        # back here as the cell's first
        if not is_first_video:
            self.recovery.drop_retries()
            self.stream.stop_auto_reload()
            self.has_item_played = False

        # Shut down current video
        if not is_first_video or is_reopen:
            if not is_first_video:
                self._hold_shown_picture()

            self.reset()

        if self.video_params.is_stopped and not self.is_video_initialized:
            self._present_stopped()
            return

        self.start_load()

    def _hold_shown_picture(self) -> None:
        """Another video in the cell's place: what it shows stays up for a
        moment as the new one loads, see VideoStatus.hold_picture.

        Not over a status already up: loading, the picture held is still the
        one before, or failed. A player drawing into a window of its own has
        no picture to take: black is held, as around its picture."""

        if not self.isVisible() or not self.video_status.isHidden():
            return

        driver = self._video_driver
        picture = None

        if driver is not None and not driver.is_native_surface and driver.isVisible():
            picture = driver.grab()

        self.video_status.hold_picture(picture)

    def present_waiting(self) -> None:
        """The cell there at once, saying so while the list it is to play
        is read: a channel list from a provider can take a minute."""

        self._present_unloaded("processing", translate("Lists", "Reading the list…"))

        self.status.load_steps = (LoadStage.LIST, LoadStage.VIDEO)
        self.status.show_stage(LoadStage.LIST, translate("Lists", "Reading the list…"))

    def present_gone_file(self) -> None:
        """The file the cell is on gone, and its list not read again to go
        on along: the cell says so."""

        self._is_error = True
        self._present_unloaded("error", translate("Lists", "File not found"))

    def _present_unloaded(self, status: str, text: str) -> None:
        self.status.show(status)
        self.status.set_text(text)

        if self._default_title is None:
            self._default_title = self.video_params.uri_name

        self.title = self._custom_title or self._default_title
        self.color = self.video_params.color.as_hex()

    def _present_stopped(self) -> None:
        if self._default_title is None:
            self._default_title = self.video_params.uri_name

        if self.title is None:
            self.title = self._custom_title or self._default_title

        self.color = self.video_params.color.as_hex()
        self.is_audio_present_change.emit(False)
        self.is_paused_change.emit(True)
        self.is_stopped_change.emit(True)
        self.video_status.hide()
        self._sync_cell_background()
        self.update()
        self.offer_overlay()

    def start_load(self) -> None:
        # what went wrong before is behind it, but while it is tried again
        if self.recovery.retries == 0:
            self.status.last_error = None

        self.recovery.stop_skip_note()

        # named from the start, on the overlay shown while it loads: a link
        # by its file name until its page gives it a title
        if self._default_title is None:
            self._default_title = self.video_params.uri_name

        if self.title is None:
            self.title = self._custom_title or self._default_title

        # a list still being read for it: nothing to load until it is
        if self.ctx.lists.is_waiting(self.video_params.id):
            self.present_waiting()
            return

        # saved with the playlist as it waited: read again
        if self.video_params.read_as_list:
            self.ctx.commands.read_for_cell(self.video_params)
            self.present_waiting()
            return

        self.navigation.is_waiting_for_list_read = False

        if self.navigation.is_list_file_gone:
            self.navigation.go_on_from_gone_file()
            return

        self._sync_cell_background()
        self.ensure_video_driver()

        # the list read for it, if it was, then the link, then the video
        was_listed = self.status.load_stage is LoadStage.LIST
        self.status.load_steps = (
            *((LoadStage.LIST,) if was_listed else ()),
            *((LoadStage.LINK,) if self.is_resolved_first else ()),
            LoadStage.VIDEO,
        )

        # the video may not be the one that was here: a URL is resolved
        # again, and a link in a .strm read anew each time, for the one the
        # library put in it last
        self._site_length_ms = 0
        self._youtube_id = None
        self._played_uri = None

        for part in self._parts:
            part.load_started()

        if self.is_resolved_first:
            self.status.show_resolving_link()
            self.url_resolver.resolve(str(self.video_params.uri), self.item_headers)
        else:
            self._open(self.video_params.uri)

    def _link_read(self, link: Path | str) -> None:
        """The link in the .strm file the cell is on: resolved on, or, for
        a file or a stream played as it is, opened."""

        self._played_uri = link

        if not is_http_url(link):
            self.status.load_steps = tuple(
                stage for stage in self.status.load_steps if stage is not LoadStage.LINK
            )
            self._open(link)

    def _open(self, uri: Path | str) -> None:
        self.status.show_opening()
        self.send_load(
            MediaInput(
                uri=str(uri),
                is_live=False,
                is_audio_only=False,
                size=self.size_tuple,
                video=self.video_params,
                selected_audio_slave=self.audio.selected_slave_uri,
                selected_subtitle_slaves=self.subtitles.selected_slave_uris,
                list_aspect_ratio=self.list_aspect_ratio,
                list_crop_ratio=self.list_crop_ratio,
                fill_limit=self.view.fill_limit,
            )
        )

    def send_load(self, media_input: MediaInput) -> None:
        """The video opened by the player, a file or a stream, with the
        picture and transform it has now: one changed while it loads is sent
        once it's up (load_video_finish)."""

        self._picture_opened_with = media_input.video.picture
        self._transform_opened_with = media_input.video.transform
        self.load_video.emit(media_input)

    def load_and_play(self) -> None:
        if self._is_error or self._is_state_change_in_progress:
            return

        self._is_state_change_in_progress = True
        self._pause_on_its_way = False
        self._is_pause_asked_again = False
        self._in_progress_timer.start()
        self._set_playback_state(VideoInitialState.PLAYING)
        self.status.show("processing")
        self.start_load()

    def set_video_url(self, video: ResolvedVideo) -> None:
        # a .strm by the file's name, as a library of them names it: a
        # cloud drive's link may be named anyhow
        if not is_strm_file(self.video_params.uri):
            self._default_title = video.title

            if self._custom_title is None:
                self.title = video.title

        self.streams = video.streams
        self.is_live = video.is_live

        # kept, like the streams, through a switch of quality or of dub
        self.chapters.set_site_chapters(video.chapters)
        self.subtitles.set_site_offers(video.subtitles)
        self._site_length_ms = video.duration_ms

        self._youtube_id = video.youtube_id
        for part in self._parts:
            part.link_read()

        self.navigation.learn_item_details(video.details)

        self.stream.load_quality(self.video_params.stream_quality)

    def load_video_finish(self) -> None:
        # the video is playing, so whatever went wrong before is behind us
        self.status.last_error = None

        # a fresh player has no pass behind it to compare times against
        self._last_time = None

        # loaded again, from where it was: still held there where it was
        # held, paused, for the others' time to let it go
        self.sync.reloaded()
        self.sync.show_offset()
        self.sync_mark_state()

        # final verdict belongs to VLC
        self.is_live = self.video_driver.is_live
        self.overlay.set_is_live(self.is_live)

        if self._default_title is None:
            self._default_title = self.video_params.uri_name

        if self.title is None:
            self.title = self._custom_title or self._default_title

        self.color = self.video_params.color.as_hex()

        self.has_item_played = True

        # before its rate is set, from when BufferingControl watches it
        for part in self._parts:
            part.loaded()

        self.audio.set_channel_mode(self.video_params.audio_channel_mode)
        self.audio.set_delay(self.video_params.audio_delay_ms, is_silent=True)
        # set as it loaded (pasted, undone): the player took what it had
        self.audio.send_effects()

        self.audio.set_volume(self.video_params.volume)
        self.audio.set_muted(self.video_params.is_muted)

        self.loop.set_start_time(self.video_params.loop_start)
        self.loop.set_end_time(self.video_params.loop_end)
        self.set_rate(self.video_params.rate, is_silent=True)

        # for a live stream only: gone on from one, or over, it isn't any more
        self.stream.stop_auto_reload()
        self.stream.set_reload_timer(self.video_params.auto_reload_timer_min)

        self.video_params.video_track_id = self.video_driver.cur_video_track_id

        self._send_picture_changed_while_opening()

        # a fresh player shows the picture, loaded in the tray it is not to
        self._is_video_stopped_in_tray = False
        if self.ctx.is_video_decoding_stopped:
            self.set_video_decoding_stopped(True)

        self.is_audio_present_change.emit(bool(self.audio.tracks))

        # once the sound is as set; it may stop to warn of the file
        self.audio.adopt_if_silent()

        # over the video until there is a picture of it to show instead
        self.status.is_kept_for_picture = self.video_driver.is_picture_pending
        if not self.status.is_kept_for_picture:
            self.video_status.hide()

        self.view.follow_synced()

        self.video_driver.show()
        self.is_stopped_change.emit(self.is_stopped)
        self.time_change.emit(self.time, self.video_driver.length)

        notice = self.navigation.take_notice()

        # what is said on it is seen
        if notice is not None:
            self.show_overlay()
            self.info_change.emit(notice)
        else:
            self.offer_overlay()

        self.video_driver.adjust_view()

    def _picture_shape_changed(self, shape: float) -> None:
        if shape == self.picture_shape:
            return

        self.picture_shape = shape
        self.picture_shape_change.emit()
        # whether its tile is its shape, on its button, though the grid may
        # not be laid out again for it
        self.cell_size.forget_steps()

    def _picture_shown(self) -> None:
        """Take the loading status off the video, now there is a picture.

        On Windows the status is a native window over the frame's, as made
        (seen in the window tree), so it keeps VLC's windows and their black
        out of sight until then. Unless it has been given something else to
        show since.

        The overlay is held back until then too: shown on the load, it sat
        over a loading status still counting, for up to as long as the
        picture takes (see FIRST_PICTURE_TIMEOUT_MS), a stream's longest.
        """
        if not self.status.is_kept_for_picture:
            return

        self.status.is_kept_for_picture = False

        self.video_status.hide()
        self.offer_overlay()

    def set_transform(self, transform: VideoTransform) -> None:
        """Turned or flipped as it plays, on every driver. Kept on a video
        not playing, for when it is."""

        if transform == self.video_params.transform:
            return

        self.video_params.transform = transform

        if not self.is_video_initialized or not self.video_tracks:
            return

        # Stopped, with the picture it paused on over it: a picture of the
        # old shape. Opened again instead, as before turns were live.
        if self.is_live and self.video_params.is_paused:
            self.reload()
            return

        self._send_transform(transform)

    def _send_transform(self, transform: VideoTransform) -> None:
        self.video_driver.set_transform(transform)

        # the view synced to, worked out again for the picture turned, as it
        # is for one opened
        self.view.follow_synced()

    def _send_picture_changed_while_opening(self) -> None:
        """The player has the picture and the transform the video was opened
        with."""

        if not self.video_tracks:
            return

        picture = self.video_params.picture
        if picture != self._picture_opened_with:
            self.video_driver.set_picture(picture)

        transform = self.video_params.transform
        if transform != self._transform_opened_with:
            self._send_transform(transform)

    def set_picture(self, picture: VideoPicture) -> None:
        """Brightness and the rest, changed as it plays. Kept on a video not
        playing, for when it is."""

        was = self.video_params.picture
        if picture == was:
            return

        self.video_params.picture = picture

        if self.is_video_initialized and self.video_tracks:
            self.video_driver.set_picture(picture)

        if picture.is_changed != was.is_changed:
            self.marks.sync()
            self.sync_mark_state()

    @only_with_video_tacks
    def set_deinterlace(self, deinterlace: VideoDeinterlace) -> None:
        self.set_deinterlace_params(deinterlace, self.video_params.deinterlace_mode)

    @only_with_video_tacks
    def set_deinterlace_mode(self, mode: VideoDeinterlaceMode) -> None:
        # picking a mode is asking for it, as it is in VLC's own menu
        deinterlace = self.video_params.deinterlace
        if deinterlace == VideoDeinterlace.OFF:
            deinterlace = VideoDeinterlace.ON

        self.set_deinterlace_params(deinterlace, mode)

    @only_with_video_tacks
    def set_deinterlace_params(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None:
        is_reload_needed = _needs_deinterlace_reload(
            self, self.video_params, deinterlace, mode
        )

        self.video_params.deinterlace = deinterlace
        self.video_params.deinterlace_mode = mode

        if is_reload_needed:
            self.reload()
        else:
            self.video_driver.set_deinterlace(deinterlace, mode)

    @property
    def seek_marks(self) -> tuple[SeekMark, ...]:
        """What the seek bar marks, as last told by seek_marks_change."""

        return self._seek_marks

    def update_seek_marks(self) -> None:
        """Tell the seek bar what to mark: what each part marks."""

        marks = tuple(mark for part in self._parts for mark in part.seek_marks())

        if marks == self._seek_marks:
            return

        self._seek_marks = marks

        self.seek_marks_change.emit(marks)

    # the viewer's bookmarks; what is done with them is the Bookmarker's

    @property
    def bookmarks(self) -> tuple[Bookmark, ...]:
        if not self.has_video:
            return ()

        return self.ctx.bookmarks.get(self.video_params.uri, self.video_params.id)

    def set_end_action(self, end_action: VideoEndAction) -> None:
        """What it does once finished. A live stream takes only what it is
        offered: going on to its list's next, none off a list ([ALL]
        When Finished keeps it as it is)."""

        if self.is_live and end_action not in end_actions_for(self):
            return

        self.navigation.cancel_steps()

        self.video_params.end_action = end_action

        self.still.refresh()

    @only_initialized
    @only_seekable
    def seek_shift_percent(
        self, shift_percent: float, aim: SeekAim = SeekAim.EXACT
    ) -> None:
        seek_ms = int(shift_percent / 100 * self.video_driver.length)

        self.seek_shift_ms(seek_ms, aim)

    @only_initialized
    @only_seekable
    def seek_shift_ms(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        seek_stretch = self.loop_end - self.loop_start

        if seek_ms > 0 and self.time + seek_ms > self.loop_end:
            # Seeking past the end is the end arriving early, and a video that
            # is meant to move on when it gets there should move on here too.
            # Only where the end just starts the video over does the seek
            # carry on into the next pass, which is what keeps wheeling
            # through a looping video continuous.
            if not self.is_end_a_loop:
                self.loop_end_action()
                return

            rest = self.loop_end - self.time
            seek_set = seek_ms - rest
            seek_set = seek_set - (seek_set // seek_stretch) * seek_stretch

            new_time = self.loop_start + seek_set

        elif seek_ms < 0 and self.time + seek_ms < self.loop_start:
            seek_ms *= -1

            rest = self.time - self.loop_start
            seek_set = seek_ms - rest
            seek_set = seek_set - (seek_set // seek_stretch) * seek_stretch

            new_time = self.loop_end - seek_set

        else:
            new_time = self.time + seek_ms

        self.seek(new_time, aim=aim)

    @only_initialized
    @only_seekable
    def seek_step(
        self, slot: str, direction: int, aim: SeekAim = SeekAim.EXACT
    ) -> None:
        """Seek by one of the playlist's steps, "short", "medium" or "long",
        forwards (direction 1) or back (-1)."""

        self.seek_shift_ms(direction * seek_step_ms(slot), aim)

    @only_initialized
    @only_seekable
    def seek_random(
        self, is_viewers: bool = True, aim: SeekAim = SeekAim.EXACT
    ) -> None:
        random_ms = random.randint(self.loop_start, self.loop_end)

        self.seek(random_ms, is_viewers=is_viewers, aim=aim)

    @only_initialized
    @only_seekable
    def seek_percent(self, percent: float, aim: SeekAim = SeekAim.EXACT) -> None:
        seek_ms = int(percent * self.video_driver.length)

        self.seek(seek_ms, aim=aim)

    @only_initialized
    @only_seekable
    def seek(
        self,
        seek_ms: int,
        is_viewers: bool = True,
        aim: SeekAim = SeekAim.EXACT,
        can_wait: bool = True,
    ) -> None:
        """Go to a time, for the viewer or for the player itself, as exactly as
        what it's for needs: see SeekAim.

        A stretch to be skipped that a seek of the viewer's lands in is left
        to play, the viewer having gone there. One the player lands in, going
        round to the start or past another, is skipped as it would be if it
        were played into.

        One of the viewer's may wait for the one before (SEEK_HOLD_MAX_MS),
        unless it can't: a loop going round to a start the viewer set.
        """

        if seek_ms < self.loop_start or seek_ms > self.loop_end:
            seek_ms = self.loop_start

        # a step this takes the place of lands nowhere, for the others to follow
        if aim not in {SeekAim.NEXT_FRAME, SeekAim.PREVIOUS_FRAME}:
            self._is_step_sync_due = False

        # Made while the one before is landing, the viewer's waits for it.
        # Where it goes is the time already, for the bar and for the others
        # following this one. Not a frame step: every frame is to be seen.
        if (
            is_viewers
            and can_wait
            and not self._is_stepping
            and self._seek_hold_timer.isActive()
            and self.video_driver.makes_every_seek()
        ):
            self._held_seek = (seek_ms, is_viewers, aim)
            self.time = seek_ms
            return

        self._held_seek = None
        self._make_seek(seek_ms, is_viewers, aim)

    def _is_seek_made(self, new_time: int) -> bool:
        """Whether the player has got round to the last seek made, by a time
        it reported."""

        # VLC says it back as the seek is asked of it
        if new_time == self._seek_made_ms:
            return False

        if self._seek_made_ms is None:
            return True

        # still where it was: a drag's seek can go no further than that
        if self._is_played_on_from_before(new_time):
            return False

        # played on from where it went, for as long as a seek is waited on
        # at most
        played_ms = SEEK_HOLD_MAX_MS * max(self.video_params.rate, 1)

        short_ms = SEEK_LANDING_MS if self.stream.is_adaptive else SEEK_MADE_SHORT_MS

        return -short_ms <= new_time - self._seek_made_ms <= played_ms

    def _make_held_seek(self) -> None:
        """The seek of the viewer's that waited, if one did, checked again:
        the video, or its loop, may have changed meanwhile."""

        held, self._held_seek = self._held_seek, None

        if held is not None:
            self.seek(*held)

    def _make_seek(self, seek_ms: int, is_viewers: bool, aim: SeekAim) -> None:
        # the viewer going back into the video stays in it, whatever file
        # its end was looking for
        if is_viewers:
            self.navigation.cancel_steps()

        # Marked before the seek is made, not after: the single process
        # drivers call libVLC on this very thread, and it reports the new time
        # from inside that call. Marked afterwards, a seek that moves the time
        # backwards -- wheeling past the end lands back at the start -- reads
        # as a finished pass, and the end action then stops the player from
        # inside libVLC, which deadlocks against the seek it is still making.
        self._last_time = seek_ms
        self._seek_settle_timer.start()

        # made before the one before it has landed, while the stream is still
        # restarting for that one, it is likely to be turned down
        is_behind = self._seek_target is not None and self._seek_landed_at is None
        behind = self._seek_target

        self._seek_target = seek_ms
        self._seek_landed_at = None
        self._is_seek_heard = False

        # one that close to the end can run into it before it is seen to
        # arrive, which is no sign of it having been turned down
        is_near_end = self.video_driver.length - seek_ms <= SEEK_ARRIVAL_MS
        self._seek_retries = (
            SEEK_RETRIES if self.stream.is_adaptive and not is_near_end else 0
        )
        self._seek_behind = behind if is_behind and self._seek_retries else None

        for part in self._parts:
            part.seeking(seek_ms, is_viewers)
        self.time_ahead.cancel()

        self.time = seek_ms

        self._seek_made_ms = seek_ms
        self._seek_from_ms = self._reported_ms
        self._seek_hold_timer.start(
            SEEK_HOLD_PAUSED_MS if self.video_params.is_paused else SEEK_HOLD_MAX_MS
        )

        self.video_driver.set_time(seek_ms, aim)

    @property
    def arriving_time(self) -> int:
        """Where the video is, a seek still on its way counting as there already.

        Read off the time alone, a seek on a stream sits short of where it
        was aimed for a second or so: a jump to a chapter reads as still in
        the one before, so a press of next jumps to the same one again.
        """

        if self._held_seek is not None:
            return self._held_seek[0]

        return arriving_time(self.time, self._seek_target)

    @property
    def is_seek_on_its_way(self) -> bool:
        """Whether the last seek has yet to be seen to land, or to be made."""

        return self._seek_target is not None or self._held_seek is not None

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def next_frame(self) -> bool | None:
        return self.step_frame(1)

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def previous_frame(self) -> bool | None:
        return self.step_frame(-1)

    @only_with_video_tacks
    @only_seekable
    @only_initialized
    def step_frame(self, frames: int) -> bool | None:
        """Pause, or go a frame on (1) or back (-1) when paused. True where the
        player goes by the video's own frames, which can come at any rate: it
        says once it has landed (_frame_stepped)."""

        if not self.video_params.is_paused:
            self.set_pause(True)
            return None

        ms_per_frame = self.video_driver.get_ms_per_frame()

        # Counted from the frame the video is on rather than added to the
        # time it reports, so that steps rounded to whole milliseconds cannot
        # pile up their leftovers until a press lands back on the frame it
        # started from. The seek aims at the middle of the frame it wants,
        # since a whole millisecond lands on either side of a frame's edge.
        frame_no = int(self.time // ms_per_frame)
        new_time = round((frame_no + frames + 0.5) * ms_per_frame)

        # A step that leaves the loop goes round it or ends it, by the time.
        # Otherwise the time is the player's to go by where it has nothing
        # better, the frame rate being only an average.
        is_own = (
            abs(frames) == 1
            and self.loop_start <= new_time <= self.loop_end
            and self.video_driver.steps_own_frames()
        )

        if is_own:
            aim = SeekAim.NEXT_FRAME if frames > 0 else SeekAim.PREVIOUS_FRAME
        else:
            aim = SeekAim.EXACT

        self._is_stepping = True
        try:
            self.seek_shift_ms(new_time - self.time, aim)
        finally:
            self._is_stepping = False

        # not False, which manual_seek takes for a seek that went nowhere
        return True if is_own else None

    def _frame_stepped(self) -> None:
        """A step by the player's own frames landed, at the time it said last."""

        # where it landed is where the step went, nowhere near the time guessed
        self._seek_target = None
        self._seek_landed_at = None

        if self._seek_hold_timer.isActive():
            self._seek_hold_timer.stop()
            QTimer.singleShot(0, self._make_held_seek)

        if self._is_step_sync_due:
            self._is_step_sync_due = False
            self.sync_stepped.emit()

    def manual_view(self, command: str, *args: Any) -> Any:
        """Zoom or move the picture as the viewer asked, for the others to
        follow where their views are synced (see VideoBlocksManager).

        The view as it then is, even where the command left it as it was:
        the others come to show what this one does, from wherever they are.
        What the command gives back goes back (see ViewControl.pan_by).
        """

        result = attrgetter(command)(self)(*args)

        synced = self.view.synced()

        if synced is not None:
            self.sync_view.emit(synced)

        return result

    def manual_rate(self, command: str, *args: Any) -> None:
        """Change the speed as the viewer asked, for the others to follow
        where speeds are synced (see VideoBlocksManager)."""

        attrgetter(command)(self)(*args)

        if self.is_video_initialized and not self.is_live:
            self.sync_rate.emit(self.video_params.rate)

    def follow_rate(self, rate: float) -> None:
        """Play at another video's speed, quietly. One that is not playing
        yet plays at it once it is."""

        if self.is_live:
            return

        self.video_params.rate = rate

        self.set_rate(rate, is_silent=True)

    @only_initialized
    @only_seekable
    def rate_increase(self) -> None:
        self.video_params.rate += 0.1
        self.video_params.rate = min(round(self.video_params.rate, 1), MAX_RATE)

        self.set_rate(self.video_params.rate)

    @only_initialized
    @only_seekable
    def rate_decrease(self) -> None:
        self.video_params.rate -= 0.1
        self.video_params.rate = max(round(self.video_params.rate, 1), MIN_RATE)

        self.set_rate(self.video_params.rate)

    @only_initialized
    @only_seekable
    def rate_reset(self) -> None:
        self.set_rate(1.0)

    @only_initialized
    @only_seekable
    def set_rate(self, rate: float, is_silent: bool = False) -> None:
        self.video_params.rate = rate
        self.overlay.set_rate(rate)
        self.time_ahead.cancel()

        self.video_driver.set_playback_rate(rate)

        # how long it may stand still goes by its rate: waited for afresh
        self.buffering.watch()

        if not is_silent:
            self.info_change.emit(f"Speed: {rate}")

    def set_pause(self, paused: bool) -> None:
        # held out of the time it follows, it plays once back in it
        if self.is_video_initialized and self.sync.is_held:
            self.sync.note_pause(paused)
            return

        self.set_own_pause(paused)

    @property
    def is_paused_soon(self) -> bool:
        """Paused, or about to be: the last asked for, waiting its turn;
        else the play or pause on its way (a load to play among them); else
        as it is."""

        if self._wanted_pause is not None:
            return self._wanted_pause

        if self._pause_on_its_way is not None:
            return self._pause_on_its_way

        return self.video_params.is_paused

    @property
    def is_meant_to_play(self) -> bool:
        """Playing, or held out of the time it follows to play once let go:
        paused or played again with the others playing."""

        if self.sync.is_held:
            return not self.sync.is_paused_after

        return not self.video_params.is_paused

    def set_own_pause(self, paused: bool) -> None:
        """Play or pause, held out of the time it follows or not. Asked
        while one is on its way, sent once it has landed: the last asked
        for wins."""

        if self._is_state_change_in_progress:
            self._wanted_pause = paused
            return

        if self.has_driver and self.is_loading:
            self._pause_once_loaded(paused)
            return

        self._wanted_pause = None

        if not self.is_video_initialized:
            if not paused:
                self.load_and_play()
            return

        if self.video_params.is_paused == paused:
            return

        self._is_state_change_in_progress = True
        self._pause_on_its_way = paused
        self._is_pause_asked_again = False
        self._in_progress_timer.start()

        # reports stop while it's paused, and come again from scratch
        self.time_ahead.forget_reports()
        self.video_driver.set_pause(paused)

    def _pause_once_loaded(self, paused: bool) -> None:
        """A video loading, opened paused, to play once it is up: said to
        the player then, a load begun over it would lose it. Paused again
        meanwhile, it stays as opened; one opened playing plays."""

        if not self.has_video or paused == self.video_params.is_paused:
            return

        if paused and self._wanted_pause is None:
            return

        self._wanted_pause = paused
        # so too should this load fail, and be tried again
        self._set_playback_state(
            VideoInitialState.PAUSED if paused else VideoInitialState.PLAYING
        )

    def play_pause(self) -> None:
        """Play or pause as the viewer asked, the others following where
        playing and pausing is synced (see VideoBlocksManager)."""

        if self._is_state_change_in_progress:
            return

        # a click on a picture that stays; a cell loading or failed still
        # takes it (a failed one tries again), the others following
        if self.is_still and not self.is_pausable:
            return

        is_paused = not self.video_params.is_paused

        # the viewer's own, out of the time it follows or not
        self.sync.drop()
        self.set_pause(is_paused)

        self.sync_pause.emit(is_paused)

    def rename(self) -> None:
        cur_title = self.title or ""
        default_title = self._default_title or ""
        color = self.video_params.color.as_rgb_tuple(alpha=False)

        new_data = self.ctx.dialogs.ask_video_name(
            self.parent(),
            cur_title,
            default_name=default_title,
            # three without the alpha
            color=cast("tuple[int, int, int]", color),
        )

        if new_data is None:
            return

        new_name, new_color = new_data

        self.video_params.color = Color(new_color)

        custom_title = None if new_name == default_title else new_name

        media_list = self.media_list
        item = self.list_item

        # on a list, the item is what is named, for every cell playing it;
        # its name left be where only the color was changed, the name
        # the list gave it the list's still
        if media_list is not None and item is not None:
            if new_name != cur_title:
                self.ctx.lists.rename_item(media_list.id, item.key, custom_title)
        else:
            self.video_params.title = custom_title

        self.title = new_name
        self.color = self.video_params.color.as_hex()
