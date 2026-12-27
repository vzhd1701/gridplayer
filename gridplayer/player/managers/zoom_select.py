import contextlib
from collections.abc import Callable, Mapping
from typing import Any, cast

from PyQt6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt
from PyQt6.QtGui import QContextMenuEvent, QCursor, QKeyEvent, QMouseEvent, QWindow
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.params.action_ids import GESTURE_ZOOM_SELECT
from gridplayer.params.keymap import is_gesture_press
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.utils.qt import is_modal_open
from gridplayer.widgets.video_block import VideoBlock


class ZoomSelectManager(ManagerBase):
    """Zooming in on a part of a video's picture, selected with the mouse.

    A drag over the picture with one of the drags it is set to in the
    keymap, the left button with Ctrl by default; or the next left drag
    after Zoom to Selection is picked, whatever is held. Let go of, the part dragged over is fitted into the cell, in its
    middle (see ViewControl.zoom_to_selection).

    The press is taken here, and the moves after it, before a drag would
    move the video to another cell or the picture about. A click with no
    drag is still a click, for the keymap to have, unless Zoom to Selection
    was picked for it. Esc and the right button let go of a selection, and
    of one picked for.
    """

    name = "zoom_select"

    event_filters = (
        # takes its press before a drag would move the video, or the picture
        EventFilter(FilterScope.APP, 50),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._block: VideoBlock | None = None
        self._button = Qt.MouseButton.LeftButton
        self._press_pos: QPoint | None = None
        self._is_selecting = False

        # picked from the menu: the next left drag over a video selects
        self._is_armed = False
        self._is_cursor_set = False
        # the video saying how to, the one the pointer was last over
        self._hinted: VideoBlock | None = None

        # the releases, and the menu, of buttons a selection was let go of
        # with or while they were held, which are nothing else's either
        self._swallowed_buttons: set[Qt.MouseButton] = set()
        self._is_context_menu_swallowed = False

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "arm": self.arm,
        }

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.MouseButtonPress: self.mouse_press,
            QEvent.Type.MouseMove: self.widget_move,
            QEvent.Type.MouseButtonRelease: self.mouse_release,
            QEvent.Type.ShortcutOverride: self.shortcut_override,
            QEvent.Type.KeyPress: self.key_press,
            QEvent.Type.ContextMenu: self.context_menu,
        }

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        if isinstance(event_object, QWindow):
            return self._window_event(event)

        return super().eventFilter(event_object, event)

    def _window_event(self, event: QEvent) -> bool:
        """A mouse event as it comes to a window, before Qt picks a widget.

        The moves while a button pressed for a selection is held are taken
        here, the selection's: a drag of the video would take them, from the
        press it has seen here before the widget's (see DragNDropManager).

        The release is seen to here, the widget pressed on may be gone from
        under it by then (the overlay's chrome, hidden for the selecting),
        and Qt hands it to none. It goes on all the same: taken here, Qt
        would never let go of that widget (see PanManager), and where it
        does reach one, it is nothing of that one's (see mouse_release).
        """

        if event.type() not in {QEvent.Type.MouseButtonRelease, QEvent.Type.MouseMove}:
            return False

        # by its type: PyQt may give it as the object of another (#349)
        event = cast("QMouseEvent", event)

        if event.type() == QEvent.Type.MouseButtonRelease:
            self.window_release(event)
            return False

        if self._block is not None:
            return self.mouse_move(event) is True

        if self._is_armed:
            self._hint_under_pointer()

        # one let go of while it was held
        return self._is_swallowed_held(event)

    def widget_move(self, event: QMouseEvent) -> bool | None:
        """A move as it comes to a widget, after the window has had it.

        Those of a selection were taken at the window (see _window_event).
        What comes here meanwhile is Qt's own: a move with no button held,
        made up to say the pointer has left a widget hidden from under it,
        such as the overlay's chrome as the selecting starts. Taken for a
        release, it would end the selection there and then.
        """

        if self._block is not None or self._is_swallowed_held(event):
            return True

        return None

    def arm(self) -> None:
        """Have the next left drag over a video select a part to zoom to.

        Picked again before that, it is not to after all.
        """

        if self._is_armed:
            self._stop()
            return

        if self._block is not None:
            return

        self._is_armed = True
        self._set_cursor()

        self._hint(self._app.active_block.block)

    def mouse_press(
        self, event: QMouseEvent, event_object: QObject | None
    ) -> bool | None:
        self._is_context_menu_swallowed = False

        # pressed again, or not held now, a button was let go of before,
        # wherever its release went
        self._swallowed_buttons = {
            button
            for button in self._swallowed_buttons
            if button != event.button() and event.buttons() & button
        }

        if self._block is not None:
            # seen again on the way up to the cell, see OverlayBlockChild
            if event.button() == self._button:
                return True

            # another button let go of it, the right one with no menu
            self._cancel(event.button())
            return True

        if self._is_armed:
            return self._armed_press(event, event_object)

        block = self._trigger_block(event, event_object)

        if block is None:
            return None

        self._start(block, event.button())

        return True

    def mouse_move(self, event: QMouseEvent) -> bool | None:
        if self._block is None or self._press_pos is None:
            return None

        if not event.buttons() & self._button:
            # let go of somewhere the release never came from
            self._stop()
            return None

        if not self._is_selecting:
            moved = QCursor.pos() - self._press_pos

            # still a click, if it is let go of here
            if moved.manhattanLength() < QApplication.startDragDistance():
                return True

            self._is_selecting = True
            self._set_cursor()

        self._block.view.show_zoom_selection(self._selection())

        # the outline says it all now
        self._unhint()

        return True

    def window_release(self, event: QMouseEvent) -> None:
        """Zoom to the selection let go of; see _window_event."""

        if self._block is None or event.button() != self._button:
            return

        block = self._block
        was_selecting, was_armed = self._is_selecting, self._is_armed
        selection = self._selection() if was_selecting else QRect()

        self._stop()

        # not a click on the video either, unless it is one with a key held
        # that was never dragged, for the keymap to have
        if was_selecting or was_armed:
            self._swallowed_buttons.add(event.button())

        if not selection.isEmpty():
            block.manual_view("view.zoom_to_selection", selection)

    def mouse_release(self, event: QMouseEvent) -> bool | None:
        """A release as it comes to a widget, after the window had it."""

        if event.button() in self._swallowed_buttons:
            self._swallowed_buttons.discard(event.button())
            return True

        return None

    def shortcut_override(self, event: QKeyEvent) -> bool | None:
        if not self._is_busy() or event.key() != Qt.Key.Key_Escape:
            return None

        # not what Esc is bound to: the key comes as a press, see key_press
        event.accept()
        return True

    def key_press(self, event: QKeyEvent) -> bool | None:
        if not self._is_busy() or event.key() != Qt.Key.Key_Escape:
            return None

        self._cancel()
        return True

    def context_menu(self, event: QContextMenuEvent) -> bool | None:
        if self._is_context_menu_swallowed:
            self._is_context_menu_swallowed = False
            return True

        # from the keyboard: it lets go of the selection all the same
        if self._is_busy():
            self._cancel()
            return True

        return None

    def _armed_press(
        self, event: QMouseEvent, event_object: QObject | None
    ) -> bool | None:
        if is_modal_open() or self.is_elsewhere(event_object):
            # gone on to something else
            self._stop()
            return None

        if event.button() != Qt.MouseButton.LeftButton:
            self._cancel(event.button())
            return True

        block = self._selectable_block(event_object)

        if block is None:
            # somewhere with no picture to zoom: not after all, and not a
            # click on whatever it was either
            self._cancel(event.button())
            return True

        self._start(block, event.button())

        return True

    def _trigger_block(
        self, event: QMouseEvent, event_object: QObject | None
    ) -> VideoBlock | None:
        """The video a press selects a part of, None if it does not."""

        if is_modal_open() or not is_gesture_press(GESTURE_ZOOM_SELECT, event):
            return None

        block = self._selectable_block(event_object)

        if block is None:
            return None

        # the overlay's buttons, bars and markers act on a press themselves
        if block.overlay.is_control_at(QCursor.pos()):
            return None

        return block

    def _selectable_block(self, pressed: QObject | None) -> VideoBlock | None:
        """The video pressed on where it has a picture on show to zoom."""

        block = self._app.active_block.get_video_block_under_mouse()

        if block is None or not _is_part_of(pressed, block):
            return None

        if block.view.zoom_selection_area() is None:
            return None

        return block

    def _start(self, block: VideoBlock, button: Qt.MouseButton) -> None:
        self._block = block
        self._button = button
        self._press_pos = QCursor.pos()

        block.destroyed.connect(self._forget_block)

    def _selection(self) -> QRect:
        """The part of the picture dragged over, in the cell's pixels."""

        block, press_pos = self._block, self._press_pos

        if block is None or press_pos is None:
            return QRect()

        area = block.view.zoom_selection_area()

        if area is None:
            return QRect()

        start = block.mapFromGlobal(press_pos)
        end = block.mapFromGlobal(QCursor.pos())

        spanned = QRect(
            QPoint(min(start.x(), end.x()), min(start.y(), end.y())),
            QSize(abs(end.x() - start.x()), abs(end.y() - start.y())),
        )

        return spanned.intersected(area)

    def _is_swallowed_held(self, event: QMouseEvent) -> bool:
        return any(event.buttons() & button for button in self._swallowed_buttons)

    def _is_busy(self) -> bool:
        return self._is_armed or self._block is not None

    def _cancel(self, *buttons: Qt.MouseButton) -> None:
        """Let go of the selection, or of the one picked for.

        The buttons it is let go of with are nothing else's, nor is the one
        it was being made with: let go of later, it would be a click.
        """

        if self._block is not None:
            self._swallowed_buttons.add(self._button)

        self._swallowed_buttons.update(buttons)

        if Qt.MouseButton.RightButton in buttons:
            self._is_context_menu_swallowed = True

        self._stop()

    def _forget_block(self) -> None:
        # gone, and its overlay with it
        self._block = None
        self._stop()

    def _hint(self, block: VideoBlock | None) -> None:
        """Say how to select on this video, if it has a picture to, and on
        no other: the one the selection is likeliest to be made over."""

        if block is None or block is self._hinted:
            return

        if block.view.zoom_selection_area() is None:
            return

        self._unhint()

        self._hinted = block
        block.destroyed.connect(self._forget_hinted)
        block.view.show_zoom_hint(True)

    def _hint_under_pointer(self) -> None:
        # off the videos, the one it was last over goes on saying it
        self._hint(self._app.active_block.get_video_block_under_mouse())

    def _unhint(self) -> None:
        hinted, self._hinted = self._hinted, None

        if hinted is None:
            return

        with contextlib.suppress(TypeError, RuntimeError):
            hinted.destroyed.disconnect(self._forget_hinted)

        hinted.view.show_zoom_hint(False)

    def _forget_hinted(self) -> None:
        # gone, and its overlay with it
        self._hinted = None

    def _stop(self) -> None:
        self._unhint()

        block = self._block

        if block is not None:
            with contextlib.suppress(TypeError, RuntimeError):
                block.destroyed.disconnect(self._forget_block)

            if self._is_selecting:
                block.view.show_zoom_selection(None)

        if self._is_cursor_set:
            QApplication.restoreOverrideCursor()

        self._block = None
        self._press_pos = None
        self._is_selecting = False
        self._is_armed = False
        self._is_cursor_set = False

    def _set_cursor(self) -> None:
        if not self._is_cursor_set:
            QApplication.setOverrideCursor(Qt.CursorShape.CrossCursor)
            self._is_cursor_set = True


def _is_part_of(widget: QObject | None, block: VideoBlock) -> bool:
    """Whether a widget is the video's, or its overlay's, rather than one
    of a window over it, such as a dialog that belongs to it."""

    while isinstance(widget, QWidget):
        if widget is block or widget is block.overlay:
            return True

        if widget.isWindow():
            return False

        widget = widget.parentWidget()

    return False
