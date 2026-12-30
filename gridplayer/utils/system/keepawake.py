import logging
from collections.abc import Callable
from enum import Enum, auto
from typing import Any

from gridplayer.params import env
from gridplayer.version import __app_name__

logger = logging.getLogger(__name__)

INHIBIT_REASON = "Playing media."


class KeepAwakeMode(Enum):
    # the system may sleep and the screen go off as they like
    NONE = auto()
    # the system kept awake, for sound playing with nothing to watch
    SLEEP = auto()
    # the screen kept on as well, and with it the system
    SCREEN = auto()


if env.IS_WINDOWS:
    import ctypes

    SetThreadExecutionState = ctypes.windll.kernel32.SetThreadExecutionState
    SystemParametersInfo = ctypes.windll.user32.SystemParametersInfoW

    # handles are pointers, cut short as the int ctypes takes them for
    CreateMutex = ctypes.windll.kernel32.CreateMutexW
    CreateMutex.restype = ctypes.c_void_p
    OpenMutex = ctypes.windll.kernel32.OpenMutexW
    OpenMutex.restype = ctypes.c_void_p
    CloseHandle = ctypes.windll.kernel32.CloseHandle

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002

    SPI_SETSCREENSAVEACTIVE = 0x0011

    SYNCHRONIZE = 0x00100000

    SCREEN_KEPT_ON = "GridPlayer.ScreenKeptOn"

    _FLAGS = {
        KeepAwakeMode.NONE: ES_CONTINUOUS,
        KeepAwakeMode.SLEEP: ES_CONTINUOUS | ES_SYSTEM_REQUIRED,
        KeepAwakeMode.SCREEN: ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED,
    }

    class HeldName:
        """A name players hold, each on its own, for the others to see. Windows
        lets go of it for one that crashed."""

        def __init__(self, name: str) -> None:
            self._name = name
            self._handle: int | None = None

        def hold(self) -> None:
            if self._handle is None:
                self._handle = CreateMutex(None, False, self._name)

        def let_go(self) -> None:
            if self._handle is not None:
                self._close(self._handle)
                self._handle = None

        def is_held_by_another(self) -> bool:
            """Asked once let go of."""

            handle = OpenMutex(SYNCHRONIZE, False, self._name)
            if handle is None:
                return False

            self._close(handle)
            return True

        def _close(self, handle: int) -> None:
            CloseHandle(ctypes.c_void_p(handle))

    class KeepAwake:
        def __init__(self) -> None:
            self.mode = KeepAwakeMode.NONE

            self._screen_kept_on = HeldName(SCREEN_KEPT_ON)

        def set_mode(self, mode: KeepAwakeMode) -> None:
            if mode == self.mode:
                return

            logger.debug(f"Keep awake: {mode.name}")

            SetThreadExecutionState(_FLAGS[mode])

            is_screen = mode == KeepAwakeMode.SCREEN
            if is_screen != (self.mode == KeepAwakeMode.SCREEN):
                self._keep_screensaver_off(is_screen)

            self.mode = mode

        def _keep_screensaver_off(self, is_off: bool) -> None:
            """One switch for all that runs: on again only once no other player
            keeps the screen on."""

            if is_off:
                self._screen_kept_on.hold()
                self._set_screensaver_active(False)
                return

            self._screen_kept_on.let_go()
            if not self._screen_kept_on.is_held_by_another():
                self._set_screensaver_active(True)

        def _set_screensaver_active(self, is_active: bool) -> None:
            res = SystemParametersInfo(SPI_SETSCREENSAVEACTIVE, int(is_active), None, 0)

            if res != 1:
                logger.warning(f"SystemParametersInfo({is_active}) failed")


