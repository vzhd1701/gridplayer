import weakref
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QDir, QTimer, pyqtBoundSignal, pyqtSignal
from PyQt6.QtWidgets import QFileDialog, QMessageBox

from gridplayer.dialogs.playlist_settings import PlaylistSettingsDialog
from gridplayer.models.grid_state import GridState
from gridplayer.models.media_list import MediaList
from gridplayer.models.playlist import Playlist, UnsupportedPlaylistVersion
from gridplayer.models.video import (
    Video,
    default_audio_selection,
    default_subtitle_selection,
)
from gridplayer.params.settings_bindings import VIDEO_PARAM_ATTRS
from gridplayer.params.static import UnsavedChangesMode, WindowState
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.single_mode import video_name
from gridplayer.playlist_settings import (
    PlaylistSettings,
    grid_overrides_from_state,
    grid_state_for_dump,
    overrides_from_playlist,
)
from gridplayer.settings import Settings
from gridplayer.utils.media_lists.files import get_playlist_path
from gridplayer.utils.qt import is_modal_open, translate
from gridplayer.version import __display_name__
from gridplayer.widgets.messagebox import QCustomMessageBox

if TYPE_CHECKING:
    # the playlist as it is written, but for its lists, and those
    _Rest = tuple[int, tuple[dict[Path | str, int], ...]]
    _State = tuple[_Rest, tuple[MediaList, ...]]
    # the same as it was saved, see _held_lightly
    _SavedState = tuple[_Rest, tuple[MediaList | weakref.ref[MediaList], ...]]


_TITLE_REFRESH_MS = 500


def window_title(video_title: str | None, playlist_path: Path | None) -> str:
    """The window's title, "" to leave it to Qt: the playlist file's name,
    or the app's. [*] is where Qt puts the * of a playlist with changes."""

    if video_title is None:
        return ""

    # [*] of a name's own, said as [*][*], is shown as it is
    video_title = video_title.replace("[*]", "[*][*]")

    if playlist_path is None:
        return f"{video_title} - {__display_name__}"

    playlist_name = playlist_path.name.replace("[*]", "[*][*]")

    return f"{video_title} - {playlist_name}[*]"


# how often files sent from outside look for the dialog they wait on to close
_ARGUMENTS_WAIT_MS = 250


