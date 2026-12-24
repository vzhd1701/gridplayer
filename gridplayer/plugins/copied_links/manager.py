import time
from pathlib import Path
from types import MappingProxyType
from typing import cast

from PyQt6.QtCore import QMimeData, Qt, QTimer
from PyQt6.QtGui import QClipboard
from PyQt6.QtWidgets import QApplication

from gridplayer.params.app_dir import get_app_data_dir
from gridplayer.player.managers.base import ManagerBase
from gridplayer.plugins.copied_links.last_used import LastUsed
from gridplayer.plugins.copied_links.links import is_from_site, is_to_file, link_in
from gridplayer.plugins.copied_links.paths import is_on_network, path_in
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.web_lists import is_web_list_url, video_in_list, without_list

ACTIONS = MappingProxyType(
    {
        "copied_links.watch": {
            #: a menu item that is ticked while a link copied anywhere is opened
            "title": later.translate("Actions", "Open Copied Links"),
            "icon": "copied-links",
            "func": "copied_links.toggle_watching",
            "check_if": "copied_links.is_watching",
        },
    }
)

# some programs copy in a few goes, and are told of at each
READ_AFTER_MS = 100

# while another program holds the clipboard, Windows gives nothing of it: read
# again then, this many times
READS = 3
READ_AGAIN_AFTER_MS = 300

# on macOS, how long after coming back to the app what it hears of was copied
# elsewhere
CAME_BACK_S = 1


class CopiedLinksManager(ManagerBase):
    """Hears of what is copied in any program, and opens it if it is a link to
    a video.

    On Windows and X11 Qt tells of it there and then. On macOS and Wayland
    only once the app is come back to, of the last thing copied; on Wayland
    each time, copied since or not."""

    name = "copied_links"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # off till it's ticked again or the player is closed: whether it is on
        # at all is for the Plugins page
        self._is_watching = True

        self._clipboard = cast("QClipboard", QApplication.clipboard())
        self._last_used = LastUsed(get_app_data_dir() / self.name)
        self._came_back_at = 0.0

        # what was copied last, on Wayland; None before anything was heard of
        self._last_text: str | None = None

        # the path copied last, while it is looked for
        self._looked_for: Path | None = None
        self._off_thread = OffThread(self)
        self._off_thread.done.connect(self._open_found)

        self._reads_left = 0
        self._read_timer = QTimer(self)
        self._read_timer.setSingleShot(True)
        self._read_timer.timeout.connect(self._read)

    @property
    def does(self):
        return {"toggle_watching": self.toggle_watching}

    @property
    def asks(self):
        return {"is_watching": self.is_watching}

    def start(self):
        self._last_used.start()

        self._clipboard.dataChanged.connect(self._heard)
        QApplication.instance().applicationStateChanged.connect(self._state_changed)

    def stop(self):
        self._clipboard.dataChanged.disconnect(self._heard)
        QApplication.instance().applicationStateChanged.disconnect(self._state_changed)

        self._read_timer.stop()
        self._last_used.stop()

    def is_watching(self) -> bool:
        return self._is_watching

    def toggle_watching(self):
        self._is_watching = not self._is_watching

        # while it is off, what is copied is for the other players open
        if self._is_watching:
            self._last_used.start()
        else:
            self._last_used.stop()

    def _state_changed(self, state: Qt.ApplicationState):
        if state != Qt.ApplicationState.ApplicationActive:
            return

        self._came_back_at = time.monotonic()
        self._last_used.used()

        if _is_wayland() and self._last_text is None:
            data = self._clipboard.mimeData()
            if data is None or not data.formats():
                # nothing was there before the player, which isn't told of
                self._last_text = ""

    def _heard(self):
        self._looked_for = None
        self._reads_left = READS
        self._read_timer.start(READ_AFTER_MS)

    def _read(self):
        data = None

        if _is_wayland():
            # once: noted as told of here, it would be let go of if it did not
            # come again below
            data = self._copied()
            if data is None:
                self._read_again()
                return
            if self._is_told_of_again(data.text()):
                return

        if not self._is_watching:
            return

        # a link copied for a box in a dialog, "Add URL(s)" say, is meant for it
        if QApplication.activeModalWidget() is not None or self._is_own_copy():
            return

        # asked before the clipboard is read, for the others to leave it alone
        if not self._last_used.is_this():
            return

        if data is None:
            data = self._copied()
        if data is None:
            self._read_again()
            return

        link = link_in(data.text())
        if link is not None:
            if self._is_video(link):
                self._open(_without_its_list(link))
            return

        path = path_in(data) if Settings().get("copied_links/paths") else None
        if path is not None:
            self._look_for(path)

    def _copied(self) -> QMimeData | None:
        """What was copied, None while it can't be read yet: nothing is there
        while another program holds the clipboard, and on Wayland its text is
        empty while the program it was copied in is slow to give it."""

        data = self._clipboard.mimeData()
        if data is None or not data.formats():
            return None
        return None if data.hasText() and not data.text() else data

    def _read_again(self):
        self._reads_left -= 1
        if self._reads_left > 0:
            self._read_timer.start(READ_AGAIN_AFTER_MS)

    def _look_for(self, path: Path) -> None:
        """Whether the file is there: on a thread, as a drive asleep or a
        computer that doesn't answer would hold the player up."""

        self._looked_for = path
        self._off_thread.run(
            "copied path",
            _if_to_open,
            path,
            Settings().get("copied_links/network_paths"),
        )

    def _open_found(self, _what: str, path: Path | None, error: Exception | None):
        if error is not None:
            self._log.warning(f"A path copied can't be looked at: {error}")

        # none, or something else was copied since, or it was switched off
        if path is None or path != self._looked_for or not self._is_watching:
            return

        self._looked_for = None
        self._open(path)

    def _open(self, uri: str | Path) -> None:
        if any(video.uri == uri for video in self._ctx.video_blocks.videos):
            return

        self._log.info("Opening what was copied")
        self._app.add_videos.add_media([uri])

    def _is_own_copy(self) -> bool:
        """Whether it was copied in this player."""

        if QApplication.platformName() == "cocoa":
            # where Qt can't tell, but hears of another program's only then
            return time.monotonic() - self._came_back_at > CAME_BACK_S

        return self._clipboard.ownsClipboard()

    def _is_told_of_again(self, text: str) -> bool:
        """On Wayland, whether it was there before the player was come back to,
        or before it was started."""

        last, self._last_text = self._last_text, text
        return last is None or last == text

    def _is_video(self, link: str) -> bool:
        settings = Settings()

        return (settings.get("copied_links/files") and is_to_file(link)) or (
            settings.get("copied_links/from_sites")
            and is_from_site(link, settings.get("copied_links/sites"))
        )


def _if_to_open(path: Path, is_network_too: bool) -> Path | None:
    is_wanted = is_network_too or not is_on_network(path)
    return path if is_wanted and path.is_file() else None


def _without_its_list(link: str) -> str:
    """A video copied from within a playlist as that video alone: asked which
    is meant, the viewer would have to leave where they copy."""

    if is_web_list_url(link) and video_in_list(link):
        return without_list(link)
    return link


def _is_wayland() -> bool:
    return QApplication.platformName() == "wayland"