elif env.IS_LINUX:
    from PyQt6.QtCore import QMetaType
    from PyQt6.QtDBus import (
        QDBusArgument,
        QDBusConnection,
        QDBusInterface,
        QDBusObjectPath,
    )

    # Inhibit's flag for suspending, see org.freedesktop.portal.Inhibit and
    # org.gnome.SessionManager
    _INHIBIT_SUSPEND = 4

    def _uint(value: int) -> QDBusArgument:
        argument = QDBusArgument()
        argument.add(value, QMetaType.Type.UInt.value)
        return argument

    def _dbus_call(interface: QDBusInterface, *args: Any) -> Any:
        reply = interface.call(*args)

        if reply.errorName():
            logger.debug(f"DBus Error: {reply.errorName()}")
            logger.debug(f"DBus Error Message: {reply.errorMessage()}")
            return None

        arguments = reply.arguments()

        return arguments[0] if arguments else None

    def _session_bus() -> QDBusConnection | None:
        bus = QDBusConnection.sessionBus()

        if not bus.isConnected():
            logger.warning("DBus failed to connected")
            return None

        return bus

    class _ScreenInhibitor:
        """The screen saver held off, and with it the system's sleep."""

        _services = (
            ("org.freedesktop.ScreenSaver", "/ScreenSaver"),
            (
                "org.freedesktop.PowerManagement.Inhibit",
                "/org/freedesktop/PowerManagement",
            ),
            ("org.mate.SessionManager", "/org/mate/SessionManager"),
            ("org.gnome.SessionManager", "/org/gnome/SessionManager"),
        )

        def __init__(self) -> None:
            self._interface = None
            self._cookie = None

            bus = _session_bus()
            if bus is None:
                return

            for s_name, s_path in self._services:
                interface = QDBusInterface(s_name, s_path, s_name, bus)

                if not interface.isValid():
                    logger.debug(f"DBus interface {s_name} is not valid")
                    continue

                self._interface = interface
                return

        def acquire(self) -> None:
            if self._interface is None:
                logger.warning("DBus interface is not initialized")
                return

            self._cookie = _dbus_call(
                self._interface, "Inhibit", __app_name__, INHIBIT_REASON
            )
            logger.debug(f"New DBus Cookie: {self._cookie}")

        def release(self) -> None:
            if self._interface is None or self._cookie is None:
                return

            _dbus_call(self._interface, "UnInhibit", _uint(self._cookie))

            self._cookie = None

    class _SleepInhibitor:
        """The system's sleep held off, the screen left to go off.

        KDE and GNOME first, by their own: GNOME's portal takes the request
        and answers, and no inhibitor turns up for it. The portal for the
        rest, and in a Flatpak, which has no way to the other two.
        """

        def __init__(self) -> None:
            self._release = None

        def acquire(self) -> None:
            bus = _session_bus()
            if bus is None:
                return

            for acquire in (self._kde, self._gnome, self._portal):
                self._release = acquire(bus)
                if self._release is not None:
                    return

            logger.warning("Nothing to keep the system awake with")

        def release(self) -> None:
            if self._release is not None:
                self._release()
                self._release = None

        def _portal(self, bus: QDBusConnection) -> Callable[[], object] | None:
            interface = QDBusInterface(
                "org.freedesktop.portal.Desktop",
                "/org/freedesktop/portal/desktop",
                "org.freedesktop.portal.Inhibit",
                bus,
            )
            if not interface.isValid():
                return None

            handle = _dbus_call(
                interface,
                "Inhibit",
                "",
                _uint(_INHIBIT_SUSPEND),
                {"reason": INHIBIT_REASON},
            )
            if handle is None:
                return None

            if isinstance(handle, QDBusObjectPath):
                handle = handle.path()

            def release() -> None:
                request = QDBusInterface(
                    "org.freedesktop.portal.Desktop",
                    handle,
                    "org.freedesktop.portal.Request",
                    bus,
                )
                _dbus_call(request, "Close")

            return release

        def _kde(self, bus: QDBusConnection) -> Callable[[], object] | None:
            interface = QDBusInterface(
                "org.freedesktop.PowerManagement.Inhibit",
                "/org/freedesktop/PowerManagement/Inhibit",
                "org.freedesktop.PowerManagement.Inhibit",
                bus,
            )
            if not interface.isValid():
                return None

            cookie = _dbus_call(interface, "Inhibit", __app_name__, INHIBIT_REASON)
            if cookie is None:
                return None

            return lambda: _dbus_call(interface, "UnInhibit", _uint(cookie))

        def _gnome(self, bus: QDBusConnection) -> Callable[[], object] | None:
            interface = QDBusInterface(
                "org.gnome.SessionManager",
                "/org/gnome/SessionManager",
                "org.gnome.SessionManager",
                bus,
            )
            if not interface.isValid():
                return None

            cookie = _dbus_call(
                interface,
                "Inhibit",
                __app_name__,
                _uint(0),
                INHIBIT_REASON,
                _uint(_INHIBIT_SUSPEND),
            )
            if cookie is None:
                return None

            return lambda: _dbus_call(interface, "Uninhibit", _uint(cookie))

    class KeepAwake:
        def __init__(self) -> None:
            self.mode = KeepAwakeMode.NONE

            self._inhibitors = {
                KeepAwakeMode.SLEEP: _SleepInhibitor(),
                KeepAwakeMode.SCREEN: _ScreenInhibitor(),
            }

        def set_mode(self, mode: KeepAwakeMode) -> None:
            if mode == self.mode:
                return

            logger.debug(f"Keep awake: {mode.name}")

            # the new one held before the old one is let go, leaving no gap
            if mode != KeepAwakeMode.NONE:
                self._inhibitors[mode].acquire()

            if self.mode != KeepAwakeMode.NONE:
                self._inhibitors[self.mode].release()

            self.mode = mode


elif env.IS_MACOS:
    from gridplayer.utils.system.keepawake_macos import (
        ASSERTION_NO_DISPLAY_SLEEP,
        ASSERTION_NO_IDLE_SLEEP,
        assertNoIdleSleep,
        removeNoIdleSleepAssertion,
    )

    _ASSERTIONS = {
        KeepAwakeMode.SLEEP: ASSERTION_NO_IDLE_SLEEP,
        KeepAwakeMode.SCREEN: ASSERTION_NO_DISPLAY_SLEEP,
    }

    class KeepAwake:
        def __init__(self) -> None:
            self.mode = KeepAwakeMode.NONE

            self._assertion_id = None

        def set_mode(self, mode: KeepAwakeMode) -> None:
            if mode == self.mode:
                return

            logger.debug(f"Keep awake: {mode.name}")

            old_assertion_id = self._assertion_id
            self._assertion_id = None

            # the new one held before the old one is let go, leaving no gap
            if mode != KeepAwakeMode.NONE:
                self._assertion_id = assertNoIdleSleep(
                    INHIBIT_REASON, _ASSERTIONS[mode]
                )

            removeNoIdleSleepAssertion(old_assertion_id)

            self.mode = mode


else:

    class KeepAwake:
        def __init__(self) -> None:
            self.mode = KeepAwakeMode.NONE

        def set_mode(self, mode: KeepAwakeMode) -> None:
            if mode != self.mode:
                logger.debug("Keeping awake not supported")

            self.mode = mode
