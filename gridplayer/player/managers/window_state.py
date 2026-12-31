import base64
from collections.abc import Callable, Mapping
from typing import Any

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QObject, QSize, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QCloseEvent, QShowEvent, QWindowStateChangeEvent
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.params import env
from gridplayer.params.static import PLAYER_INITIAL_SIZE, PLAYER_MIN_SIZE, WindowState
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.misc import force_terminate
from gridplayer.utils.qt import running_app
from gridplayer.utils.system.displays import (
    all_screens,
    current_screen,
    move_window_to_screen,
    place_window_on_screen,
    same_screen,
    screen_for_selector,
    screen_label,
    screen_selector,
)
from gridplayer.utils.system.launch import spawn_new_instance
from gridplayer.utils.system.taskbar import (
    is_taskbar_hiding_available,
    set_hidden_from_taskbar,
)
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_overlay import OverlayBlock


class _QuitWatcher(QObject):
    """Sees the application asked to quit, as macOS asks it on Cmd+Q, before
    the windows are asked to close."""

    def __init__(self, on_quit: Callable[[], object], **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._on_quit = on_quit

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Quit:
            self._on_quit()

        return False


class WindowStateManager(ManagerBase):
    name = "window_state"

    pause_on_minimize = pyqtSignal()
    closing = pyqtSignal()
    # minimized or in the tray, with nothing on screen to watch
    away_changed = pyqtSignal(bool)

    connections = (
        ("video_blocks.videos_reloaded", "take_new_cells"),
        ("pause_on_minimize", "video_blocks.cmd_all_pause"),
        ("away_changed", "screensaver.set_away"),
        ("away_changed", "video_blocks.update_on_show"),
        # every manager's stop, the playlist closed and the window gone
        ("closing", "s.stop_managers"),
    )

    event_filters = (EventFilter(FilterScope.PLAYER, 60),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_maximized_pre_fullscreen = False

        self.pre_minimize_unpaused: list[VideoBlock] = []

        self._is_away = False

        self._is_in_tray = False
        # maximized or full screen, to come back from the tray as it went
        self._tray_restore_state = Qt.WindowState.WindowNoState
        # the other windows that were open, gone to the tray with the player
        self._tray_hidden_windows: list[QWidget] = []

        # asked to quit rather than to close, which the tray may take
        self._is_quitting = False

        self._quit_watcher: _QuitWatcher | None = None

    def start(self) -> None:
        self.parent().setMinimumSize(QSize(*PLAYER_MIN_SIZE))
        self.parent().resize(QSize(*PLAYER_INITIAL_SIZE))

        # a window of its own, from New Window, opens on the display asked
        # for, or the primary one
        if env.IS_NEW_INSTANCE:
            screen = screen_for_selector(env.ON_DISPLAY)
            if screen is not None:
                place_window_on_screen(self.parent(), screen)

        # Linux has window manager for this, the flag doesn't work there anyway
        if not env.IS_LINUX and Settings().get("player/stay_on_top"):
            self.parent().setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)

        self._is_maximized_pre_fullscreen = all(
            (
                Settings().get("player/start_fullscreen"),
                Settings().get("player/start_maximized"),
            )
        )

        app = running_app()

        # In the tray the player is hidden, and closing any other window
        # would quit with it as the last one. Closing the player quits by
        # itself, see closeEvent.
        app.setQuitOnLastWindowClosed(False)

        # logging off closes every window, which must not go to the tray
        app.commitDataRequest.connect(self._set_quitting)

        if env.IS_MACOS:
            # Cmd+Q and Quit in the Dock
            self._quit_watcher = _QuitWatcher(self._set_quitting, parent=self)
            app.installEventFilter(self._quit_watcher)

            # the Dock icon clicked, or the app opened again
            app.applicationStateChanged.connect(self._on_application_state)

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.WindowStateChange: self.changeEvent,
            QEvent.Type.Close: self.closeEvent,
            QEvent.Type.Show: self.showEvent,
        }

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "minimize": self.parent().showMinimized,
            "new_window": self.cmd_new_window,
            "move_to_display": self.cmd_move_to_display,
            "quit": self.cmd_quit,
            "toggle_fullscreen": self.cmd_fullscreen,
            "toggle_pause_minimized": self.toggle_pause_minimized,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "has_multiple_displays": self.has_multiple_displays,
            "is_fullscreen": self.parent().isFullScreen,
            "is_on_display": self.is_on_display,
            "is_pause_minimized": self.is_pause_minimized,
        }

    @property
    def menus(self) -> Mapping[str, Callable[..., object]]:
        return {
            "displays_menu": self.menu_generator_displays,
        }

    def changeEvent(self, event: QWindowStateChangeEvent) -> None:
        window = self.parent()

        if (
            window.isMinimized()
            and not self._is_in_tray
            and self._is_minimize_to_tray()
        ):
            # hidden while the minimize is still going on, Windows leaves
            # the window in two minds about its state
            old_state = event.oldState()
            QTimer.singleShot(0, lambda: self._minimize_to_tray(old_state))

        self._update_away()

    def showEvent(self, event: QShowEvent) -> None:
        if event.spontaneous():
            return

        self.apply_taskbar(is_showing=True)

    def closeEvent(self, event: QCloseEvent) -> bool | None:
        if not self._is_quitting and self._is_close_to_tray() and self.hide_to_tray():
            event.ignore()
            self._app.tray.show_note()
            return True

        # Ask about unsaved changes while the window is still up, then take it
        # off screen before closing the playlist: closing it releases the video
        # players, and a hardware video output takes a moment to let go, which
        # the user would otherwise sit and watch happen pane by pane. From the
        # tray, the question brings the window back with it.
        if not self._app.playlist.check_playlist_save():
            self._is_quitting = False
            event.ignore()
            return True

        # after the question, which can save the playlist somewhere new
        self._app.playlist.remember_last_playlist()

        self.parent().hide()

        self._app.playlist.cmd_force_close_playlist()

        self.closing.emit()

        force_terminate()

    def cmd_new_window(self) -> None:
        """Open an empty player of its own, on the display this one is on."""

        screen = current_screen(self.parent())
        selector = screen_selector(screen) if screen is not None else None

        try:
            spawn_new_instance(selector)
        except OSError:
            self._log.exception("Could not open a new window")

    def cmd_move_to_display(self, selector: str) -> None:
        window = self.parent()
        target = screen_for_selector(selector)
        if target is None:
            return

        if not move_window_to_screen(window, target):
            return

        # Wayland may keep a windowed window where it was; fullscreen is put
        # on the display asked for
        if not same_screen(window.screen(), target):
            self._log.info("The display server did not move the window to %s", selector)

    def has_multiple_displays(self) -> bool:
        return len(all_screens()) >= 2

    def is_on_display(self, selector: str) -> bool:
        screen = current_screen(self.parent())
        target = screen_for_selector(selector)
        return screen is not None and same_screen(screen, target)

    def menu_generator_displays(self) -> list[dict[str, object] | str]:
        screens = all_screens()
        if len(screens) < 2:
            return []

        return [
            {
                "title": screen_label(screen, index, screens),
                "func": ("window_state.move_to_display", selector),
                "check_if": ("window_state.is_on_display", selector),
                "is_choice": True,
                "icon": "empty",
            }
            for index, screen in enumerate(screens)
            for selector in (screen_selector(screen, screens),)
        ]

    def cmd_quit(self) -> None:
        self._is_quitting = True

        self.parent().close()

    def _set_quitting(self, *_: object) -> None:
        self._is_quitting = True

    def cmd_fullscreen(self) -> None:
        if self.parent().isFullScreen():
            if self._is_maximized_pre_fullscreen:
                self.parent().showMaximized()
            else:
                self.parent().showNormal()

            self._is_maximized_pre_fullscreen = False
        else:
            self._is_maximized_pre_fullscreen = (
                self.parent().windowState() == Qt.WindowState.WindowMaximized
            )

            self.parent().showFullScreen()

    def is_pause_minimized(self) -> bool:
        return PlaylistSettings().get("playlist/pause_minimized")

    def forget_minimize_pause(self) -> None:
        """Played or paused while minimized, by the media keys: the videos
        are left as they are on return, rather than played again."""

        self.pre_minimize_unpaused = []

    def toggle_pause_minimized(self) -> None:
        PlaylistSettings().set(
            "playlist/pause_minimized", not self.is_pause_minimized()
        )

    def restore_initial_size(self) -> None:
        if not self.parent().isMaximized() and not self.parent().isFullScreen():
            self.parent().resize(QSize(*PLAYER_INITIAL_SIZE))

    def activate_window(self) -> None:
        window = self.parent()

        if self._is_in_tray:
            self._show_from_tray()
        elif window.isMinimized():
            window.setWindowState(
                window.windowState() & ~Qt.WindowState.WindowMinimized
            )

        window.raise_()
        window.activateWindow()

    def toggle_window(self) -> None:
        """The tray icon clicked: the window back, or off to the tray."""

        if self.is_window_away():
            self.activate_window()
        else:
            self.hide_to_tray()

    def is_window_away(self) -> bool:
        return self._is_in_tray or self.parent().isMinimized()

    def hide_to_tray(self, restore_state: Qt.WindowState | None = None) -> bool:
        """Take the player off screen, to the tray icon. Whether it went.

        Not while a dialog waits for an answer: it would be left on screen
        with nothing to come back to.
        """

        if self._is_in_tray:
            return True

        if not self._app.tray.is_shown() or QApplication.activeModalWidget():
            return False

        window = self.parent()

        if restore_state is None:
            restore_state = window.windowState()

        self._tray_restore_state = restore_state & ~Qt.WindowState.WindowMinimized

        self._is_in_tray = True

        self._hide_other_windows()
        window.hide()

        self._update_away()

        if Settings().get("player/tray_stop_video"):
            self._app.video_blocks.set_video_decoding_stopped(True)

        return True

    def _minimize_to_tray(self, old_state: Qt.WindowState) -> None:
        if not self.parent().isMinimized() or self._is_in_tray:
            return

        self.hide_to_tray(old_state)

    def _show_from_tray(self) -> None:
        self._is_in_tray = False

        window = self.parent()

        window.setWindowState(self._tray_restore_state)
        window.show()

        self._show_other_windows()

        self._update_away()

        # the pictures back on a window that is up to show them
        if self._ctx.is_video_decoding_stopped:
            self._app.video_blocks.set_video_decoding_stopped(False)

    def _hide_other_windows(self) -> None:
        player = self.parent()

        self._tray_hidden_windows = [
            w
            for w in QApplication.topLevelWidgets()
            if w is not player
            and w.isVisible()
            and w.windowType() in {Qt.WindowType.Window, Qt.WindowType.Dialog}
            and not isinstance(w, OverlayBlock)
        ]

        for w in self._tray_hidden_windows:
            w.hide()

    def _show_other_windows(self) -> None:
        for w in self._tray_hidden_windows:
            if not sip.isdeleted(w):
                w.show()

        self._tray_hidden_windows = []

    def _update_away(self) -> None:
        is_away = self.is_window_away()

        if is_away == self._is_away:
            return

        self._is_away = is_away

        if not is_away:
            # those it paused, whatever the setting says by now
            for v in self.pre_minimize_unpaused:
                # unless closed meanwhile, by a media key
                if v in self._ctx.video_blocks:
                    v.set_pause(False)
            self.pre_minimize_unpaused = []
        elif self.is_pause_minimized():
            self.pre_minimize_unpaused = self._ctx.video_blocks.unpaused
            self.pause_on_minimize.emit()

        self.away_changed.emit(is_away)

    def take_new_cells(self, new_cells: Mapping[VideoBlock, VideoBlock]) -> None:
        """The videos to play again once the window is back, in the cells
        they were opened again in, given by the old ones."""

        self.pre_minimize_unpaused = [
            new_cells[v] for v in self.pre_minimize_unpaused if v in new_cells
        ]

    def _on_application_state(self, state: Qt.ApplicationState) -> None:
        if state == Qt.ApplicationState.ApplicationActive and self._is_in_tray:
            self.activate_window()

    def _is_minimize_to_tray(self) -> bool:
        if not Settings().get("player/tray_icon"):
            return False

        # with no button in the taskbar, a window minimized has nowhere else
        return Settings().get("player/minimize_to_tray") or self._is_taskbar_hidden()

    def _is_close_to_tray(self) -> bool:
        return Settings().get("player/tray_icon") and Settings().get(
            "player/close_to_tray"
        )

    def _is_taskbar_hidden(self) -> bool:
        return (
            Settings().get("player/tray_icon")
            and Settings().get("player/hide_taskbar")
            and is_taskbar_hiding_available()
            and self._app.tray.is_shown()
        )

    def apply_taskbar(self, *_: object, is_showing: bool = False) -> None:
        set_hidden_from_taskbar(
            self.parent(), self._is_taskbar_hidden(), is_showing=is_showing
        )

    def window_state(self) -> WindowState:
        is_maximized = self.parent().isMaximized() or self._is_maximized_pre_fullscreen

        if self._is_in_tray:
            is_maximized = is_maximized or bool(
                self._tray_restore_state & Qt.WindowState.WindowMaximized
            )
            is_fullscreen = bool(
                self._tray_restore_state & Qt.WindowState.WindowFullScreen
            )
        else:
            is_fullscreen = self.parent().isFullScreen()

        return WindowState(
            is_maximized=is_maximized,
            is_fullscreen=is_fullscreen,
            geometry=base64.b64encode(bytes(self.parent().saveGeometry())).decode(),
        )

    @pyqtSlot(WindowState)
    def restore_window_state(self, window_state: WindowState) -> None:
        geometry = base64.b64decode(window_state.geometry.encode())

        self.parent().restoreGeometry(geometry)

        # in the tray, the window comes back as the playlist has it
        if self._is_in_tray:
            if window_state.is_fullscreen and window_state.is_maximized:
                self._is_maximized_pre_fullscreen = True
                self._tray_restore_state = Qt.WindowState.WindowFullScreen
            elif window_state.is_maximized and not window_state.is_fullscreen:
                self._tray_restore_state = Qt.WindowState.WindowMaximized
            else:
                self._tray_restore_state = Qt.WindowState.WindowNoState
            return

        if window_state.is_fullscreen:
            if window_state.is_maximized:
                self._is_maximized_pre_fullscreen = True
                self.parent().showFullScreen()

        elif window_state.is_maximized:
            self.parent().showMaximized()
