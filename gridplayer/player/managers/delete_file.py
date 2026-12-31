"""The active video's file deleted, to the Recycle Bin or the Trash or
permanently, as the settings say, and every cell that had it open gone
on to its next video, as Next would put it there; a cell with no other
to go on to closed.

The cells let go of the file first: Windows moves no file that is open.
In a Flatpak or a Snap the Trash portal answers later, the player going on
meanwhile; no other file is deleted before it has.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from PyQt6 import sip
from PyQt6.QtWidgets import QMessageBox

from gridplayer.models.media_list import file_key
from gridplayer.params import env
from gridplayer.params.static import DeleteMode
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.media_lists.list_files import is_list_path
from gridplayer.utils.media_lists.list_refresh import with_removed
from gridplayer.utils.qt import translate
from gridplayer.utils.system.trash import move_to_trash
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.video_block import VideoBlock


class DeleteFileManager(ManagerBase):
    name = "delete_file"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        # a file on its way to the Trash, the portal not done with it yet
        self._is_deleting = False

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "delete_active": self.cmd_delete_active_file,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "can_delete_active": self.is_active_deletable,
        }

    def is_active_deletable(self) -> bool:
        """Whether the active cell has a video file of its own to delete:
        not a link, and not a list file or a folder it reads, or failed
        to."""

        return self._active_deletable() is not None

    def _active_deletable(self) -> Path | None:
        if self._is_deleting:
            return None

        block = self._app.active_block.block

        if block is None or not block.has_video:
            return None

        params = block.video_params
        path = params.uri

        if not isinstance(path, Path) or params.read_as_list or is_list_path(path):
            return None

        return path

    def cmd_delete_active_file(self) -> None:
        path = self._active_deletable()

        if path is None:
            return

        # gone, or on a drive unplugged: nothing done with it, not even
        # taken off its lists
        if not self._is_there(path):
            QCustomMessageBox.critical(
                self.parent(),
                translate("Delete File", "Delete File"),
                _not_deleted_txt(path.name),
                info=translate("Delete File", "The file isn't there."),
            )
            return

        settings = Settings()
        is_permanent = settings.get("player/delete_mode") == DeleteMode.PERMANENT

        # and always where it isn't the file the menu was opened on
        is_asking = settings.get("player/ask_before_delete")
        if (is_asking or self._app.menu.is_video_gone()) and not self._is_confirmed(
            path, is_permanent
        ):
            return

        cells = self._cells_of(path)

        for cell in cells:
            cell.let_go_of_file()

        def deleted(is_gone: bool) -> None:
            self._is_deleting = False

            # those still there, and still on it: closed meanwhile, or gone on
            # to another video, or not
            left = [
                cell
                for cell in cells
                if not sip.isdeleted(cell)
                and not cell.is_closing
                and cell.take_file_back()
            ]

            if is_gone:
                self._go_on_from(path, left)
                return

            for cell in left:
                cell.reload()

        self._is_deleting = True
        self._delete(path, is_permanent, deleted)

    def _cells_of(self, path: Path) -> list[VideoBlock]:
        """The cells with the file open: as their own, or as the file a
        .strm file of theirs links to."""

        key = file_key(path)

        return [
            block
            for block in self._ctx.video_blocks
            if block.has_video
            and key
            in {
                file_key(uri)
                for uri in (block.video_params.uri, block.opening.played_uri)
                if isinstance(uri, Path)
            }
        ]

    def _go_on_from(self, path: Path, let_go: list[VideoBlock]) -> None:
        """The file is gone: off every list it was on, for reading the list
        again not to put it back, and every cell that had it open, those that
        let go of it and any that opened it since, on to its next video."""

        key = file_key(path)
        lists = self._ctx.lists

        for media_list in lists.lists():
            # a channel list's links passed over without a look
            gone = [
                item
                for item in media_list.items
                if isinstance(item.uri, Path) and file_key(item.uri) == key
            ]

            if not gone:
                continue

            gone_keys = {item.key for item in gone}
            kept = tuple(item for item in media_list.items if item.key not in gone_keys)

            lists.put(with_removed(media_list, gone).model_copy(update={"items": kept}))

        opened_since = [cell for cell in self._cells_of(path) if cell not in let_go]

        for cell in (*let_go, *opened_since):
            cell.navigation.go_on_from_deleted()

    def _is_there(self, path: Path) -> bool:
        try:
            return path.exists()
        except OSError:
            return False

    def _is_confirmed(self, path: Path, is_permanent: bool) -> bool:
        title = translate("Delete File", "Delete File")

        if is_permanent:
            return QCustomMessageBox.confirm(
                self.parent(),
                title,
                #: NAME is the file's name, as "film.mp4"
                translate("Delete File", "Delete {NAME} permanently?").format(
                    NAME=path.name
                ),
                translate("Delete File", "Delete Permanently"),
                info=_cant_undo_txt(),
                is_destructive=True,
                icon=QMessageBox.Icon.Warning,
            )

        return QCustomMessageBox.confirm(
            self.parent(),
            title,
            #: NAME is the file's name, as "film.mp4"
            translate("Delete File", "Delete {NAME}?").format(NAME=path.name),
            translate("Delete File", "Delete"),
            info=_goes_to_trash_txt(),
        )

    def _delete(
        self, path: Path, is_permanent: bool, done: Callable[[bool], None]
    ) -> None:
        """The file deleted, and done told whether it is gone: to the
        Trash, or permanently, where the settings say so, or there could
        be no Trash and the viewer says so."""

        if is_permanent:
            done(self._delete_permanently(path))
            return

        def trashed(is_moved: bool) -> None:
            if is_moved:
                done(True)
            elif not self._is_permanent_confirmed(path):
                done(False)
            else:
                done(self._delete_permanently(path))

        move_to_trash(path, trashed)

    def _is_permanent_confirmed(self, path: Path) -> bool:
        return QCustomMessageBox.confirm(
            self.parent(),
            translate("Delete File", "Delete File"),
            _not_moved_txt(path.name),
            translate("Delete File", "Delete Permanently"),
            info=translate(
                "Delete File", "Delete it permanently? This can't be undone."
            ),
            is_destructive=True,
            icon=QMessageBox.Icon.Warning,
        )

    def _delete_permanently(self, path: Path) -> bool:
        try:
            path.unlink()
        except FileNotFoundError:
            return True
        except OSError as e:
            QCustomMessageBox.critical(
                self.parent(),
                translate("Delete File", "Delete File"),
                _not_deleted_txt(path.name),
                info=e.strerror or str(e),
            )
            return False

        return True


def _not_deleted_txt(name: str) -> str:
    #: NAME is the file's name, as "film.mp4"
    return translate("Delete File", "Couldn't delete {NAME}").format(NAME=name)


def _cant_undo_txt() -> str:
    return translate("Delete File", "This can't be undone.")


def _goes_to_trash_txt() -> str:
    if env.IS_WINDOWS:
        #: Windows only
        return translate("Delete File", "It goes to the Recycle Bin.")

    #: macOS and Linux only
    return translate("Delete File", "It goes to the Trash.")


def _not_moved_txt(name: str) -> str:
    if env.IS_WINDOWS:
        #: Windows only; NAME is the file's name, as "film.mp4"
        text = translate("Delete File", "Couldn't move {NAME} to the Recycle Bin")
    else:
        #: macOS and Linux only; NAME is the file's name, as "film.mp4"
        text = translate("Delete File", "Couldn't move {NAME} to the Trash")

    return text.format(NAME=name)
