"""The active video's file deleted, to the Recycle Bin or the Trash or
permanently, as the settings say, and every cell that had it open gone
on to its next video, as Next would put it there; a cell with no other
to go on to closed.

The cells let go of the file first: Windows moves no file that is open.
"""

from pathlib import Path

from PyQt6.QtWidgets import QMessageBox

from gridplayer.dialogs.messagebox import QCustomMessageBox
from gridplayer.params import env
from gridplayer.params.static import DeleteMode
from gridplayer.player.managers.base import ManagerBase
from gridplayer.settings import Settings
from gridplayer.utils.bookmarks import file_key
from gridplayer.utils.list_files import is_list_path
from gridplayer.utils.list_refresh import with_removed
from gridplayer.utils.qt import translate
from gridplayer.utils.trash import move_to_trash


class DeleteFileManager(ManagerBase):
    @property
    def commands(self):
        return {
            "is_active_deletable": self.is_active_deletable,
            "delete_active_file": self.cmd_delete_active_file,
        }

    def is_active_deletable(self) -> bool:
        """Whether the active cell has a video file of its own to delete:
        not a link, and not a list file or a folder it reads, or failed
        to."""

        block = self._ctx.active_block

        if block is None or block.video_params is None or not block.is_local_file:
            return False

        params = block.video_params

        return not params.read_as_list and not is_list_path(params.uri)

    def cmd_delete_active_file(self):
        if not self.is_active_deletable():
            return

        path = self._ctx.active_block.video_params.uri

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

        if settings.get("player/ask_before_delete") and not self._is_confirmed(
            path, is_permanent
        ):
            return

        cells = self._cells_of(path)

        for cell in cells:
            cell.release_player()

        if not self._delete(path, is_permanent):
            for cell in cells:
                cell.reload()
            return

        self._go_on_from(path)

    def _cells_of(self, path: Path) -> list:
        """The cells with the file open: as their own, or as the file a
        .strm file of theirs links to."""

        key = file_key(path)

        return [
            block
            for block in self._ctx.video_blocks
            if block.video_params is not None
            and key
            in {
                file_key(uri)
                for uri in (block.video_params.uri, block.played_uri)
                if isinstance(uri, Path)
            }
        ]

    def _go_on_from(self, path: Path):
        """The file is gone: off every list it was on, for reading the list
        again not to put it back, and every cell that had it open on to its
        next video."""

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

        for cell in self._cells_of(path):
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

    def _delete(self, path: Path, is_permanent: bool) -> bool:
        """Whether the file is gone: to the Trash, or permanently, where
        the settings say so, or there could be no Trash and the viewer
        says so."""

        if not is_permanent:
            if move_to_trash(path):
                return True

            if not self._is_permanent_confirmed(path):
                return False

        return self._delete_permanently(path)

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
