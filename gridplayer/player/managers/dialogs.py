from collections.abc import Callable, Mapping, Sequence

from PyQt6.QtCore import Qt, QTimer, pyqtSlot

from gridplayer.dialogs import excepthook
from gridplayer.dialogs.about import AboutDialog
from gridplayer.dialogs.add_choice import show_failed
from gridplayer.player.managers.base import ManagerBase
from gridplayer.utils import plugin_guard
from gridplayer.utils.qt import translate
from gridplayer.widgets.messagebox import QCustomMessageBox


class DialogsManager(ManagerBase):
    name = "dialogs"

    connections = (
        ("video_driver.crashed", "player_crashed"),
        ("video_blocks.player_crashed", "player_crashed"),
    )

    def start(self) -> None:
        # from any thread, and never in the middle of what a plugin was called
        # for, which a window would hold up
        plugin_guard.failures.failed.connect(
            self._tell_plugin_failures, Qt.ConnectionType.QueuedConnection
        )

        # of those that couldn't be loaded, once the player is up
        QTimer.singleShot(0, self._tell_plugin_failures)

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "about": self.about,
        }

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "warning": self.warning,
        }

    def about(self) -> None:
        dialog = AboutDialog(self.parent())
        dialog.exec()
        dialog.deleteLater()

    @pyqtSlot()
    def _tell_plugin_failures(self) -> None:
        # it couldn't be clicked: told again once the drag is over
        if excepthook.is_dragging():
            return

        for guard in plugin_guard.failures.take():
            QCustomMessageBox.warning(
                self.parent(),
                translate("Dialog", "Warning"),
                #: PLUGIN is a plugin's name, as "Open Copied Links"
                translate("Dialog", "The plugin {PLUGIN} stopped working").format(
                    PLUGIN=guard.title
                ),
                info=translate(
                    "Dialog",
                    "It is off until you restart GridPlayer. The log says what"
                    " went wrong.",
                ),
            )

    @pyqtSlot(str)
    def player_crashed(self, traceback_txt: str) -> None:
        """A player broke: said as the app's own exceptions are, and the app
        ends."""

        excepthook.fatal(traceback_txt)

    @pyqtSlot(str)
    def error(self, message: str) -> None:
        QCustomMessageBox.critical(self.parent(), translate("Dialog", "Error"), message)

    @pyqtSlot(str)
    def warning(self, message: str) -> None:
        QCustomMessageBox.warning(
            self.parent(), translate("Dialog", "Warning"), message
        )

    @pyqtSlot(object, bool)
    def failed(self, failed: Sequence[tuple[str, str]], is_nothing_added: bool) -> None:
        show_failed(failed, is_nothing_added, self.parent())
