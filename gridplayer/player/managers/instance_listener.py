from typing import Any

from PyQt6.QtCore import QTimer, pyqtSignal

from gridplayer.params import env
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.qt import qt_connect
from gridplayer.utils.system.single_instance import Listener


class InstanceListenerManager(ManagerBase):
    name = "instance_listener"
    platforms = frozenset({"windows", "linux"})

    files_opened = pyqtSignal(list)
    activate_requested = pyqtSignal()

    connections = (
        # the window back from the tray before the files come in
        ("activate_requested", "window_state.activate_window"),
        ("files_opened", "playlist.process_arguments"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._instance_listener = Listener()

        qt_connect(
            (self._instance_listener.activate, self.activate_requested),
            (self._instance_listener.open_files, self.files_opened),
        )

    def start(self) -> None:
        if env.IS_NEW_INSTANCE or not Settings().get("player/one_instance"):
            return

        QTimer.singleShot(0, self._instance_listener.start)

    def stop(self) -> None:
        self._instance_listener.cleanup()
