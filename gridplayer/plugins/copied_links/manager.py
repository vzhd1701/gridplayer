from collections.abc import Callable, Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Any

from PyQt6.QtCore import QMimeData, Qt
from PyQt6.QtWidgets import QApplication

from gridplayer.params.app_dir import get_app_data_dir
from gridplayer.player.managers.base import ManagerBase
from gridplayer.plugins.copied_links.last_used import LastUsed
from gridplayer.plugins.copied_links.links import is_from_site, is_to_file, link_in
from gridplayer.plugins.copied_links.paths import is_on_network, path_in
from gridplayer.plugins.copied_links.reader import CopiedReader
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.media_lists.web_lists import (
    is_web_list_url,
    video_in_list,
    without_list,
)
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import running_app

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


class CopiedLinksManager(ManagerBase):
    """Opens what is copied in any program, if it is a link to a video."""

    name = "copied_links"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # off till it's ticked again or the player is closed: whether it is on
        # at all is for the Plugins page
        self._is_watching = True

        self._last_used = LastUsed(get_app_data_dir() / self.name)

        self._reader = CopiedReader(self._is_for_this, self)
        self._reader.heard.connect(self._forget_path)
        self._reader.copied.connect(self._open_copied)

        # the path copied last, while it is looked for
        self._looked_for: Path | None = None
        self._off_thread = OffThread(self, mostly_waits=True)
        self._off_thread.done.connect(self._open_found)

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {"toggle_watching": self.toggle_watching}

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {"is_watching": self.is_watching}

    def start(self) -> None:
        self._last_used.start()

        self._reader.start()
        running_app().applicationStateChanged.connect(self._state_changed)

    def stop(self) -> None:
        # first: the others raise where it failed before they were connected
        self._last_used.stop()
        self._reader.stop()
        running_app().applicationStateChanged.disconnect(self._state_changed)

    def is_watching(self) -> bool:
        return self._is_watching

    def toggle_watching(self) -> None:
        self._is_watching = not self._is_watching

        # while it is off, what is copied is for the other players open
        if self._is_watching:
            self._last_used.start()
        else:
            self._last_used.stop()

    def _state_changed(self, state: Qt.ApplicationState) -> None:
        if state == Qt.ApplicationState.ApplicationActive:
            self._last_used.used()

    def _is_for_this(self) -> bool:
        return (
            self._is_watching
            # one copied for a box in a dialog, "Add URL(s)" say, is meant for it
            and QApplication.activeModalWidget() is None
            and self._last_used.is_this()
        )

    def _forget_path(self) -> None:
        self._looked_for = None

    def _open_copied(self, data: QMimeData) -> None:
        link = link_in(data.text())
        if link is not None:
            if self._is_video(link):
                self._open(_without_its_list(link))
            return

        path = path_in(data) if Settings().get("copied_links/paths") else None
        if path is not None:
            self._look_for(path)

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

    def _open_found(
        self, _what: str, path: Path | None, error: Exception | None
    ) -> None:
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
