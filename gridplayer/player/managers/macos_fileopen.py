import subprocess
from collections.abc import Callable, Mapping

from PyQt6.QtCore import QEvent, pyqtSignal
from PyQt6.QtGui import QFileOpenEvent

from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.system.single_instance import is_the_only_instance
from gridplayer.version import __app_name__


class MacOSFileOpenManager(ManagerBase):
    name = "macos_fileopen"
    platforms = frozenset({"macos"})

    file_opened = pyqtSignal(list)

    connections = (("file_opened", "playlist.process_arguments"),)

    event_filters = (EventFilter(FilterScope.APP, 10),)

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {QEvent.Type.FileOpen: self.handle_macos_fileopen}

    def handle_macos_fileopen(self, event: QFileOpenEvent) -> None:
        input_file = event.file()

        if not input_file:
            return

        Settings().sync()

        is_empty = not self._ctx.video_blocks
        is_only_empty = is_the_only_instance() and is_empty

        if Settings().get("player/one_instance") or is_only_empty:
            self.file_opened.emit([input_file])
        else:
            subprocess.run(
                [
                    "open",
                    "-n",
                    f"/Applications/{__app_name__}.app",
                    "--args",
                    input_file,
                ]
            )
