from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

from PyQt6.QtCore import QEvent, QMimeData, QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QCursor,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QKeyEvent,
    QMouseEvent,
    QWindow,
)
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.dialogs.excepthook import dragging
from gridplayer.models.media_list import MediaList, as_path
from gridplayer.models.video import Video, VideoBlockMime
from gridplayer.params import env
from gridplayer.params.keymap import drop_switch_modifier
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.drag_n_drop import drop_is_replace, query_drop_modifiers
from gridplayer.utils.drop_zone import (
    DropIndicator,
    DropZone,
    adds_to_list,
    indicator_for,
    is_gone,
    zone_at,
)
from gridplayer.utils.media_lists.files import (
    cell_mime_data,
    extract_mime_list,
    extract_mime_uris,
    extract_mime_video,
    get_playlist_path,
    mime_has_video,
)
from gridplayer.utils.qt import is_modal_open
from gridplayer.widgets.empty_cell import EmptyCell
from gridplayer.widgets.video_block import VideoBlock

# X11 XDND Enter is a later client message, not already queued. timer(0)
# ends drag UI (and overlay input passthrough) before the player gets Enter.
# KWin then drops onto a window Qt is no longer tracking — no XdndFinished,
# Dolphin keeps the + cursor, and this process never accepts another drop.
_DRAG_LEAVE_GRACE_MS = 250 if env.IS_LINUX else 0


