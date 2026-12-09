"""Whether a newer version is out, asked on startup if the user wants it.

Asked a few seconds in (gridplayer.main.run), off the interface thread, and
only once the time chosen has passed since the last check. A check counts
once it has been said what it found: one that fails, or whose news the app
closes before it can show, is made again on the next start. What it finds
waits for the user to be done with any dialog before it is shown.
"""

from datetime import UTC, datetime

from PyQt6.QtCore import QTimer

from gridplayer.dialogs.update_notice import show_update
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.network_errors import log_failure
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import is_modal_open
from gridplayer.utils.update_check import is_due, newer_release

# how long a notice waits for a dialog in the way to be closed
BUSY_RETRY_MS = 5000


class UpdateCheckManager(ManagerBase):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._off_thread = OffThread(self)
        self._off_thread.done.connect(self._checked)

    def check_if_due(self):
        settings = Settings()

        if not settings.get("player/update_check"):
            return

        if not is_due(
            settings.get("player/update_last_check"),
            settings.get("player/update_check_interval"),
            datetime.now(UTC),
        ):
            return

        self._off_thread.run(
            "update_check", newer_release, settings.get("player/update_check_dev")
        )

    def _checked(self, _what, release, error):
        if error is not None:
            log_failure(self._log, "Update check failed", error)
            return

        if release is None:
            self._log.debug("No newer version out")
            self._note_checked()
            return

        if str(release.version) == Settings().get("player/update_skipped"):
            self._log.debug(f"Version {release.version} is out, skipped")
            self._note_checked()
            return

        self._log.info(f"Version {release.version} is out")

        self._show(release)

    def _show(self, release):
        if is_modal_open():
            QTimer.singleShot(BUSY_RETRY_MS, lambda: self._show(release))
            return

        show_update(self.parent(), release)

        self._note_checked()

    def _note_checked(self):
        Settings().set("player/update_last_check", datetime.now(UTC).timestamp())