class PlaylistManager(ManagerBase):
    name = "playlist"

    playlist_closed = pyqtSignal()
    playlist_file_loaded = pyqtSignal(Path)
    playlist_saved = pyqtSignal(Path)
    window_state_loaded = pyqtSignal(WindowState)
    grid_state_loaded = pyqtSignal(GridState)
    snapshots_loaded = pyqtSignal(dict)
    # the files' bookmarks, and the ids of the videos about to open
    bookmarks_loaded = pyqtSignal(list, list)
    # the lists the cells play from
    lists_loaded = pyqtSignal(list)
    videos_loaded = pyqtSignal(list)

    alert = pyqtSignal()
    error = pyqtSignal(str)
    warning = pyqtSignal(str)

    connections = (
        ("s.arguments_received", "process_arguments"),
        ("s.restore_requested", "restore_last_playlist"),
        ("playlist_file_loaded", "recent_list.add_recent_playlist"),
        ("playlist_saved", "recent_list.add_recent_playlist"),
        ("playlist_closed", "video_blocks.close_all"),
        ("playlist_closed", "window_state.restore_initial_size"),
        ("video_blocks.video_count_changed", "update_window_title"),
        ("video_blocks.videos_reloaded", "update_window_title"),
        ("single_mode.mode_changed", "update_window_title"),
        ("window_state_loaded", "window_state.restore_window_state"),
        ("grid_state_loaded", "grid.set_grid_state"),
        ("snapshots_loaded", "snapshots.set_snapshots"),
        ("videos_loaded", "video_blocks.add_videos"),
        ("alert", "window_state.activate_window"),
        ("error", "dialogs.error"),
        ("warning", "dialogs.warning"),
    )

    on_settings = (("player/video_title_in_window", "update_window_title"),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._saved_playlist_path: Path | None = None
        self._saved_playlist_state: _SavedState | None = None
        # the file has what couldn't be read of it, till it is saved
        self._is_part_left_out = False

        # the title set, "" leaving it to the playlist's file or the app;
        # kept, as windowTitle() gives the file's name when it is ""
        self._window_title = ""

        # a video's title comes when it loads, a stream's may change: no
        # signal says so for every one of them
        self._title_timer = QTimer(self)
        self._title_timer.setInterval(_TITLE_REFRESH_MS)
        self._title_timer.timeout.connect(self.update_window_title)

        # files and playlists sent from outside while a dialog was open
        self._waiting_arguments: list[list[str]] = []
        self._arguments_timer = QTimer(self)
        self._arguments_timer.setInterval(_ARGUMENTS_WAIT_MS)
        self._arguments_timer.timeout.connect(self._process_waiting_arguments)

    def start(self) -> None:
        self._set_saved_playlist(None)
        self._title_timer.start()

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "open": self.cmd_open_playlist,
            "save": self.cmd_save_playlist,
            "save_as": self.cmd_save_playlist_as,
            "close": self.cmd_close_playlist,
            "toggle_shuffle_on_load": self.toggle_shuffle_on_load,
            "settings": self.cmd_playlist_settings,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_changed": self._is_playlist_changed,
            "is_saved": lambda: self._saved_playlist_path is not None,
            "is_shuffle_on_load": self.is_shuffle_on_load,
        }

    def saved_playlist_path(self) -> Path | None:
        return self._saved_playlist_path

    def remember_last_playlist(self) -> None:
        """Keep the playlist file that is open as the player closes.

        Synced here because the player ends with os._exit, which leaves
        nothing to write what QSettings still has pending.
        """

        path = self._saved_playlist_path

        if path is None or not Settings().get("player/reopen_last_playlist"):
            Settings().set("last_playlist", "")
        else:
            Settings().set("last_playlist", str(path))

        Settings().sync()

    def restore_last_playlist(self) -> None:
        """Open the playlist that was open when the player was last closed.

        Not over anything opened meanwhile, such as a file sent from the
        file manager. Forgotten before it opens, and remembered again on a
        clean close: a playlist that brings the player down would otherwise
        bring it down on every start.
        """

        if not Settings().get("player/reopen_last_playlist"):
            return

        last_playlist = Settings().get("last_playlist")

        if not last_playlist:
            return

        if self._saved_playlist_path is not None or self._ctx.video_blocks:
            return

        path = Path(last_playlist)

        # a drive that isn't there today is no reason for an error on start
        if not path.is_file():
            self._log.info(f"Last playlist not found: {path}")
            return

        Settings().set("last_playlist", "")
        Settings().sync()

        self.load_playlist_file(path)

    def is_shuffle_on_load(self) -> bool:
        return PlaylistSettings().get("playlist/shuffle_on_load")

    def toggle_shuffle_on_load(self) -> None:
        PlaylistSettings().set(
            "playlist/shuffle_on_load", not self.is_shuffle_on_load()
        )

    def cmd_playlist_settings(self, page: str = "playlist") -> None:
        """The Playlist window, open at a page: "playlist", "video",
        "bookmarks" or "lists"."""

        # over the player and what is open beside it: the List window open
        # on a cell would be out of reach under it
        if not self._app.lists.let_go_of_list_window():
            return

        dialog = PlaylistSettingsDialog(
            overrides=PlaylistSettings().as_dict(),
            grid_state=self._app.grid.grid_state(),
            parent=self.parent(),
            parts={
                "bookmarks": self._app.bookmarks.bookmarks_page,
                "lists": self._app.lists.lists_page,
            },
            page=page,
            has_videos=len(self._ctx.video_blocks) > 0,
        )
        try:
            if not dialog.exec():
                return
            PlaylistSettings().replace(
                self._with_bookmarks_sharing_confirmed(dialog.result_overrides())
            )
            self._app.grid.apply_grid_config(
                dialog.result_grid_state(self._app.grid.grid_state())
            )
            if dialog.is_for_all_videos:
                self._give_videos_here(dialog.video_changes())
        finally:
            dialog.deleteLater()

    def _give_videos_here(self, changes: dict[str, Any]) -> None:
        """What was changed for new videos made the videos' already here
        too, each checked as its video's own would be."""

        # the same for every video; and parts of a field, as its effects,
        # set in each video's own
        update: dict[str, Any] = {}
        parts: dict[str, dict[str, Any]] = {}
        for key, value in changes.items():
            field = VIDEO_PARAM_ATTRS[key]
            if key == "video_defaults/audio_track_mode":
                value = default_audio_selection()
            elif key == "video_defaults/subtitle_track_mode":
                value = default_subtitle_selection()
            if "." in field:
                field, part = field.split(".", 1)
                parts.setdefault(field, {})[part] = value
            else:
                update[field] = value

        for block in list(self._ctx.video_blocks):
            own: dict[str, Any] = {
                field: _with_parts(getattr(block.video_params, field), changed)
                for field, changed in parts.items()
            }
            checked = Video(uri=block.video_params.uri, **update, **own)
            block.adopt_defaults(
                {field: getattr(checked, field) for field in update.keys() | own}
            )

    def _with_bookmarks_sharing_confirmed(
        self, overrides: dict[str, Any]
    ) -> dict[str, Any]:
        """The overrides, but for the bookmarks' sharing where the viewer
        thought better of the change: those stay as they are."""

        key = "playlist/bookmarks_shared"
        is_shared = overrides.get(key, Settings().get(key))

        if self._app.bookmarks.confirm_bookmarks_shared(is_shared):
            return overrides

        return {**overrides, key: not is_shared}

    def cmd_open_playlist(self) -> None:
        dialog = QFileDialog(
            parent=self.parent(),
            caption=translate("Dialog - Open Playlist", "Open Playlist", "Header"),
        )
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)

        dialog.setNameFilter(
            "{} (*.gpls)".format(
                translate(
                    "Dialog - Open Playlist", "GridPlayer Playlists", "File format"
                )
            )
        )

        if dialog.exec():
            files = dialog.selectedFiles()

            if files:
                self.load_playlist_file(Path(files[0]))

    def cmd_close_playlist(self) -> bool:
        """Ask about unsaved changes, then close the playlist."""
        if not self.check_playlist_save():
            return False

        self.cmd_force_close_playlist()

        return True

    def cmd_force_close_playlist(self) -> None:
        """Close the playlist without asking about unsaved changes.

        For callers that have already asked: closing the window asks first so
        that it can go off screen before the video players are torn down, and
        asking again here would prompt twice after a Discard.
        """
        self.playlist_closed.emit()
        self._reset_playlist_session()
        self._set_saved_playlist(None)

    def cmd_save_playlist(self) -> bool:
        playlist = self._make_playlist()

        if self._saved_playlist_path is not None:
            return self._write_playlist(playlist, self._saved_playlist_path)

        return self._save_playlist_via_dialog(playlist)

    def cmd_save_playlist_as(self) -> bool:
        return self._save_playlist_via_dialog(self._make_playlist())

    def update_window_title(self) -> None:
        """The playlist's file name, * after it while it has changes; a
        video shown alone in front, as "Title - list.gpls" or "Title -
        GridPlayer", for window managers' rules to tell windows apart by."""

        window = self.parent()

        is_video_title = Settings().get("player/video_title_in_window")
        alone = self._app.single_mode.video_shown_alone() if is_video_title else None
        title = window_title(
            None if alone is None else video_name(alone), self._saved_playlist_path
        )
        if title != self._window_title:
            self._window_title = title
            window.setWindowTitle(title)

        if self._saved_playlist_path is None:
            if window.windowFilePath():
                window.setWindowFilePath("")
            is_modified = False
        else:
            file_path = str(self._saved_playlist_path)
            if window.windowFilePath() != file_path:
                window.setWindowFilePath(file_path)
            is_modified = self._is_playlist_changed()

        # set again or not, Qt hands the system the title anew: only on a change
        if window.isWindowModified() != is_modified:
            window.setWindowModified(is_modified)

    def process_arguments(self, argv: list[str]) -> None:
        if not argv:
            return

        # Sent from outside while a dialog is open, as a file opened from the
        # file manager is, they wait for it to close, as a drop does: a
        # playlist opened under a dialog leaves it working on one gone.
        if is_modal_open():
            self._waiting_arguments.append(argv)
            self._arguments_timer.start()
            self.alert.emit()
            return

        playlist = get_playlist_path(argv)

        if playlist:
            self.load_playlist_file(playlist)
            return

        self._app.add_videos.add_media(argv)
        self.alert.emit()

    def _process_waiting_arguments(self) -> None:
        if is_modal_open():
            return

        self._arguments_timer.stop()

        waiting, self._waiting_arguments = self._waiting_arguments, []

        for argv in waiting:
            self.process_arguments(argv)

    def load_playlist_file(self, playlist_file: Path) -> None:
        try:
            playlist = Playlist.read(playlist_file)
        except UnsupportedPlaylistVersion as e:
            self._log.error(f"Playlist parse error: {e}")
            self.error.emit(
                "{}\n\n{}".format(
                    translate(
                        "Error",
                        "This playlist was saved with a newer GridPlayer",
                    ),
                    playlist_file,
                )
            )
            return
        except ValueError as e:
            self._log.error(f"Playlist parse error: {e}")
            self.error.emit(
                "{}\n\n{}".format(
                    translate("Error", "Invalid playlist format!"), playlist_file
                )
            )
            return
        except FileNotFoundError:
            self.error.emit(
                "{}\n\n{}".format(translate("Error", "File not found!"), playlist_file)
            )
            return

        if not self.load_playlist(playlist):
            return

        self._set_saved_playlist(playlist_file)

        self.playlist_file_loaded.emit(playlist_file)

        if playlist.left_out:
            self._is_part_left_out = True
            self.warning.emit(
                "{}\n\n{}".format(
                    translate(
                        "Warning",
                        "Some of this playlist can't be read and was left out."
                        " It may be from a newer GridPlayer."
                        " If you save the playlist here, that part is lost.",
                    ),
                    playlist_file,
                )
            )

    def load_playlist(self, playlist: Playlist) -> bool:
        if not self.cmd_close_playlist():
            return False

        overrides = overrides_from_playlist(playlist)
        overrides.update(grid_overrides_from_state(playlist.grid_state))
        PlaylistSettings().replace(overrides)

        # in place before the videos, for each to find its own as it opens
        self.lists_loaded.emit(list(playlist.lists or []))
        self.bookmarks_loaded.emit(
            list(playlist.bookmarks or []),
            [video.id for video in playlist.videos or []],
        )

        self.grid_state_loaded.emit(playlist.grid_state)
        self.videos_loaded.emit(list(playlist.videos or []))

        _emit_if_not_empty(
            (self.window_state_loaded, playlist.window_state),
            (self.snapshots_loaded, playlist.snapshots),
        )

        if playlist.shuffle_on_load and playlist.videos:
            self._app.grid.cmd_shuffle_layout()

        self.alert.emit()

        return True

    def check_playlist_save(self) -> bool:
        if not self._is_playlist_changed():
            return True

        mode = PlaylistSettings().get("playlist/unsaved_changes")

        if mode == UnsavedChangesMode.DISCARD:
            return True

        # saved without asking, what couldn't be read would be gone from it
        if not self._is_part_left_out and mode in (
            UnsavedChangesMode.AUTO_SAVE_DISCARD,
            UnsavedChangesMode.AUTO_SAVE_ASK,
        ):
            if self._saved_playlist_path is not None:
                if self.cmd_save_playlist():
                    return True
                return self._ask_playlist_save()

            if mode == UnsavedChangesMode.AUTO_SAVE_DISCARD:
                return True

        return self._ask_playlist_save()

    def _ask_playlist_save(self) -> bool:
        self.alert.emit()

        path = self._saved_playlist_path

        if path is None:
            question = translate(
                "Dialog - Playlist close", "Save changes to the playlist?"
            )
        else:
            question = translate(
                "Dialog - Playlist close", "Save changes to “{NAME}”?"
            ).format(NAME=path.name)

        ret = QCustomMessageBox.cancellable_question(
            self.parent(),
            translate("Dialog - Playlist close", "Playlist", "Header"),
            question,
            buttons=QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            info=translate(
                "Dialog - Playlist close",
                "Your changes will be lost if you don't save them.",
            ),
        )

        if ret == QMessageBox.StandardButton.Save:
            return self.cmd_save_playlist()

        return ret != QMessageBox.StandardButton.Cancel

    def _is_playlist_changed(self) -> bool:
        if self._saved_playlist_state is None:
            return False

        return not _is_same_state(self._playlist_state(), self._saved_playlist_state)

    def _playlist_state(self) -> "_State":
        """What the playlist is now, to tell a change from: the lists by the
        lists themselves, the rest by what it would be written as.

        A list is a new one whenever it is edited, so the same list is the
        same contents; writing out its items each time to compare them took
        seconds for a channel list, and the menu and the window title ask.

        A linked list by what the playlist keeps of it, the few items the
        viewer did something to: read again as the playlist opens, it is
        another list, but the playlist is not changed by that. Nor by where
        on it its cells are now: the same item is at another place once its
        source has more or less, or could not be read, and is found by what
        it is.

        Where the cells left their files by what says so itself too: one a
        cell, made anew as it goes on to another file, and as long as the
        files it has played.
        """

        playlist = self._make_playlist()
        lists = tuple(playlist.lists_as_saved())

        linked = {media_list.id for media_list in lists if media_list.is_linked}
        videos = [
            video.model_copy(update={"list_index": None})
            if video.list_id in linked
            else video
            for video in playlist.videos or []
        ]

        snapshots = playlist.snapshots or {}
        rest = playlist.model_copy(
            update={
                "lists": None,
                "videos": _without_positions(videos),
                "snapshots": {
                    number: snapshot.model_copy(
                        update={"videos": _without_positions(snapshot.videos)}
                    )
                    for number, snapshot in snapshots.items()
                },
            }
        ).dumps()

        left_at = tuple(
            video.file_positions
            for some in (
                videos if playlist.is_position_saved else [],
                *(snapshot.videos for snapshot in snapshots.values()),
            )
            for video in some
        )

        return (hash(rest), left_at), lists

    def _save_playlist_via_dialog(self, playlist: Playlist) -> bool:
        if self._saved_playlist_path is not None:
            save_path = self._saved_playlist_path
        else:
            save_path = Path(QDir.homePath()) / "Untitled.gpls"

        self._log.debug(f"Proposed playlist save path: {save_path}")

        file_path, _ = QFileDialog.getSaveFileName(
            parent=self.parent(),
            caption=translate("Dialog - Save Playlist", "Save Playlist", "Header"),
            directory=str(save_path),
            filter="*.gpls",
        )

        if not file_path:
            return False

        file_path = Path(file_path)

        # filename placeholder is not available if file doesn't exist
        # problematic for new playlists, need to prevent accidental overwrite
        # occurs in Flatpak, maybe in other sandboxes that use portal
        if file_path.suffix.lower() != ".gpls":
            file_path = file_path.with_suffix(".gpls")

            if self._is_overwrite_denied(file_path):
                return False

        return self._write_playlist(playlist, file_path)

    def _write_playlist(self, playlist: Playlist, file_path: Path) -> bool:
        try:
            playlist.save(file_path)
        except OSError as e:
            self._log.error(f"Playlist save error: {e}")
            self.error.emit(
                "{}\n\n{}".format(
                    translate("Error", "Failed to save playlist!"), file_path
                )
            )
            return False

        # as the file has them now, whatever the defaults come to
        if PlaylistSettings().is_keeping_all():
            PlaylistSettings().keep_all(self._app.grid.grid_state())

        # those of the cells closed meanwhile were left out of it
        self._app.bookmarks.forget_bookmarks_of_cells_gone()
        self._app.lists.forget_left_lists()

        self._set_saved_playlist(file_path)

        self.playlist_saved.emit(file_path)

        return True

    def _reset_playlist_session(self) -> None:
        PlaylistSettings().clear()
        self.grid_state_loaded.emit(GridState())

    def _set_saved_playlist(self, path: Path | None) -> None:
        self._saved_playlist_path = path
        self._is_part_left_out = False
        self._saved_playlist_state = _held_lightly(self._playlist_state())

        self.update_window_title()

    def _is_overwrite_denied(self, file_path: Path) -> bool:
        if file_path.is_file():
            is_replaced = QCustomMessageBox.confirm(
                self.parent(),
                translate("Dialog - Playlist overwrite", "Playlist", "Header"),
                translate("Dialog - Playlist overwrite", "Replace “{NAME}”?").format(
                    NAME=file_path.name
                ),
                translate("Dialog - Playlist overwrite", "Replace"),
                info=translate(
                    "Dialog - Playlist overwrite",
                    "A playlist with this name already exists.",
                ),
                is_destructive=True,
                icon=QMessageBox.Icon.Warning,
            )

            if not is_replaced:
                return True

        return False

    def _make_playlist(self) -> Playlist:
        videos, grid_state = self._playlist_videos_and_grid_state()
        bookmarks = self._app.bookmarks.bookmarks_to_save()
        settings = PlaylistSettings().playlist_kwargs()

        # With bookmarks, a playlist says how they are kept, whatever the
        # default: opened where the default is the other way, the cells' own
        # lists would be merged, or a file's shared list given to only the
        # first cell to open it.
        if bookmarks:
            settings["bookmarks_shared"] = self._app.bookmarks.is_shared()

        return Playlist(
            grid_state=grid_state_for_dump(grid_state),
            window_state=self._app.window_state.window_state(),
            videos=videos,
            snapshots=self._app.snapshots.snapshots(),
            bookmarks=bookmarks,
            lists=self._app.lists.lists_to_save(),
            **settings,
        )

    def _playlist_videos_and_grid_state(self) -> tuple[list[Video], GridState]:
        grid_state = self._app.grid.grid_state()

        # In no order to speak of where it is shuffled each time it opens: the
        # videos trading places is no change to it. Not where only Settings
        # say so: it opens in the order saved, which would be lost.
        if PlaylistSettings().kept().get("playlist/shuffle_on_load"):
            videos = sorted(
                (b.video_to_keep for b in self._ctx.video_blocks),
                key=lambda v: str(v.uri),
            )
            cells = grid_state.cells
            if cells:
                ids = iter(str(v.id) for v in videos)
                cells = [
                    c.model_copy(update={"video_id": next(ids)}) if c.video_id else c
                    for c in cells
                ]
            grid_state = grid_state.model_copy(
                update={"video_order": [], "cells": cells}
            )
            return videos, grid_state

        videos = [
            b.video_to_keep
            for b in self._ctx.video_blocks.blocks_for_ids(
                self._app.grid.layout_order()
            )
        ]
        return videos, grid_state


