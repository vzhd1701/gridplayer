"""The active video again, in a new cell right after its own: from where it
is, paused or playing as it is, seen as it is, and muted, or the two would
play over each other.

It plays from the same list, if any, going along it on its own: where a
cell is on a list is its own. Bookmarks kept per cell come along; shared
ones are the file's, and there already.
"""

from collections.abc import Callable, Mapping
from uuid import uuid4

from PyQt6.QtCore import pyqtSignal

from gridplayer.player.managers.base import ManagerBase
from gridplayer.utils.qt import translate


class DuplicateManager(ManagerBase):
    name = "duplicate"

    warning = pyqtSignal(str)

    connections = (("warning", "dialogs.warning"),)

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "duplicate_active": self.cmd_duplicate_active,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "can_duplicate_active": self.is_active_duplicable,
        }

    def is_active_duplicable(self) -> bool:
        block = self._app.active_block.block

        # still waiting for its list to be read: nothing to copy yet
        return (
            block is not None
            and block.has_video
            and not block.video_params.read_as_list
        )

    def cmd_duplicate_active(self) -> None:
        block = self._app.active_block.block

        if block is None or not block.has_video or not self.is_active_duplicable():
            return

        if self._app.grid.free_capacity() == 0:
            self.warning.emit(
                translate("Warning", "No room for a copy. Make the grid bigger.")
            )
            return

        video = block.video_params.model_copy(
            deep=True, update={"id": uuid4(), "is_muted": True}
        )

        self._app.grid.add_video_after(video, block)

        # Free Tiles with no room, and arranging them turned down
        if self._ctx.video_blocks.by_video_id(video.id) is None:
            return

        self._ctx.bookmarks.add(video.uri, video.id, block.bookmarks)
