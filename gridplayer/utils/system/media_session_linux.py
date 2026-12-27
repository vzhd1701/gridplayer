"""MPRIS, the D-Bus interface Linux desktops send media keys through.

https://specifications.freedesktop.org/mpris-spec/latest/

GNOME and KDE take the media keys for themselves and give them only to an
MPRIS player, the window in focus included: without it the keys never
reach the player at all.
"""

import configparser
import logging
import os
import secrets

from PyQt6.QtCore import (
    QMetaType,
    QObject,
    pyqtClassInfo,
    pyqtProperty,
    pyqtSignal,
    pyqtSlot,
)
from PyQt6.QtDBus import (
    QDBusAbstractAdaptor,
    QDBusArgument,
    QDBusConnection,
    QDBusMessage,
    QDBusObjectPath,
)

from gridplayer.params import env
from gridplayer.utils.system.media_session import (
    KEY_NEXT,
    KEY_PAUSE,
    KEY_PLAY,
    KEY_PLAY_PAUSE,
    KEY_PREVIOUS,
    KEY_STOP,
    MediaState,
    PlaybackStatus,
)
from gridplayer.version import __app_id__, __app_name__

OBJECT_PATH = "/org/mpris/MediaPlayer2"
ROOT_INTERFACE = "org.mpris.MediaPlayer2"
PLAYER_INTERFACE = "org.mpris.MediaPlayer2.Player"

# what Flatpak says of the sandbox, from inside it
FLATPAK_INFO = "/.flatpak-info"


def _service_name() -> str:
    # one name for each player running, as the spec has it
    if not env.IS_FLATPAK:
        return f"org.mpris.MediaPlayer2.{__app_name__.lower()}.instance{os.getpid()}"

    # A Flatpak may own org.mpris.MediaPlayer2.<its app id>.* and no other
    # such name. Its process number is the same in every sandbox: the
    # sandbox's own number tells the copies apart, or, should it be missing
    # or unreadable (ValueError: not UTF-8), a random one
    instance = configparser.ConfigParser(interpolation=None)
    try:
        instance.read(FLATPAK_INFO, encoding="utf-8")
        instance_id = instance.get("Instance", "instance-id")
    except (OSError, ValueError, configparser.Error):
        instance_id = secrets.token_hex(4)

    return f"org.mpris.MediaPlayer2.{os.environ['FLATPAK_ID']}.instance{instance_id}"


SERVICE_NAME = _service_name()

# the one track there is: what the grid plays as a whole
TRACK_ID = "/com/vzhd1701/gridplayer/grid"

_STATUS_TEXT = {
    PlaybackStatus.PLAYING: "Playing",
    PlaybackStatus.PAUSED: "Paused",
    PlaybackStatus.STOPPED: "Stopped",
}

_log = logging.getLogger(__name__)


_ROOT_INTROSPECTION = f"""
  <interface name="{ROOT_INTERFACE}">
    <method name="Raise"/>
    <method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
"""


@pyqtClassInfo("D-Bus Interface", ROOT_INTERFACE)
@pyqtClassInfo("D-Bus Introspection", _ROOT_INTROSPECTION)
class _RootAdaptor(QDBusAbstractAdaptor):
    def __init__(self, session: "MprisSession") -> None:
        super().__init__(session)

        self._session = session

    @pyqtSlot()
    def Raise(self) -> None:
        self._session.raise_requested.emit()

    @pyqtSlot()
    def Quit(self) -> None:
        """Not offered: CanQuit is false."""

    @pyqtProperty(bool)
    def CanQuit(self) -> bool:
        return False

    @pyqtProperty(bool)
    def CanRaise(self) -> bool:
        return True

    @pyqtProperty(bool)
    def HasTrackList(self) -> bool:
        return False

    @pyqtProperty(str)
    def Identity(self) -> str:
        return __app_name__

    @pyqtProperty(str)
    def DesktopEntry(self) -> str:
        return __app_id__

    @pyqtProperty("QStringList")
    def SupportedUriSchemes(self) -> list[str]:
        return []

    @pyqtProperty("QStringList")
    def SupportedMimeTypes(self) -> list[str]:
        return []


_PLAYER_INTROSPECTION = f"""
  <interface name="{PLAYER_INTERFACE}">
    <method name="Next"/>
    <method name="Previous"/>
    <method name="Pause"/>
    <method name="PlayPause"/>
    <method name="Stop"/>
    <method name="Play"/>
    <method name="Seek">
      <arg direction="in" name="Offset" type="x"/>
    </method>
    <method name="SetPosition">
      <arg direction="in" name="TrackId" type="o"/>
      <arg direction="in" name="Position" type="x"/>
    </method>
    <signal name="Seeked">
      <arg name="Position" type="x"/>
    </signal>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Rate" type="d" access="readwrite"/>
    <property name="Metadata" type="a{{sv}}" access="read">
      <annotation name="org.qtproject.QtDBus.QtTypeName" value="QVariantMap"/>
    </property>
    <property name="Position" type="x" access="read"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
"""


