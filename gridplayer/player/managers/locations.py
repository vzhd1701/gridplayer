"""Where the videos are: copied out, shown in their folder, opened elsewhere.

None of it asks for a video that plays. A file that is gone or a stream
that fails is when its name is wanted most, so these go by the address
the video was given and never through the active video's own commands,
which a video that cannot play drops.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QProcess, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication

from gridplayer.params import env
from gridplayer.player.managers.base import ManagerBase
from gridplayer.utils.system.show_in_folder import FolderRevealer
from gridplayer.utils.video.url_at_time import url_at_time


class LocationsManager(ManagerBase):
    name = "locations"

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._revealer = FolderRevealer(parent=self)

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "copy_active_file_name": self.cmd_copy_active_file_name,
            "copy_active_file_path": self.cmd_copy_active_file_path,
            "show_active_in_folder": self.cmd_show_active_in_folder,
            "copy_active_url": self.cmd_copy_active_url,
            "copy_active_url_at_time": self.cmd_copy_active_url_at_time,
            "open_active_url": self.cmd_open_active_url,
            "copy_all": self.cmd_copy_all_locations,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "active_is_file": self.is_active_file,
            "active_is_url": self.is_active_url,
            "active_is_web_url": self.is_active_web_url,
            "active_has_url_at_time": self.is_active_url_at_time,
        }

    @property
    def _active_uri(self) -> Path | str | None:
        block = self._app.active_block.block

        if block is None or not block.has_video:
            return None

        return block.video_params.uri

    @property
    def _active_file(self) -> Path | None:
        uri = self._active_uri

        return uri if isinstance(uri, Path) else None

    @property
    def _active_url(self) -> str | None:
        uri = self._active_uri

        return uri if isinstance(uri, str) else None

    @property
    def _active_web_url(self) -> str | None:
        url = self._active_url

        if url is None or not url.startswith(("http://", "https://")):
            return None

        return url

    def is_active_file(self) -> bool:
        return self._active_file is not None

    def is_active_url(self) -> bool:
        return self._active_url is not None

    def is_active_web_url(self) -> bool:
        return self._active_web_url is not None

    def is_active_url_at_time(self) -> bool:
        return self._active_url_at_time() is not None

    def cmd_copy_active_file_name(self) -> None:
        path = self._active_file

        if path is not None:
            _copy(path.name)

    def cmd_copy_active_file_path(self) -> None:
        path = self._active_file

        if path is not None:
            _copy(str(path))

    def cmd_show_active_in_folder(self) -> None:
        path = self._active_file

        if path is not None:
            self._revealer.show(path)

    def cmd_copy_active_url(self) -> None:
        url = self._active_url

        if url is not None:
            _copy(url)

    def cmd_copy_active_url_at_time(self) -> None:
        url = self._active_url_at_time()

        if url is not None:
            _copy(url)

    def cmd_open_active_url(self) -> None:
        url = self._active_web_url

        if url is None:
            return

        if env.IS_SNAP:
            # https://forum.snapcraft.io/t/xdg-open-or-gvfs-open-qdesktopservices-openurl-file-somelocation-file-txt-wont-open-the-file/16824
            QProcess.startDetached("xdg-open", [url])
        else:
            QDesktopServices.openUrl(QUrl(url))

    def cmd_copy_all_locations(self) -> None:
        """Every video's file or address, a line each, as the grid has them.

        Which is what Add from Clipboard takes, to put them all back.
        """

        blocks = self._ctx.video_blocks.blocks_for_ids(self._app.grid.layout_order())

        locations = [str(block.video_params.uri) for block in blocks if block.has_video]

        if locations:
            _copy("\n".join(locations))

    def _active_url_at_time(self) -> str | None:
        """Where the active video is playing now, as its site would have it.

        Only for one that has a now to give: one that has started, and
        not a live one, whose now is the only place it can be opened at.
        """

        url = self._active_url

        if url is None:
            return None

        block = self._app.active_block.block

        if block is None or not block.is_video_initialized or block.is_live:
            return None

        return url_at_time(url, block.time, block.load.youtube_id)


def _copy(text: str) -> None:
    QApplication.clipboard().setText(text)