class DragNDropManager(ManagerBase):
    name = "drag_n_drop"

    playlist_dropped = pyqtSignal(Path)
    set_drag_ui = pyqtSignal(bool)

    connections = (
        ("playlist_dropped", "playlist.load_playlist_file"),
        ("set_drag_ui", "video_blocks.cmd_set_drag_ui"),
        ("set_drag_ui", "window_state.activate_window"),
        ("set_drag_ui", "active_block.update_active_under_mouse"),
        ("video_blocks.videos_removed", "forget_closed"),
    )

    event_filters = (
        # the whole app's: Linux in-window drag is a fake drag (KWin cursor +
        # GNOME modifiers)
        EventFilter(FilterScope.APP, 60),
        EventFilter(FilterScope.PLAYER, 40),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._drag_start_position: QPoint | None = None

        self._is_fake_drag_active = False
        self._is_swallow_click_after_fake_drag = False

        self._drop_block: VideoBlock | EmptyCell | None = None
        self._drop_zone: DropZone | None = None
        self._drop_is_internal = False
        self._drop_is_replace = False
        self._drop_is_add_to_list = False
        self._source_block: VideoBlock | None = None

        # the cell of this player dragged last, by its id: closed by now, it
        # is still not one from another player
        self._dragged_id: str | None = None

        # Overlay Tool windows (and overlay ↔ player) emit DragLeave before
        # the next target's DragEnter. End drag UI on the next tick so a
        # cancel / leave-window still resets chrome and glyphs.
        self._drag_leave_timer = QTimer(self)
        self._drag_leave_timer.setSingleShot(True)
        self._drag_leave_timer.timeout.connect(self._end_drag_ui_after_leave)

    def forget_press(self) -> None:
        """The press taken for something else dragged, a tile or a line
        between cells: no drag of a video from it, the button still held
        once that is over."""

        self._drag_start_position = None

    def forget_closed(self, closed: list[VideoBlock]) -> None:
        """The cell dragged can close in the middle of it, its video over: it's
        to be deleted. The one under the pointer too, see is_gone."""

        if self._source_block not in closed:
            return

        self._source_block = None

        # one of Qt's own goes on till let go of, with nothing to drop
        if self._is_fake_drag_active:
            # the button is still held
            self._is_swallow_click_after_fake_drag = True
            self._cancel_fake_drag()

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.MouseMove: self.mouseMoveEvent,
            QEvent.Type.MouseButtonPress: self.mousePressEvent,
            QEvent.Type.MouseButtonRelease: self.mouseReleaseEvent,
            QEvent.Type.KeyPress: self.keyPressEvent,
            QEvent.Type.KeyRelease: self.keyReleaseEvent,
            QEvent.Type.ShortcutOverride: self.shortcutOverrideEvent,
            QEvent.Type.ApplicationDeactivate: self.applicationDeactivateEvent,
            QEvent.Type.DragEnter: self.dragEnterEvent,
            QEvent.Type.Drop: self.dropEvent,
            QEvent.Type.DragMove: self.dragMoveEvent,
            QEvent.Type.DragLeave: self.dragLeaveEvent,
        }

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        # the List window over a video: a press there is no drag of the video,
        # nor the player to bring to the front, and rows dropped there are
        # the list's
        if event.type() in self.event_map and self.is_elsewhere(event_object):
            return False

        return super().eventFilter(event_object, event)

    # --- start drag (mouse) ---

    def mousePressEvent(self, event: QMouseEvent) -> bool | None:
        if self._is_fake_drag_active:
            return True

        self._is_swallow_click_after_fake_drag = False

        if is_modal_open():
            self._drag_start_position = None
            return

        vb_under_mouse = self._app.active_block.get_video_block_under_mouse()
        if vb_under_mouse is None:
            self._drag_start_position = None
            return

        # Overlay Tool windows eat X11 focus. Activate the player so Shift
        # is delivered if the click started while another app was focused.
        self._app.window_state.activate_window()

        if event.button() != Qt.MouseButton.LeftButton:
            return

        # dragging the picture about instead, see PanManager (a selection
        # to zoom to has taken its press before this, see ZoomSelectManager)
        if self._app.pan.is_pan_press(event):
            self._drag_start_position = None
            return

        # on the screen: each event is seen at the window it comes to and at
        # the widget it goes on to, and each has its own position in them
        self._drag_start_position = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event: QMouseEvent) -> bool | None:
        if is_modal_open():
            self._drag_start_position = None
            self._cancel_fake_drag()
            return

        if self._is_fake_drag_active:
            self._update_drop_target(QCursor.pos(), is_internal=True)
            return True

        if not self._is_drag_started(event):
            return

        # Native QDrag on xcb/XWayland freezes modifiers (pointer grab) and
        # GNOME does not forward keys to an unfocused X11 window.
        if env.IS_LINUX and not Settings().get("internal/force_native_drag_events"):
            self._start_fake_drag()
            return True

        source = self._app.active_block.block
        drag = self._make_qdrag(source)
        if drag is not None:
            self._ensure_drag_ui()
            self._set_source(source)
            with dragging():
                drag.exec()
            self._end_drag_ui()

    def mouseReleaseEvent(self, event: QMouseEvent) -> bool | None:
        if event.button() != Qt.MouseButton.LeftButton:
            return None

        # a drag only from the press it is let go of, and none after
        self._drag_start_position = None

        if not self._is_fake_drag_active:
            return None

        self._finish_fake_drag()

    def _is_drag_started(self, event: QMouseEvent) -> bool:
        # one video, or one big and a strip: no grid to move it about in,
        # and none dragged out to another window either (it would be one
        # drag here, another there). Files dropped from outside are still
        # added, Single Mode left for the grid they go into
        if is_modal_open() or self._app.single_mode.is_on:
            return False

        # in Free Tiles, a press on a tile is the tile's until the pointer
        # goes far enough to move it (see FreeTilesManager)
        if self._app.free_tiles.is_tile_pressed():
            return False

        if not event.buttons() & Qt.MouseButton.LeftButton:
            return False

        if self._drag_start_position is None:
            return False

        drag_distance = (
            event.globalPosition().toPoint() - self._drag_start_position
        ).manhattanLength()
        if drag_distance < QApplication.startDragDistance():
            return False

        return self._app.active_block.block is not None

    def _make_qdrag(self, block: VideoBlock | None) -> QDrag | None:
        if block is None:
            return None

        self._drag_start_position = None
        dragged = block.drag_data
        self._dragged_id = dragged.id
        drag = QDrag(self.parent())
        drag.setMimeData(cell_mime_data(dragged, block.media_list))
        return drag

    # --- Fake drag (Linux xcb / XWayland) ---
    # KWin forbids the native QDrag cursor. GNOME/XWayland also swallows
    # modifier keys during QDrag.exec(). Remove when native Wayland is an option.

    def _start_fake_drag(self) -> None:
        block = self._app.active_block.block
        if block is None:
            return

        self._is_fake_drag_active = True
        self._drag_start_position = None
        QApplication.setOverrideCursor(Qt.CursorShape.ClosedHandCursor)
        self._ensure_drag_ui()
        self._set_source(block)
        self._update_drop_target(QCursor.pos(), is_internal=True)

    def _finish_fake_drag(self) -> None:
        src = self._source_block
        dst = self._drop_block
        zone = self._drop_zone
        is_replace = self._drop_is_replace

        self._cancel_fake_drag()

        # a cell of this player, moved within it
        if src:
            self._drop_on_layout([], src, dst, zone, is_replace)

        self._is_swallow_click_after_fake_drag = True

    def _cancel_fake_drag(self) -> None:
        if self._is_fake_drag_active and QApplication.overrideCursor() is not None:
            QApplication.restoreOverrideCursor()

        self._is_fake_drag_active = False
        self._end_drag_ui()

    def handle_fake_drag_click(self, event: QEvent) -> bool:
        if not (
            self._is_swallow_click_after_fake_drag
            and event.type() == QEvent.Type.MouseButtonRelease
            # by its type: PyQt may give it as the object of another (#349)
            and cast("QMouseEvent", event).button() == Qt.MouseButton.LeftButton
        ):
            return False

        self._is_swallow_click_after_fake_drag = False
        return True

    def shortcutOverrideEvent(self, event: QKeyEvent) -> bool | None:
        if not self._is_fake_drag_active:
            return None

        # Avoid play/pause if canceled while cursor was over video
        self._is_swallow_click_after_fake_drag = True
        self._update_drop_target(QCursor.pos(), is_internal=True)
        event.accept()
        return True

    def keyPressEvent(self, event: QKeyEvent) -> bool | None:
        if not self._is_fake_drag_active:
            return None

        if event.key() == Qt.Key.Key_Escape:
            self._cancel_fake_drag()
            return True

        self._update_drop_target(QCursor.pos(), is_internal=True)
        return True

    def keyReleaseEvent(self, event: QKeyEvent) -> bool | None:
        if not self._is_fake_drag_active:
            return None

        self._update_drop_target(QCursor.pos(), is_internal=True)
        return True

    def applicationDeactivateEvent(self) -> bool | None:
        # Overlay Tool windows deactivate the player on X11 HW overlays.
        # Swallow that so chrome does not flicker; do not cancel the drag
        # (hide/show of those windows would loop).
        if self._ctx.is_drag_ui:
            return True

    # --- Qt DND ---

    def dragEnterEvent(
        self, event: QDragEnterEvent, event_object: QObject | None
    ) -> bool:
        self._drag_leave_timer.stop()

        if not self._accept_drag(event):
            return False

        self._ensure_drag_ui()
        self._keep_player_active()
        self._set_source(self._local_block_from_event(event))
        self._update_drop_target_from_event(event, event_object)
        return True

    def dragMoveEvent(
        self, event: QDragMoveEvent, event_object: QObject | None
    ) -> None:
        self._drag_leave_timer.stop()

        if not self._accept_drag(event):
            self._clear_hover()
            return

        self._ensure_drag_ui()
        self._keep_player_active()
        self._set_source(self._local_block_from_event(event))
        self._update_drop_target_from_event(event, event_object)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        if (
            self._is_fake_drag_active
            or self._drop_is_internal
            or not self._ctx.is_drag_ui
        ):
            return

        self._drag_leave_timer.start(_DRAG_LEAVE_GRACE_MS)

    def dropEvent(self, event: QDropEvent, event_object: QObject | None) -> bool:
        self._drag_leave_timer.stop()

        self._update_drop_target_from_event(event, event_object)
        dst = self._drop_block
        zone = self._drop_zone
        is_replace = self._drop_is_replace

        drop_files = extract_mime_uris(event.mimeData())
        drop_video, drop_list = self._dropped_video(event.mimeData())

        # Always accept so Qt sends XdndFinished. Rejecting from a filter
        # without that leaves Dolphin and QXcbDrag stuck until restart.
        event.acceptProposedAction()
        QTimer.singleShot(
            0,
            lambda: self._finish_drop(
                drop_files, drop_video, drop_list, dst, zone, is_replace
            ),
        )
        return True

    def _finish_drop(
        self,
        drop_files: list[str],
        drop_video: VideoBlockMime | None,
        drop_list: MediaList | None,
        dst: QWidget | None,
        zone: DropZone | None,
        is_replace: bool,
    ) -> None:
        self._end_drag_ui()

        if drop_files:
            self._drop_files(drop_files, is_replace, dst=dst, zone=zone)
            return

        if drop_video:
            self._drop_video_block(drop_video, drop_list, dst, zone, is_replace)

    def _accept_drag(self, event: QDropEvent) -> bool:
        drag_data = event.mimeData()
        if not extract_mime_uris(drag_data) and not mime_has_video(drag_data):
            return False

        video = extract_mime_video(drag_data)
        if video is not None and self._is_own_closed(video):
            return False

        event.acceptProposedAction()
        return True

    def _is_own_closed(self, dragged: VideoBlockMime) -> bool:
        """Whether what is dragged is a cell of this player that closed
        meanwhile."""

        return (
            dragged.id == self._dragged_id
            and self._ctx.video_blocks.by_id(dragged.id) is None
        )

    def _dropped_video(
        self, mime_data: QMimeData
    ) -> tuple[VideoBlockMime | None, MediaList | None]:
        """The cell dropped, and the list it plays from where it came from
        another player: asked for only then, a channel list being large."""

        drop_video = extract_mime_video(mime_data)

        if drop_video is None or self._ctx.video_blocks.by_id(drop_video.id):
            return drop_video, None

        return drop_video, extract_mime_list(mime_data)

    def _local_block_from_event(self, event: QDropEvent) -> VideoBlock | None:
        drag_video = extract_mime_video(event.mimeData())
        if not drag_video:
            return None
        return self._ctx.video_blocks.by_id(drag_video.id)

    # --- apply drop ---

    def _drop_on_layout(
        self,
        videos: list[Video],
        src_block: VideoBlock | None,
        dst: QWidget | None,
        zone: DropZone | None,
        is_replace: bool,
    ) -> None:
        self._app.grid.cmd_layout_drop(videos, src_block, dst, zone, is_replace)
        if videos:
            self._app.recent_list.add_recent_videos(videos)
        self._app.window_state.activate_window()

    def _drop_files(
        self,
        drop_files: list[str],
        is_replace: bool,
        dst: QWidget | None = None,
        zone: DropZone | None = None,
    ) -> None:
        playlist = get_playlist_path(drop_files)

        if playlist:
            self.playlist_dropped.emit(playlist)
            return

        # read first where it is a folder or a list, and put into cells the
        # way the playlist says, or the viewer picks
        self._app.add_videos.add_media(drop_files, drop=(dst, zone, is_replace))

    def _drop_video_block(
        self,
        dropped_video: VideoBlockMime,
        dropped_list: MediaList | None,
        dst: QWidget | None,
        zone: DropZone | None,
        is_replace: bool,
    ) -> None:
        src_video = self._ctx.video_blocks.by_id(dropped_video.id)

        if src_video:
            self._drop_on_layout([], src_video, dst, zone, is_replace)
            return

        if self._is_own_closed(dropped_video):
            return

        self._log.debug("Dropped video from another instance")

        video = dropped_video.video

        # a file comes over as its path in text, as a link would
        video.uri = as_path(video.uri)

        # the list it plays from comes along, there before the cell is: it
        # finds its list as it opens. Under an id of its own, if this
        # player has one with the same id that is another list by now
        if dropped_list is not None:
            video.list_id = self._ctx.lists.add(dropped_list).id

        self._drop_on_layout([video], None, dst, zone, is_replace)

        # kept by the playlist apart from the video, they come along beside
        # it, once it is in: a full grid turns it away
        if self._ctx.video_blocks.by_video_id(video.id) is not None:
            self._ctx.bookmarks.add(video.uri, video.id, dropped_video.bookmarks)
        elif dropped_list is not None:
            # and its list with it, no cell left to play from it
            self._ctx.lists.drop_if_untaken(video.list_id)

    # --- hover / source glyphs ---

    def _ensure_drag_ui(self) -> None:
        if not self._ctx.is_drag_ui:
            self.set_drag_ui.emit(True)

    def _keep_player_active(self) -> None:
        # Overlay Tool windows are the XDND target in HW mode. KWin treats
        # that as a focus change; GNOME keeps focus at the drag origin.
        if env.IS_KDE:
            self._app.window_state.activate_window()

    def _is_replace(self, is_internal: bool, event: QDropEvent | None = None) -> bool:
        action_key = (
            "playlist/drop_action_internal"
            if is_internal
            else "playlist/drop_action_external"
        )
        session = PlaylistSettings()
        return drop_is_replace(
            query_drop_modifiers(event),
            session.get(action_key),
            drop_switch_modifier(),
        )

    def _end_drag_ui_after_leave(self) -> None:
        if self._is_fake_drag_active:
            return

        # Overlay Tool windows are 0-alpha click-through except the glyph, so
        # crossing the circle (or another overlay) is Leave then Enter. Do not
        # tear down drag UI while the pointer is still over the player.
        # Skip on Linux: QCursor.pos() is stale during X11 XDND.
        if self._is_pointer_over_player():
            return

        self._end_drag_ui()

    def _is_pointer_over_player(self) -> bool:
        if env.IS_LINUX:
            return False

        player = self.parent()
        if player is None:
            return False

        # gone on to the List window over it
        if self.is_elsewhere_at(QCursor.pos()):
            return False

        return player.rect().contains(player.mapFromGlobal(QCursor.pos()))

    def _end_drag_ui(self) -> None:
        self._drag_leave_timer.stop()

        self._clear_hover()
        self._set_source(None)

        if not self._ctx.is_drag_ui:
            return

        self.set_drag_ui.emit(False)

    def _update_drop_target_from_event(
        self, event: QDropEvent, event_object: QObject | None
    ) -> None:
        # the window it comes to first, then the widget
        if not isinstance(event_object, (QWidget, QWindow)):
            return

        # event.position() + mapToGlobal: QCursor.pos() is stale during X11 XDND
        self._update_drop_target(
            event_object.mapToGlobal(event.position().toPoint()),
            is_internal=self._local_block_from_event(event) is not None,
            event=event,
        )

    def _update_drop_target(
        self, global_pos: QPoint, is_internal: bool, event: QDropEvent | None = None
    ) -> None:
        block, zone = self._hover_at(global_pos)

        if getattr(block, "is_empty_cell", False):
            is_replace = False
        else:
            is_replace = self._is_replace(is_internal, event)

        # Only swap with empty cells on internal drag
        if is_internal and getattr(block, "is_empty_cell", False):
            zone = DropZone.CENTER

        # files, not a cell from another player, going on the cell's list
        is_add_to_list = (
            event is not None
            and not is_internal
            and not mime_has_video(event.mimeData())
            and adds_to_list(block, zone, is_replace)
        )

        self._set_hover(block, zone, is_internal, is_replace, is_add_to_list)

    def _hover_at(
        self, global_pos: QPoint
    ) -> tuple[VideoBlock | EmptyCell | None, DropZone | None]:
        block = self._app.grid.get_cell_at(global_pos)
        if block is None:
            return None, None

        local = block.mapFromGlobal(global_pos)
        zone = zone_at(
            local.x(),
            local.y(),
            block.width(),
            block.height(),
            self._app.grid.grid_drop_mode(),
        )
        return block, zone

    def _set_hover(
        self,
        block: VideoBlock | EmptyCell | None,
        zone: DropZone | None,
        is_internal: bool,
        is_replace: bool,
        is_add_to_list: bool,
    ) -> None:
        is_nothing_changed = (
            self._drop_block is block
            and self._drop_zone is zone
            and self._drop_is_internal is is_internal
            and self._drop_is_replace is is_replace
            and self._drop_is_add_to_list is is_add_to_list
        )

        if is_nothing_changed:
            return

        self._clear_hover_indicator_if_not(block)
        self._drop_block = block
        self._drop_zone = zone
        self._drop_is_internal = is_internal
        self._drop_is_replace = is_replace
        self._drop_is_add_to_list = is_add_to_list

        if block is not None and block is not self._source_block:
            block.set_drop_indicator(
                indicator_for(
                    zone,
                    is_internal,
                    self._app.grid.grid_drop_mode(),
                    is_replace=is_replace,
                    is_add_to_list=is_add_to_list,
                )
            )

    def _set_source(self, source: VideoBlock | None) -> None:
        if source is self._source_block:
            return

        if self._source_block is not None:
            self._source_block.set_drop_indicator(DropIndicator.NONE)

        self._source_block = source
        if source is not None:
            source.set_drop_indicator(DropIndicator.SOURCE)

    def _clear_hover(self) -> None:
        self._clear_hover_indicator_if_not(None)
        self._drop_block = None
        self._drop_zone = None
        self._drop_is_internal = False
        self._drop_is_replace = False
        self._drop_is_add_to_list = False

    def _clear_hover_indicator_if_not(
        self, block: VideoBlock | EmptyCell | None
    ) -> None:
        if (
            self._drop_block is not None
            and self._drop_block is not block
            and self._drop_block is not self._source_block
            and not is_gone(self._drop_block)
        ):
            self._drop_block.set_drop_indicator(DropIndicator.NONE)
