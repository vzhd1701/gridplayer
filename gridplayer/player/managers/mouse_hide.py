from collections.abc import Callable, Mapping
from typing import Any

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication

from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.qt import is_modal_open, running_app


class MouseHideManager(ManagerBase):
    name = "mouse_hide"

    mouse_hidden = pyqtSignal()
    mouse_shown = pyqtSignal()

    move_events = {
        QEvent.Type.ShortcutOverride,
        QEvent.Type.NonClientAreaMouseMove,
        QEvent.Type.NonClientAreaMouseButtonPress,
        QEvent.Type.ContextMenu,
        QEvent.Type.HoverMove,
        QEvent.Type.KeyPress,
        QEvent.Type.MouseMove,
        QEvent.Type.Wheel,
        QEvent.Type.MouseButtonPress,
        QEvent.Type.MouseButtonRelease,
    }

    connections = (
        ("video_blocks.video_count_changed", "show_cursor"),
        ("video_blocks.videos_reloaded", "show_cursor"),
    )

    event_filters = (EventFilter(FilterScope.APP, 20),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.mouse_timer = QTimer(self)
        self.mouse_timer.timeout.connect(self.hide_cursor)
        if Settings().get("misc/mouse_hide"):
            self.mouse_timer.start(1000 * Settings().get("misc/mouse_hide_timeout"))

        running_app().focusObjectChanged.connect(self.show_cursor)

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return dict.fromkeys(self.move_events, self.show_cursor)

    def hide_cursor(self) -> None:
        self.mouse_timer.stop()

        # switched off since the timer was started
        if not Settings().get("misc/mouse_hide"):
            return

        if not self._ctx.video_blocks or is_modal_open():
            return

        # resting on the List window, being read
        if self.is_elsewhere_at(QCursor.pos()):
            return

        # resting on a video's controls, kept up for it: seen with them, and
        # looked at again as long later, should they go meanwhile
        if any(
            block.overlay_control.is_kept_by_pointer()
            for block in self._ctx.video_blocks
        ):
            self.mouse_timer.start()
            return

        if QApplication.overrideCursor() is None:
            QApplication.setOverrideCursor(Qt.CursorShape.BlankCursor)

            self.mouse_hidden.emit()

    def show_cursor(self) -> None:
        if QApplication.overrideCursor() == Qt.CursorShape.BlankCursor:
            QApplication.restoreOverrideCursor()

            self.mouse_shown.emit()

        if self.parent().isVisible() and Settings().get("misc/mouse_hide"):
            self.mouse_timer.start(1000 * Settings().get("misc/mouse_hide_timeout"))