def _emit_if_not_empty(*properties: tuple[pyqtBoundSignal, object]) -> None:
    for signal, property_value in properties:
        if property_value:
            signal.emit(property_value)


def _without_positions(videos: Iterable[Video]) -> list[Video]:
    return [video.model_copy(update={"file_positions": {}}) for video in videos]


def _is_same_state(one: "_State", other: "_SavedState") -> bool:
    rest, lists = one
    other_rest, other_lists = other

    return (
        rest == other_rest
        and len(lists) == len(other_lists)
        and all(_is_same_list(a, b) for a, b in zip(lists, other_lists, strict=True))
    )


def _held_lightly(state: "_State") -> "_SavedState":
    """The playlist as saved, kept to tell a change from: a list kept whole
    by a weak reference, a list edited being another list, and the one
    replaced let go of; a channel list is a hundred megabytes."""

    rest, lists = state

    return rest, tuple(
        media_list if media_list.is_linked else weakref.ref(media_list)
        for media_list in lists
    )


def _is_same_list(one: MediaList, other: MediaList | weakref.ref[MediaList]) -> bool:
    if isinstance(other, weakref.ref):
        return other() is one

    if one is other:
        return True

    # a linked one is a few items, told apart item by item; read again
    # as the playlist opens, it was read at another time, which is no
    # change of the playlist's
    if not (one.is_linked and other.is_linked):
        return False

    return one.model_copy(update={"read_at": None}) == other.model_copy(
        update={"read_at": None}
    )


def _with_parts(value: Any, parts: dict[str, object]) -> Any:
    """A field's value with some of its own changed, each as it says."""

    for name, part in parts.items():
        value = value.with_setting(name, part)

    return value
