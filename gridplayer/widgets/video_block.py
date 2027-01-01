import logging
import secrets
from collections.abc import Callable
from functools import partial
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar, cast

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
)
from gridplayer.models.video_picture import VideoPicture
from gridplayer.models.video_uri import VideoURI
from gridplayer.params.static import (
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
    VideoInitialState,
    VideoTransform,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.drop_zone import DropIndicator
from gridplayer.utils.gl_window_size import repaint_now
from gridplayer.utils.players.libvlc_options_parser import (
    is_deinterlace_reload_needed,
    is_reopen_needed,
)
from gridplayer.utils.qt import MILLISECONDS, topmost, translate
from gridplayer.utils.theme.canvas import take_canvas_color
from gridplayer.widgets.cell_chrome import (
    chrome_color_on_cell,
    paint_idle_disc,
    paint_solid_outline,
)
from gridplayer.widgets.cell_hold import CellHold
from gridplayer.widgets.cell_phase import UNDER_WAY, CellPhase, may_follow
from gridplayer.widgets.stacked_layout_floating import QStackedLayoutFloating
from gridplayer.widgets.video_block_guards import (
    only_initialized,
    only_seekable,
    only_with_video_tacks,
    while_loading,
)
from gridplayer.widgets.video_block_load import VideoLoad
from gridplayer.widgets.video_block_parts import VideoBlockParts
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_frame_picture import VideoFramePicture
from gridplayer.widgets.video_overlay import (
    OverlayBlock,
    OverlayBlockFloating,
)
from gridplayer.widgets.video_status import (
    LoadStage,
    VideoStatus,
)

if TYPE_CHECKING:
    from gridplayer.widgets.video_block_context import BlockContext

AnswerT = TypeVar("AnswerT")


IN_PROGRESS_THRESHOLD_MS = 500

# the video's fields of its subtitle style
_STYLE_FIELDS = frozenset(STYLE_FIELDS.values())

# what the viewer's seeks are for, by the command that makes them; any other is exact
_MANUAL_SEEK_AIMS = {
    "seek.to_percent": SeekAim.HAND,
    "seek.by_percent": SeekAim.HAND,
    "seek.by_step": SeekAim.HAND,
    "seek.to_random": SeekAim.HAND,
    # a time typed in
    "seek.to": SeekAim.MARK,
}

_FRAME_STEP_COMMANDS = {"seek.next_frame", "seek.previous_frame"}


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


class VideoBlock(QWidget, VideoBlockParts):
    load_video = pyqtSignal(MediaInput)

    # its player broke in a way the app can't go on from: the traceback
    crashed = pyqtSignal(str)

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
    # is_meant_to_play may be another now, with is_paused as it was
    is_meant_to_play_change = pyqtSignal()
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
    # utils/theme/canvas.py); what it says loading or failed is its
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
        self._phase = CellPhase.EMPTY
        self._is_active = False
        # the file it let go of for it to be deleted, till that is done
        self._let_go_uri: Path | str | None = None
        # once closing, whether Reopen Closed Video can open it again
        self.can_reopen = True
        self._drop_indicator = DropIndicator.NONE

        self._title: str | None = None
        self._color: str | None = None
        self._default_title: str | None = None

        # what belongs to the load of its video, and to no other
        self.load = VideoLoad()

        self._is_state_change_in_progress = False
        # a play or pause asked for while another was on its way: the last
        # one, sent once that one has landed (None for none)
        self._wanted_pause: bool | None = None
        # the play or pause sent and not yet reported, a load to play
        # among them (None for none)
        self._pause_on_its_way: bool | None = None
        # that one sent again, the player having said otherwise first
        self._is_pause_asked_again = False

        # kept paused by the app for a while, and why: see hold()
        self._holds: set[CellHold] = set()

        # questions about its video, open over the player: see ask()
        self._questions = 0

        # what the seek bar was last told to mark
        self._seek_marks: tuple[SeekMark, ...] = ()

        # the picture switched off while the player is in the tray, to be
        # switched back on as it comes back; see set_video_decoding_stopped
        self._is_video_stopped_in_tray = False

        # shared with other cells, the bookmarks may change in any of them
        self.ctx.bookmarks.changed.connect(self.update_seek_marks)

        # Components
        self._in_progress_timer = QTimer(self)
        self._in_progress_timer.setSingleShot(True)
        self._in_progress_timer.setInterval(IN_PROGRESS_THRESHOLD_MS)
        self._in_progress_timer.timeout.connect(self.is_in_progress_change)

        self._video_driver: VideoFrameBase | None = None

        self._parts = self._make_parts()

        # the item playing has played since it was put in the cell: a
        # reload may yet bring it back, whatever it failed with
        self.has_item_played = False

        self.ctx.lists.waiting_progress.connect(self.status.on_waiting_progress)

        self.overlay = self.overlay_control.make()

        self.ui_setup()

        self.video_status.show()
        self.overlay.hide()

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
    def is_live(self) -> bool:
        return self.load.is_live

    @property
    def streams(self) -> Streams:
        """The streams the site has of its link, to pick from; none for a
        file, or until the link is resolved."""

        return self.load.streams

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

    @property
    def phase(self) -> CellPhase:
        return self._phase

    def enter(self, phase: CellPhase) -> None:
        """Where the cell has got to now. Entered again, as one that loads
        is given another video, it begins anew.

        One that can't follow is a bug, said in the log. Entered all the same,
        for the cell to go on, but for one that is closing: nothing is to begin
        in it."""

        before = self._phase

        if not may_follow(before, phase):
            self._tell_wrong_step(before, phase)

            if before is CellPhase.CLOSING:
                return

        self._phase = phase

        if phase not in {CellPhase.LOADING, CellPhase.READY}:
            self._forget_pause_sent()

        # Every player says whether it plays right after its load: what is
        # asked before that is sent after it, or it would pass for the answer.
        if before is CellPhase.LOADING and phase is CellPhase.READY:
            self._is_state_change_in_progress = True

        # is_meant_to_play_change is not sent from here: in the middle of a
        # reload the screen saver would be let go of and held again

        # what counts down in one is not to go off in another
        self.recovery.phase_entered()
        self.stream.phase_entered(phase)

    def _tell_wrong_step(self, before: CellPhase, phase: CellPhase) -> None:
        self.log.error(f"{self.id}: {phase.name} can't follow {before.name}")

    def _forget_pause_sent(self) -> None:
        """No player to land it: a play or pause on its way, or to be sent."""

        self._is_state_change_in_progress = False
        self._wanted_pause = None
        self._pause_on_its_way = None
        self._in_progress_timer.stop()

    def _destroy_video_driver(self) -> None:
        self._forget_pause_sent()

        # before it is let go, which paints the cell without it
        for part in self._parts:
            part.player_gone()

        self.opening.release_driver()

        # nothing to mark, once every part has let go; the bookmarks are only
        # marked where there is a length to mark them on
        self.update_seek_marks()

    def reset(self, is_link_kept: bool = False) -> None:
        """Ready the cell for a load begun afresh, its old player let go.

        is_link_kept: the link already resolved, its stream opened again.
        """

        self.enter(CellPhase.STOPPED if self._is_to_be_stopped else CellPhase.LOADING)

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
        self.opening.reset_resolver()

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

    def cleanup_start(self) -> None:
        """Ask the video driver to release itself, without waiting for it.

        Closing a grid goes through here first so every pane starts releasing
        at once; the waiting happens later, in cleanup().
        """
        if self.has_driver:
            self.video_driver.cleanup_start()

    def cleanup(self) -> None:
        self._in_progress_timer.stop()

        for part in self._parts:
            part.cleaning_up()

        self.log.debug(f"{self.id}: cleaning up resolver")
        self.opening.url_resolver.cleanup()

        self.log.debug(f"{self.id}: cleaning up driver ")
        self._destroy_video_driver()

        self.log.debug(f"{self.id}: cleaning up done")

    def video_driver_error(self, error: str, vlc_lines: tuple[str, ...] = ()) -> None:
        # marked for translation where the player process says it, which
        # has no translator of its own
        message = translate("Video Error", error)

        self.status.last_error = self.status.player_error(message, vlc_lines)
        self.status.set_text(message)

        if not self.opening.is_playing_file:
            return self.network_error()

        return self.error()

    def error(self) -> None:
        self.enter(CellPhase.FAILED)
        self.status.show("error")
        self.cleanup()
        self.recovery.schedule_skip()
        self.status.show_error_card()
        self.is_meant_to_play_change.emit()

    def network_error(self) -> None:
        if not self.recovery.is_reload_futile and self.recovery.schedule_retry():
            return

        tries = self.recovery.retries
        self.recovery.drop_retries()

        self.enter(CellPhase.FAILED)
        self.status.show("network-error")
        self.cleanup()
        self.recovery.schedule_skip()
        self.status.show_error_card(tries)
        self.is_meant_to_play_change.emit()

    @while_loading
    def reload(self) -> None:
        # loaded again once it is known whether it is still there
        if self.is_file_let_go or self.is_closing:
            return

        self.take_pause_sent()

        self.load = VideoLoad()
        self.overlay.set_is_live(False)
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

        self._show_load_start()

    def _show_load_start(self) -> None:
        self.status.show_load_start()
        self.status.show("processing")

    def release_player(self) -> None:
        """Let its player go, waiting until it has."""

        self.take_pause_sent()

        if self._phase is CellPhase.READY:
            self.enter(CellPhase.LOADING)

        self._destroy_video_driver()

    def let_go_of_file(self) -> None:
        """Its file is about to be deleted: its player let go, and the file
        not opened again, by Play All or a reload, before take_file_back()."""

        self._let_go_uri = self.video_params.uri
        self.navigation.forget_asked()

        # its link, for a .strm file: found now, it would be opened
        self.opening.stop_resolving()

        # what it showed stays up for a moment, as another video put in its
        # place has it
        if self._phase not in {CellPhase.STOPPED, CellPhase.FAILED}:
            self.opening.hold_shown_picture()
            self.enter(CellPhase.WAITING)
            self._show_load_start()

        self.release_player()

    def take_file_back(self) -> bool:
        """Its file deleted or not, it may be opened again. Whether the cell is
        on it still, with nothing opened."""

        is_on_it = self.is_file_let_go
        self._let_go_uri = None

        return is_on_it

    @property
    def is_file_let_go(self) -> bool:
        return (
            self.has_video
            and self._let_go_uri is not None
            and self.video_params.uri == self._let_go_uri
        )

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

        if self.is_closing:
            return True

        self.enter(CellPhase.CLOSING)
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

    def hideEvent(self, event: QHideEvent) -> None:
        # The overlay of a hardware video is a window of its own, floating
        # or a child one, so hiding this cell does not hide it as far as Qt
        # knows. Always unmap it here — OverlayControl.hide() is chrome-timeout
        # policy and is a no-op when overlays stay visible.
        self.overlay_control.hide_timer.stop()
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
            self.overlay_control.show()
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
        self.seek.drop_step()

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
                if self.sync.seek_mode() != SeekSyncMode.DISABLED:
                    self.seek.sync_step()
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

        return self._phase is CellPhase.FAILED

    @property
    def is_closing(self) -> bool:
        return self._phase is CellPhase.CLOSING

    @property
    def is_state_change_in_progress(self) -> bool:
        """Told to play or pause, its player yet to say it does."""

        return self._is_state_change_in_progress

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

    def follow_tray(self) -> None:
        """A fresh player shows the picture: loaded in the tray it is not to."""

        self._is_video_stopped_in_tray = False
        if self.ctx.is_video_decoding_stopped:
            self.set_video_decoding_stopped(True)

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
            if self._is_video_stopped_in_tray or self.is_paused:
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

    def ensure_title(self) -> None:
        """Named by its file, or its link, where nothing has named it yet."""

        self._ensure_default_title()

        if self.title is None:
            self.refresh_title()

    def _ensure_default_title(self) -> None:
        if self._default_title is None:
            self._default_title = self.video_params.uri_name

    def take_site_title(self, title: str) -> None:
        """Named by the site its link is on, where the viewer has not."""

        self._default_title = title

        if self._custom_title is None:
            self.title = title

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

    def set_drop_indicator(self, indicator: DropIndicator) -> None:
        self._drop_indicator = indicator
        self._sync_drop_chrome(indicator)
        self.overlay.set_drop_indicator(indicator)
        if self.is_stopped:
            self.update()
        if indicator != DropIndicator.NONE:
            self.overlay.show()
            self.overlay_control.hide_timer.stop()

    def _sync_drop_chrome(self, indicator: DropIndicator) -> None:
        """Over a cell with no picture, the drop target is the cell's own
        disc, as the stopped and the empty cells draw theirs, in place of
        what the cell says."""

        self.overlay.drop_indicator.set_chrome_colors(
            chrome_color_on_cell(self), self.palette().color(self.backgroundRole())
        )
        self.video_status.set_is_content_shown(indicator == DropIndicator.NONE)

    def set_drag_ui(self, is_drag_ui: bool) -> None:
        self.overlay_control.sync_chrome()
        if self.is_stopped:
            self.update()
        if is_drag_ui:
            self.overlay_control.hide_timer.stop()
            return

        self.set_drop_indicator(DropIndicator.NONE)
        self.overlay_control.settle()

    def set_layout_drag(self, is_layout_drag: bool) -> None:
        # a signal goes to the widget, not to its part: Qt ends the connection
        # with it, as the cell closes
        self.overlay_control.set_layout_drag(is_layout_drag)

    @property
    def is_stopped(self) -> bool:
        return self._phase is CellPhase.STOPPED

    @property
    def _is_to_be_stopped(self) -> bool:
        return self.has_video and self.video_params.is_stopped

    def sync_cell_background(self) -> None:
        # HW vout is a native child. Filling this widget on expose paints
        # QPalette.Window (white) over the whole cell.
        fill = self.is_stopped
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, fill)
        self.setAutoFillBackground(fill)

    @property
    def is_playable(self) -> bool:
        return self._phase in {CellPhase.READY, CellPhase.STOPPED}

    @property
    def is_pausable(self) -> bool:
        """Playable, with something to play: not a still that stays, unless
        it is paused, to be played again (paused before it was to stay)."""

        if not self.is_playable:
            return False

        return not self.is_still or self.still.is_timed or self.is_paused

    @property
    def is_loading(self) -> bool:
        """Not up yet, whatever it waits for, nor stopped, nor failed."""

        return self._phase in UNDER_WAY

    @property
    def is_stoppable(self) -> bool:
        """Playing, or on its way to: loading, reconnecting, or failed and
        about to go on to the next item of its list."""

        return self.has_video and not self.is_stopped

    @only_initialized
    def time_changed(self, new_time: int) -> None:
        for part in self._parts:
            part.time_reported(new_time)

        is_wrapped = self.seek.is_wrapped(new_time)

        self.time = new_time

        is_seek_on_its_way = self.seek.follow(new_time)

        # Where a seek goes is the time while the player still says one from
        # before it, for the bar not to jump back; which says nothing about
        # the loop either.
        going_to_ms = self.seek.going_to_ms
        if going_to_ms is not None:
            self.time = going_to_ms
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
            self.ending.wrapped()
            return

        # 100ms headspace for slow callbacks
        if self.time < self.loop.start - 100:
            self.seek.to_loop_start()

        elif self.time > self.loop.end:
            self.ending.reach()

        else:
            self._tell_played_to()
            self.time_ahead.aim()

    def tell_load_started(self) -> None:
        """A load about to be made, for every part to hear of."""

        for part in self._parts:
            part.load_started()

    def tell_link_read(self) -> None:
        """What the site said of a link is the block's, for every part to
        hear of."""

        for part in self._parts:
            part.link_read()

    def tell_loaded(self) -> None:
        """The video is up, for every part to hear of."""

        for part in self._parts:
            part.loaded()

    def tell_seeking(self, seek_ms: int, is_viewers: bool) -> None:
        """A seek about to be made, for every part to hear of."""

        for part in self._parts:
            part.seeking(seek_ms, is_viewers)

    def reach_time(self, time_ms: int) -> None:
        """A mark reached between reports, the loop's end or one of a part's
        (see TimeAhead): what a report of the time would set off there, and
        nothing else of one. The time stays the player's, unless it seeks."""

        if not self.is_seekable or self.is_stopped or self.seek.is_on_its_way:
            return

        reported, self.time = self.time, time_ms

        if self.time > self.loop.end:
            self.ending.reach()
        else:
            self._tell_played_to()

        if not self.seek.is_on_its_way:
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

    def playback_status_changed(self, is_paused: bool) -> None:
        on_way, self._pause_on_its_way = self._pause_on_its_way, None

        self._is_state_change_in_progress = False
        self._in_progress_timer.stop()

        # asked for meanwhile: a hold's pause as it was set playing, a play
        # as it was let go before its pause landed
        wanted, self._wanted_pause = self._wanted_pause, None

        # Said otherwise than what was sent: lost, as a pause sent while a
        # load's play is still landing is (a held video loaded again), and
        # this the state before it. Sent again, once: a player that keeps
        # to its own stays as it says.
        is_lost = (
            wanted is None
            and on_way is not None
            and is_paused != on_way
            and not self._is_pause_asked_again
        )
        if is_lost:
            wanted = on_way

        # held, it says nothing of what the viewer wants; nor does what it is
        # about to be told otherwise of
        if self._holds:
            self.is_paused_change.emit(self.is_paused)
        else:
            self.take_pause(is_paused if wanted is None else wanted)

        self.still.follow_pause()
        self.rotation.follow_pause()

        if is_paused:
            self.buffering.stop()
        else:
            self.buffering.watch()
            # played from the tray, by a media key
            if self.ctx.is_video_decoding_stopped:
                self.set_video_decoding_stopped(True)

        if wanted is not None and wanted != is_paused:
            self._ask_player(wanted)
            self._is_pause_asked_again = is_lost

    def _call_off_all_to_come(self) -> None:
        """Stopped, nothing is left to start it again by itself: a reconnect
        counting down, a link still being resolved, a list being read, the next
        item of its list."""

        self.recovery.drop_retries()
        self.stream.stop_auto_reload()
        self.time_ahead.cancel()
        self.navigation.is_waiting_for_list_read = False
        if self.has_video:
            self.ctx.lists.stop_waiting(self.video_params.id)
        self.opening.stop_resolving()
        self.navigation.cancel_steps()

    @while_loading
    def stop_playback(self) -> None:
        if self.is_closing:
            return

        self._call_off_all_to_come()

        # nor as far as it got loading: played again, its steps start afresh
        self.status.load_stage = None

        # stopped by the viewer: out of the time it followed
        self.sync.drop()

        if self.has_video:
            self.video_params.current_position = 0
            self.video_params.loop_start = None
            self.video_params.loop_end = None
            self.loop_start_change.emit(0)
            self.loop_end_change.emit(100.0)

            # one that failed too: played from there, not left on Try Again
            # with its reason gone
            self.enter(CellPhase.STOPPED)

        self._set_playback_state(VideoInitialState.STOPPED)
        self.navigation.note_asked(VideoInitialState.STOPPED)

        # gone before the cell is painted as its player is let go
        self.video_status.hide()
        self._destroy_video_driver()
        self.overlay_control.offer()

    def _set_playback_state(self, state: VideoInitialState) -> None:
        if not self.has_video:
            return

        if self.video_params.playback_state == state:
            # VLC's status may already match the model (the initial PLAYING
            # state comes from session defaults before any VLC callback, and
            # snapshots can overwrite the model before the callback lands).
            # Still sync the overlay so the play/pause button isn't stuck.
            self.is_paused_change.emit(self.is_paused)
            if state is VideoInitialState.STOPPED:
                self.is_stopped_change.emit(True)
                self.overlay_control.offer()
            return

        self.video_params.playback_state = state
        self.is_paused_change.emit(self.is_paused)
        self.is_stopped_change.emit(self.is_stopped)
        was_filled = self.autoFillBackground()
        self.sync_cell_background()
        if self.is_stopped or was_filled:
            self.update()
        self.overlay_control.offer()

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
            self._call_off_all_to_come()
            self._take_snapshot_params(snapshot)
            self.enter(CellPhase.STOPPED)
            self._destroy_video_driver()
            self._present_stopped()
            return

        if not self.is_video_initialized:
            self._take_snapshot_params(snapshot)
            # to play or be paused as the snapshot has it, not as was asked
            # of the load it takes the place of
            self._forget_pause_sent()
            self.opening.stop_resolving()
            self.opening.start()
            return

        if self.video_tracks and _needs_deinterlace_reload(
            self,
            self.video_params,
            snapshot.deinterlace,
            snapshot.deinterlace_mode,
        ):
            # to play or be paused as it says, not as asked a moment before
            self._forget_pause_sent()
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

        # its loop first: a seek keeps to the one there is
        self.loop.put(snapshot.loop_start, snapshot.loop_end)
        self.seek.to(snapshot.current_position)
        self.set_rate(snapshot.rate, is_silent=True)

        self.stream.switch_quality(snapshot.stream_quality)
        self.stream.set_reload_timer(snapshot.auto_reload_timer_min)
        self.rotation.set_time(snapshot.play_time_sec)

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
            "play_time_sec": self.rotation.set_time,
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
        self.load = VideoLoad()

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
                self.opening.hold_shown_picture()

            self.reset()

        if self._is_to_be_stopped and not self.is_video_initialized:
            self.enter(CellPhase.STOPPED)
            self._present_stopped()
            return

        self.opening.start()
        # one that failed is loading again, or this video is
        self.is_meant_to_play_change.emit()

    def present_waiting(self) -> None:
        """The cell there at once, saying so while the list it is to play
        is read: a channel list from a provider can take a minute."""

        self.enter(CellPhase.WAITING)
        self._present_unloaded("processing", translate("Lists", "Reading the list…"))

        self.status.load_steps = (LoadStage.LIST, LoadStage.VIDEO)
        self.status.show_stage(LoadStage.LIST, translate("Lists", "Reading the list…"))

    def present_gone_file(self) -> None:
        """The file the cell is on gone, and its list not read again to go
        on along: the cell says so."""

        self.enter(CellPhase.FAILED)
        self._present_unloaded("error", translate("Lists", "File not found"))
        self.is_meant_to_play_change.emit()

    def _present_unloaded(self, status: str, text: str) -> None:
        self.status.show(status)
        self.status.set_text(text)

        self._ensure_default_title()
        self.refresh_title()
        self.color = self.video_params.color.as_hex()

    def _present_stopped(self) -> None:
        self.ensure_title()

        self.color = self.video_params.color.as_hex()
        self.is_audio_present_change.emit(False)
        self.is_paused_change.emit(True)
        self.is_stopped_change.emit(True)
        self.video_status.hide()
        self.sync_cell_background()
        self.update()
        self.overlay_control.offer()

    def load_and_play(self) -> None:
        """One stopped played, or the reload counted down to made now."""

        if self._phase not in {CellPhase.STOPPED, CellPhase.RECONNECTING}:
            return

        # to play should the file stay
        if self.is_file_let_go:
            self.enter(CellPhase.WAITING)
            self.take_pause(False)
            self._show_load_start()
            return

        self.enter(CellPhase.LOADING)

        self._is_state_change_in_progress = True
        self._pause_on_its_way = bool(self._holds)
        self._is_pause_asked_again = False
        self._in_progress_timer.start()
        self._set_playback_state(VideoInitialState.PLAYING)
        self.status.show("processing")
        self.opening.start()

    def take_picture_shape(self, shape: float) -> None:
        if shape == self.picture_shape:
            return

        self.picture_shape = shape
        self.picture_shape_change.emit()
        # whether its tile is its shape, on its button, though the grid may
        # not be laid out again for it
        self.cell_size.forget_steps()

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
        if self.is_live and self.is_paused:
            self.reload()
            return

        self.send_transform(transform)

    def send_transform(self, transform: VideoTransform) -> None:
        self.video_driver.set_transform(transform)

        # the view synced to, worked out again for the picture turned, as it
        # is for one opened
        self.view.follow_synced()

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
            self.overlay_control.sync_mark_state()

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

    def set_pause(self, paused: bool, is_viewers: bool = True) -> None:
        """Play or pause, said of the next video too if it is on its way; not
        where the viewer did not ask for it, the video come to its end."""

        if is_viewers:
            self.navigation.note_asked(
                VideoInitialState.PAUSED if paused else VideoInitialState.PLAYING
            )

        # with the window minimized, by the media keys; one out of sight in
        # Single Mode is to play once it is seen
        if not paused:
            self.let_go(CellHold.AWAY)

        # held out of the time it follows, it plays once back in it
        if self.sync.is_held:
            self.sync.note_pause(paused)
            return

        self.set_own_pause(paused)

    @property
    def holds(self) -> frozenset[CellHold]:
        return frozenset(self._holds)

    def hold(self, *holds: CellHold) -> None:
        """Paused by the app for a while, till let go of by every one that
        holds it. What the viewer wants of it, before or meanwhile, is kept,
        and what it does then."""

        # with no video yet, it is opened so
        if self._holds or not holds or not self.has_video:
            self._holds.update(holds)
            return

        self.take_pause_sent()
        is_paused = self.video_params.is_paused
        self._holds.update(holds)

        if not is_paused:
            self._ask_player(True)

        self.is_paused_change.emit(self.is_paused)

    def let_go(self, *holds: CellHold) -> None:
        """No longer held for these: playing, if nothing else holds it and
        the viewer wants it to."""

        if self._holds.isdisjoint(holds):
            return

        self._holds.difference_update(holds)

        if self._holds:
            return

        if not self.video_params.is_paused:
            self._ask_player(False)

        self.is_paused_change.emit(self.is_paused)

    @property
    def is_paused(self) -> bool:
        """Standing still, or to be once it is up: as the viewer wants it,
        which is what its video says, or held."""

        return bool(self._holds) or self.video_params.is_paused

    @property
    def is_pause_wanted(self) -> bool:
        """Paused, or about to be, but for what holds it."""

        return self.video_params.is_paused if self._holds else self.is_paused_soon

    @property
    def is_paused_soon(self) -> bool:
        """Paused, or about to be: held; else the last asked for, waiting its
        turn; else the play or pause on its way (a load to play among them);
        else as it is."""

        if self._holds:
            return True

        if self._wanted_pause is not None:
            return self._wanted_pause

        if self._pause_on_its_way is not None:
            return self._pause_on_its_way

        return self.video_params.is_paused

    @property
    def video_to_keep(self) -> Video:
        """Its video as it is saved, to be opened again: playing where only
        Sync has it paused until its start, for its hold is not kept to let it
        go. Not at its end: played there, it would go on to what comes after."""

        if self.sync.is_waiting_to_play and not self.is_stopped:
            return self.video_params.model_copy(
                update={"playback_state": VideoInitialState.PLAYING}
            )

        return self.video_params

    @property
    def is_meant_to_play(self) -> bool:
        """Playing, or held out of the time it follows to play once let go:
        paused or played again with the others playing. Not one that failed,
        unless about to play the next item of its list; nor one the app holds
        for a while."""

        if self.is_error:
            return self.recovery.is_skip_counting and not self.is_paused

        if self.sync.is_held:
            return not (self._holds or self.sync.is_paused_after)

        return not self.is_paused

    def set_own_pause(self, paused: bool) -> None:
        """Play or pause, held out of the time it follows or not. Asked
        while one is on its way, sent once it has landed: the last asked
        for wins."""

        match self._phase:
            case CellPhase.STOPPED:
                if not paused:
                    self.load_and_play()

            case CellPhase.RECONNECTING:
                if paused:
                    self.take_pause(True)
                else:
                    self.load_and_play()

            case CellPhase.WAITING:
                self.take_pause(paused)

            case CellPhase.LOADING:
                # said to the player once it is up: a load begun over the one
                # under way would lose it
                if paused != self.video_params.is_paused:
                    if not self._holds:
                        self._wanted_pause = paused
                    self.take_pause(paused)

            case CellPhase.FAILED:
                # left as it is, not tried again: said of the next item of its
                # list, or of a reload the viewer makes
                if self.recovery.is_skip_counting or not paused:
                    self.take_pause(paused)

            case CellPhase.READY:
                # held, its player is paused already, and stays so
                if self._holds:
                    self.take_pause(paused)
                else:
                    self._pause_player(paused)

    def _ask_player(self, paused: bool) -> None:
        """The player told, whatever the viewer wants: now, or once it is up
        or has done what it was told before."""

        if self._phase is CellPhase.LOADING or (
            self._phase is CellPhase.READY and self._is_state_change_in_progress
        ):
            self._wanted_pause = paused
        elif self._phase is CellPhase.READY:
            self._send_pause(paused)

    def _pause_player(self, paused: bool) -> None:
        if self._is_state_change_in_progress:
            self._wanted_pause = paused
            return

        self._wanted_pause = None

        if self.video_params.is_paused == paused:
            return

        self._send_pause(paused)

    def _send_pause(self, paused: bool) -> None:
        # the last word: not what was to be sent once its load was up
        self._wanted_pause = None

        self._is_state_change_in_progress = True
        self._pause_on_its_way = paused
        self._is_pause_asked_again = False
        self._in_progress_timer.start()

        # reports stop while it's paused, and come again from scratch
        self.time_ahead.forget_reports()
        self.video_driver.set_pause(paused)

    def take_pause(self, paused: bool) -> None:
        """What it is to do once loaded, should this load fail and be tried
        again too."""

        self._set_playback_state(
            VideoInitialState.PAUSED if paused else VideoInitialState.PLAYING
        )

    def take_pause_sent(self) -> None:
        """What was asked for last, though its player is yet to say it does:
        about to be let go, or held, it may never, or say it of the hold."""

        if self._phase is CellPhase.READY:
            self.take_pause(self.is_pause_wanted)

    def play_pause(self) -> None:
        """Play or pause as the viewer asked, the others following where
        playing and pausing is synced (see VideoBlocksManager)."""

        if self._is_state_change_in_progress:
            return

        # a click on a picture that stays; a cell loading or failed still
        # takes it, for the others to follow: a failed one stays as it is
        if self.is_still and not self.is_pausable:
            return

        is_paused = not self.is_paused

        # the viewer's own, out of the time it follows or not, held or not
        self.sync.drop()
        self.let_go(*CellHold)
        self.set_pause(is_paused)

        self.sync_pause.emit(is_paused)

    def same_video(self) -> Callable[[], bool]:
        """Asked later, whether the cell is still there, with the video it has
        now. One on its list twice is another the second time; an item given
        a new link, its list read again, is the same one."""

        def playing() -> VideoURI | int | None:
            if self.is_closing or not self.has_video:
                return None

            item = self.navigation.held_item
            return self.video_params.uri if item is None else item.key

        before = playing()

        return lambda: before is not None and playing() == before

    def ask(
        self, question: Callable[[], AnswerT | None], is_of_cell: bool = False
    ) -> AnswerT | None:
        """What the viewer answers in a window opened over the player, which
        plays on under it: None once the video asked about is gone, closed or
        another in its place, as for Cancel. Held in its cell at its end
        meanwhile (see EndingControl.hold_for_questions).

        is_of_cell: the answer is a setting of the cell's, which every video
        put in it goes by: only its closing is the end of it."""

        if is_of_cell:
            answer = question()
            return None if self.is_closing else answer

        is_same = self.same_video()

        self._questions += 1
        try:
            answer = question()
        finally:
            self._questions -= 1

        return answer if is_same() else None

    @property
    def is_asking(self) -> bool:
        """A question about its video is open."""

        return self._questions > 0

    def rename(self) -> None:
        cur_title = self.title or ""
        default_title = self._default_title or ""
        color = self.video_params.color.as_rgb_tuple(alpha=False)

        new_data = self.ask(
            lambda: self.ctx.dialogs.ask_video_name(
                self.parent(),
                cur_title,
                default_name=default_title,
                # three without the alpha
                color=cast("tuple[int, int, int]", color),
            )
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