@pyqtClassInfo("D-Bus Interface", PLAYER_INTERFACE)
@pyqtClassInfo("D-Bus Introspection", _PLAYER_INTROSPECTION)
class _PlayerAdaptor(QDBusAbstractAdaptor):
    def __init__(self, session: "MprisSession") -> None:
        super().__init__(session)

        self._session = session

    @pyqtSlot()
    def Next(self) -> None:
        self._session.command.emit(KEY_NEXT)

    @pyqtSlot()
    def Previous(self) -> None:
        self._session.command.emit(KEY_PREVIOUS)

    @pyqtSlot()
    def Pause(self) -> None:
        self._session.command.emit(KEY_PAUSE)

    @pyqtSlot()
    def PlayPause(self) -> None:
        self._session.command.emit(KEY_PLAY_PAUSE)

    @pyqtSlot()
    def Stop(self) -> None:
        self._session.command.emit(KEY_STOP)

    @pyqtSlot()
    def Play(self) -> None:
        self._session.command.emit(KEY_PLAY)

    # no seeking: a grid has no one place in time to seek in, CanSeek is false

    @pyqtSlot("qlonglong")
    def Seek(self, offset: int) -> None:
        """Not offered: CanSeek is false."""

    @pyqtSlot(QDBusObjectPath, "qlonglong")
    def SetPosition(self, track_id: QDBusObjectPath, position: int) -> None:
        """Not offered: CanSeek is false."""

    @pyqtProperty(str)
    def PlaybackStatus(self) -> str:
        return self._session.properties()["PlaybackStatus"]

    def _get_rate(self) -> float:
        return 1.0

    def _set_rate(self, rate: float) -> None:
        """The rate stays as it is: MinimumRate and MaximumRate are both 1."""

    Rate = pyqtProperty(float, fget=_get_rate, fset=_set_rate)

    @pyqtProperty("QVariantMap")
    def Metadata(self) -> dict:
        return self._session.properties()["Metadata"]

    @pyqtProperty("qlonglong")
    def Position(self) -> int:
        return 0

    @pyqtProperty(float)
    def MinimumRate(self) -> float:
        return 1.0

    @pyqtProperty(float)
    def MaximumRate(self) -> float:
        return 1.0

    @pyqtProperty(bool)
    def CanGoNext(self) -> bool:
        return self._session.properties()["CanGoNext"]

    @pyqtProperty(bool)
    def CanGoPrevious(self) -> bool:
        return self._session.properties()["CanGoPrevious"]

    @pyqtProperty(bool)
    def CanPlay(self) -> bool:
        return self._session.properties()["CanPlay"]

    @pyqtProperty(bool)
    def CanPause(self) -> bool:
        return self._session.properties()["CanPause"]

    @pyqtProperty(bool)
    def CanSeek(self) -> bool:
        return False

    @pyqtProperty(bool)
    def CanControl(self) -> bool:
        return True


class MprisSession(QObject):
    command = pyqtSignal(str)
    raise_requested = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)

        self._state = None
        self._is_named = False

        self._bus = QDBusConnection.sessionBus()
        if not self._bus.isConnected():
            raise RuntimeError("No D-Bus session bus")

        self._root = _RootAdaptor(self)
        self._player = _PlayerAdaptor(self)

        if not self._bus.registerObject(OBJECT_PATH, self):
            raise RuntimeError(f"Cannot register {OBJECT_PATH} on D-Bus")

    def update(self, state: MediaState | None) -> None:
        if state is None:
            self._state = None
            self._set_named(False)
            return

        changed = self._changed_properties(self._state, state)
        self._state = state

        # the player turns up once there is something to tell about it
        if not self._is_named:
            self._set_named(True)
        elif changed:
            self._send_properties_changed(changed)

    def close(self) -> None:
        self._set_named(False)
        self._bus.unregisterObject(OBJECT_PATH)

    def properties(self) -> dict:
        """The Player interface's properties that change, as D-Bus has them."""

        return self._properties(self._state)

    def _properties(self, state: MediaState | None) -> dict:
        status = PlaybackStatus.STOPPED if state is None else state.status
        keys = frozenset() if state is None else state.keys

        metadata = {"mpris:trackid": QDBusObjectPath(TRACK_ID)}
        if state is not None:
            metadata["xesam:title"] = state.title

        return {
            "PlaybackStatus": _STATUS_TEXT[status],
            "Metadata": metadata,
            "CanGoNext": KEY_NEXT in keys,
            "CanGoPrevious": KEY_PREVIOUS in keys,
            "CanPlay": bool(keys & {KEY_PLAY, KEY_PLAY_PAUSE}),
            "CanPause": bool(keys & {KEY_PAUSE, KEY_PLAY_PAUSE}),
        }

    def _changed_properties(self, old: MediaState | None, new: MediaState) -> dict:
        old_properties = self._properties(old)
        new_properties = self._properties(new)

        changed = {
            name: value
            for name, value in new_properties.items()
            if name != "Metadata" and old_properties[name] != value
        }

        is_new_title = old is None or old.title != new.title
        if is_new_title:
            changed["Metadata"] = new_properties["Metadata"]

        return changed

    def _send_properties_changed(self, changed: dict) -> None:
        message = QDBusMessage.createSignal(
            OBJECT_PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged"
        )
        message.setArguments(
            [
                PLAYER_INTERFACE,
                changed,
                # a plain list goes over as av, the spec's is as
                QDBusArgument([], QMetaType.Type.QStringList.value),
            ]
        )
        self._bus.send(message)

    def _set_named(self, is_named: bool) -> None:
        if is_named == self._is_named:
            return

        if is_named:
            is_done = self._bus.registerService(SERVICE_NAME)
        else:
            is_done = self._bus.unregisterService(SERVICE_NAME)

        if not is_done:
            error = self._bus.lastError().message()
            _log.warning(f"D-Bus name {SERVICE_NAME} not changed: {error}")
            return

        self._is_named = is_named
