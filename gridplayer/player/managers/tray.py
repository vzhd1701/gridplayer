import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, TypeVar

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QAction, QFont, QIcon
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from gridplayer.params import env
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.qt import translate
from gridplayer.utils.system.win32_tray import WindowsTrayIcon, is_own_icon_wanted
from gridplayer.utils.there import there
from gridplayer.version import __app_name__
from gridplayer.widgets.custom_menu import CustomMenu

if TYPE_CHECKING:
    _IconT = TypeVar("_IconT", QSystemTrayIcon, WindowsTrayIcon)


_log = logging.getLogger(__name__)

NOTE_DURATION_MS = 5000

# the note's name to the notification portal
TRAY_NOTE_ID = "tray-note"

# wide enough for the words, bold or not, to have room either side
MENU_MIN_WIDTH = 160


class TrayManager(ManagerBase):
    """The icon in the tray, the menu bar on macOS, to show the window from.

    Clicked, it shows the window or hides it; its menu does the same, and
    quits. On macOS, and in GNOME's tray, a click opens the menu instead.
    """

    name = "tray"

    # the icon put up or taken down, or its settings changed
    changed = pyqtSignal()

    connections = (
        # whether the taskbar button can go depends on the icon
        ("changed", "window_state.apply_taskbar"),
    )

    # what puts the icon up and takes the taskbar button away; the rest are
    # read as they are needed
    on_settings = ((("player/tray_icon", "player/hide_taskbar"), "apply_settings"),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._icon: QSystemTrayIcon | WindowsTrayIcon | None = None
        self._menu: CustomMenu | None = None
        self._show_action: QAction | None = None
        self._quit_action: QAction | None = None

    def start(self) -> None:
        self.apply_settings()

    def apply_settings(self) -> None:
        is_wanted = Settings().get("player/tray_icon") and not env.IS_NEW_INSTANCE

        if is_wanted and self._icon is None:
            self._create()
        elif not is_wanted and self._icon is not None:
            self.stop()

        self.changed.emit()

    def is_shown(self) -> bool:
        """Whether the icon is there to bring the window back with."""

        return (
            self._icon is not None
            and self._icon.isVisible()
            and QSystemTrayIcon.isSystemTrayAvailable()
        )

    def stop(self) -> None:
        """Take the icon down. Windows leaves one behind otherwise, until
        the pointer goes over it: the player ends with os._exit."""

        if self._icon is None:
            return

        self._icon.hide()
        self._icon.deleteLater()
        self._icon = None

        if self._menu is not None:
            self._menu.deleteLater()
            self._menu = None

    def show_note(self) -> None:
        """Say once that the player is still running, as it goes to the tray
        on close for the first time."""

        if Settings().get("player/tray_note_shown"):
            return

        if self._icon is None:
            return

        # Flathub lets no Flatpak talk to the notifications, as Qt does
        if not env.IS_FLATPAK and not QSystemTrayIcon.supportsMessages():
            return

        if env.IS_MACOS:
            text = translate(
                "Tray", "GridPlayer is still running. Click its icon to quit."
            )
        else:
            text = translate(
                "Tray", "GridPlayer is still running. Right-click its icon to quit."
            )

        if env.IS_FLATPAK:
            if not _show_note_by_portal(
                __app_name__, text, self._app.window_state.activate_window
            ):
                return
        else:
            self._icon.showMessage(
                __app_name__,
                text,
                QSystemTrayIcon.MessageIcon.Information,
                NOTE_DURATION_MS,
            )

        Settings().set("player/tray_note_shown", True)

    def _create(self) -> None:
        self._menu = CustomMenu()
        self._menu.setMinimumWidth(MENU_MIN_WIDTH)

        self._show_action = self._menu.addAction(
            #: tray menu item: shows the player's window
            translate("Actions", "Show"),
            self._toggle_window,
        )

        # what a click on the icon does, as Windows marks it
        font = QFont(self._show_action.font())
        font.setBold(True)
        self._show_action.setFont(font)

        self._menu.addSeparator()

        self._quit_action = self._menu.addAction(
            translate("Actions", "Quit"), self._quit
        )
        if _has_menu_icons():
            self._quit_action.setIcon(QIcon.fromTheme("quit"))

        self._menu.aboutToShow.connect(self._update_menu)

        own = self._own_icon() if is_own_icon_wanted() else None
        if own is not None:
            self._icon = own
            return

        self._icon = self._set_up(QSystemTrayIcon(_tray_icon(), self))
        self._icon.show()

    def _own_icon(self) -> WindowsTrayIcon | None:
        """Run by python.exe on Windows, an icon of its own, not the one
        every app python.exe runs shares (see win32_tray). None where another
        player has it up, or it can't be made: Qt's then."""

        try:
            icon = self._set_up(WindowsTrayIcon(_tray_icon(), self))
        except Exception:
            _log.exception("Tray icon of its own not made")
            return None

        # refused, and not for another player's: Explorer is not ready yet,
        # and says when it is
        if icon.show() or not icon.is_taken():
            return icon

        icon.deleteLater()
        return None

    def _set_up(self, icon: "_IconT") -> "_IconT":
        icon.setToolTip(__app_name__)
        icon.setContextMenu(there(self._menu, "The tray icon has no menu"))
        icon.activated.connect(self._on_activated)
        icon.messageClicked.connect(self._app.window_state.activate_window)
        return icon

    def _update_menu(self) -> None:
        show = there(self._show_action, "The tray icon has no menu")
        leave = there(self._quit_action, "The tray icon has no menu")

        is_away = self._app.window_state.is_window_away()
        is_modal = QApplication.activeModalWidget() is not None

        if is_away:
            #: tray menu item: shows the player's window
            show.setText(translate("Actions", "Show"))
        else:
            #: tray menu item: hides the player's window
            show.setText(translate("Actions", "Hide"))

        if _has_menu_icons():
            show.setIcon(QIcon.fromTheme("app-symbolic" if is_away else "minimize"))

        # a dialog waiting for an answer goes nowhere: shown, it comes along
        show.setEnabled(is_away or not is_modal)
        leave.setEnabled(not is_modal)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        # macOS opens the menu on a click, which has Show in it
        if env.IS_MACOS:
            return

        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_window()

    def _toggle_window(self) -> None:
        self._app.window_state.toggle_window()

    def _quit(self) -> None:
        if QApplication.activeModalWidget() is not None:
            return

        self._app.window_state.cmd_quit()


def _show_note_by_portal(title: str, text: str, on_clicked: Callable[[], None]) -> bool:
    # Linux's alone
    from gridplayer.utils.system import notification_portal_linux

    return notification_portal_linux.show_note(TRAY_NOTE_ID, title, text, on_clicked)


def _has_menu_icons() -> bool:
    """Icons in the menu, as the player's own menus have, where Qt draws
    it: GNOME and macOS draw it themselves, and look an icon up by its name
    in the system's theme, which has none of ours."""

    return env.IS_WINDOWS


def _tray_icon() -> QIcon:
    # the menu bar has its icons in one colour, the one it picks itself
    if env.IS_MACOS:
        icon = QIcon(str(env.RESOURCES_DIR / "icons" / "main_ico_symbolic.svg"))
        icon.setIsMask(True)
        return icon

    return QApplication.windowIcon()
