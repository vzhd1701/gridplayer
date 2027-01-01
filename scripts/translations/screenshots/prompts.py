"""The message boxes and small dialogs of the screenshots run: what the
player asks and warns of, each opened through the app's own code, fed
made-up input, and closed unanswered (no, cancel).

Called by scenario.py with its window(name, open_it), which shoots the
window open_it opens and closes it.
"""

import contextlib
import threading
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

# made up, as no path of this computer may show: a file, its folder, a
# playlist
STAND_IN_FILE = PureWindowsPath(r"C:\Users\Name\Videos\film.mp4")
STAND_IN_PLAYLIST = PureWindowsPath(r"C:\Users\Name\Videos\My playlist.gpls")
STAND_IN_HOST = "example.com"
# a video opened from a YouTube playlist, its link naming both
VIDEO_IN_PLAYLIST = (
    "https://www.youtube.com/watch?v=aqz-KE-bpKQ&list=PL0123456789ABCDEF"
)
# versions shown, the same each run
STAND_IN_RELEASE = (9, 9, 0)
STAND_IN_COMMIT = "1a2b3c4"
STAND_IN_YTDLP = "2026.12.20"
# what could not be added, more than the box lists
FAILED_ITEMS = 7
# cells asked to be added, past those warned of
MANY_CELLS = 40
# a grid's room, fewer than asked for
FREE_CELLS = 2


def prompts(d, window, capture, block, feature):
    """Every box and small dialog below, block a cell playing a file of
    the folder, feature (or None) the one with tracks and bookmarks."""
    parent = d.player
    managers = d.player._managers_inst

    _updates(window, parent)
    _adding(d, window, capture, parent, managers["add_videos"])
    _delete_file(window, managers["delete_file"])
    _grid(d, window, block, managers)
    _playlist(window, managers["playlist"], managers["recent_list"])
    _settings_restart(d, window, managers["settings"])
    _small_dialogs(window, parent, feature)
    _cell_warnings(d, window, block, feature)


@contextlib.contextmanager
def _set(obj, name, value):
    """obj.name is value inside, as it was after: one that came from the
    class (a method) taken off the instance again, any other put back (a
    module's, a class's)."""
    is_from_class = (
        not isinstance(obj, type)
        and name not in getattr(obj, "__dict__", {})
        and hasattr(type(obj), name)
    )
    old = getattr(obj, name, None)
    setattr(obj, name, value)
    try:
        yield
    finally:
        if is_from_class:
            delattr(obj, name)
        else:
            setattr(obj, name, old)


def _flipped(open_it, **flags):
    """open_it with env's flags (IS_WINDOWS=True...) set as it makes its
    text, put back as soon as its window waits."""
    from PyQt6.QtCore import QTimer

    from gridplayer.params import env

    def flipped():
        saved = {name: getattr(env, name) for name in flags}
        for name, value in flags.items():
            setattr(env, name, value)

        def put_back():
            for name, value in saved.items():
                setattr(env, name, value)

        # the text is made before the box waits: back at once after
        QTimer.singleShot(0, put_back)
        open_it()

    return flipped


def _updates(window, parent):
    """What a check for updates found, and what updating yt-dlp did."""
    from gridplayer.dialogs import update_notice
    from gridplayer.utils.net.update_check import Release, Version
    from gridplayer.utils.ytdlp.ytdlp_update import Outcome, Result

    url = f"https://{STAND_IN_HOST}/release"
    release = Release(Version(STAND_IN_RELEASE), url)
    dev = Release(Version(STAND_IN_RELEASE, STAND_IN_COMMIT), url)

    window("update-new", lambda: update_notice.show_update(parent, release))
    window("update-new-dev", lambda: update_notice.show_update(parent, dev))
    window("update-none", lambda: update_notice.show_up_to_date(parent))
    window(
        "update-failed",
        lambda: update_notice.show_check_failed(parent, TimeoutError("timed out")),
    )
    window(
        "ytdlp-ready",
        lambda: update_notice.show_ytdlp_ready(parent, STAND_IN_YTDLP),
    )

    def result(outcome, details=""):
        return Result(outcome, version=STAND_IN_YTDLP, details=details)

    def show(result, error=None):
        return lambda: update_notice.show_ytdlp_result(parent, result, error)

    window("ytdlp-up-to-date", show(result(Outcome.UP_TO_DATE)))
    window(
        "ytdlp-needs-gridplayer",
        _flipped(
            show(result(Outcome.NEEDS_GRIDPLAYER, "Requires Python >= 3.12")),
            IS_PYINSTALLER=True,
        ),
    )
    window(
        "ytdlp-needs-python",
        _flipped(
            show(result(Outcome.NEEDS_GRIDPLAYER, "Requires Python >= 3.12")),
            IS_PYINSTALLER=False,
            IS_APPIMAGE=False,
            IS_FLATPAK=False,
            IS_SNAP=False,
        ),
    )
    window(
        "ytdlp-failed-trial",
        show(result(Outcome.FAILED_TRIAL, "ImportError: cannot import name")),
    )
    window(
        "ytdlp-update-failed",
        show(None, ConnectionRefusedError("connection refused")),
    )


def _adding(d, window, capture, parent, manager):
    """How to add what was dropped or opened, the reading of it, the
    warning of many cells, what could not be added."""
    from gridplayer.dialogs.add_choice import (
        AddChoiceDialog,
        ManyCellsDialog,
        show_failed,
    )
    from gridplayer.models.media_list import ListItem, ListSource
    from gridplayer.params.static import ListSourceKind
    from gridplayer.player.managers import add_videos
    from gridplayer.utils.media_lists.media_import import ListInput, choices_for

    base = f"https://{STAND_IN_HOST}"
    folder = ListInput(
        name="Holiday",
        items=tuple(ListItem(uri=f"{base}/holiday/{n}.mp4") for n in range(1, 6)),
        source=ListSource(
            kind=ListSourceKind.FOLDER,
            location=str(STAND_IN_FILE.parent / "Holiday"),
        ),
    )
    film = ListItem(uri=f"{base}/film.mp4")

    def ask(groups, free, onto_cell):
        """The question as add_videos makes it, with free cells and a cell
        dropped on (any thing: only whether there is one counts)."""

        def open_it():
            options = [
                add_videos._warned(option, groups, free)
                for option in add_videos.add_options(
                    groups,
                    choices_for(groups),
                    cast("VideoBlock", object()) if onto_cell else None,
                    free,
                )
            ]
            AddChoiceDialog.ask(
                add_videos._question_txt(len(groups)),
                [add_videos._name_of(group) for group in groups],
                options,
                parent,
            )

        return open_it

    window("add-choice-many", ask([folder, film], FREE_CELLS, onto_cell=True))
    window("add-choice-one", ask([film], None, onto_cell=True))
    window(
        "add-choice-video-or-playlist",
        lambda: manager._videos_or_their_playlists([VIDEO_IN_PLAYLIST]),
    )

    uris = [f"{base}/holiday", f"{base}/list.m3u"]
    what = [add_videos._uri_item(uri) for uri in uris]
    reading = SimpleNamespace(
        request=SimpleNamespace(uris=uris, drop=None), enough=threading.Event()
    )

    def stopped(dialog, is_asked):
        """Stop pressed, the manager not told; then asked, as once what
        was found is read."""
        dialog.stop_asked.disconnect()
        dialog._stop()
        if is_asked:
            groups = [folder, film]
            dialog.set_question(
                add_videos._question_txt(len(groups)),
                what,
                add_videos.add_options(groups, choices_for(groups), None, None),
            )

    def in_reading(name, then=None):
        """The dialog the manager puts up as what is added is read, as if
        it were: let go of as it closes, nothing read nor added."""

        def look(shown):
            if then is not None:
                then(shown)
                d.pump(0.2)
            capture(name, shown)

        def closed(dialog, _result):
            manager._dialog = None
            dialog.deleteLater()

        with (
            _set(manager, "_reading", reading),
            _set(manager, "_told", None),
            _set(manager, "_dialog_closed", closed),
        ):
            window(name, manager._show_reading, inspect=look)
        manager._dialog = None

    in_reading("add-reading")
    in_reading("add-stopping", lambda shown: stopped(shown, False))
    in_reading("add-stopped", lambda shown: stopped(shown, True))

    window("add-many-cells", lambda: ManyCellsDialog.ask(MANY_CELLS, parent))
    window("add-nothing", lambda: show_failed([], True, parent))
    failed = [
        (f"{base}/clip-{n}.xyz", "Not a video, audio or playlist")
        for n in range(1, FAILED_ITEMS + 1)
    ]
    window("add-failed", lambda: show_failed(failed, False, parent))


def _delete_file(window, manager):
    """Deleting a file asked, to the Trash, the Recycle Bin or for good,
    and no Trash to move it to."""
    path = Path(STAND_IN_FILE.name)

    window(
        "delete-to-recycle-bin",
        _flipped(lambda: manager._is_confirmed(path, False), IS_WINDOWS=True),
    )
    window(
        "delete-to-trash",
        _flipped(lambda: manager._is_confirmed(path, False), IS_WINDOWS=False),
    )
    window("delete-permanently", lambda: manager._is_confirmed(path, True))
    window(
        "delete-no-recycle-bin",
        _flipped(lambda: manager._is_permanent_confirmed(path), IS_WINDOWS=True),
    )
    window(
        "delete-no-trash",
        _flipped(lambda: manager._is_permanent_confirmed(path), IS_WINDOWS=False),
    )

    # the active cell's file gone, a drive unplugged
    with (
        _set(manager, "_active_deletable", lambda: path),
        _set(manager, "_is_there", lambda _path: False),
    ):
        window("delete-file-gone", manager.cmd_delete_active_file)

    class _Locked:
        name = path.name

        def unlink(self):
            raise PermissionError(13, "Permission denied")

    window("delete-failed", lambda: manager._delete_permanently(_Locked()))


def _grid(d, window, block, managers):
    """The grid's questions and its warnings of no room."""
    from gridplayer.player.managers.video_blocks import VideoBlocks
    from gridplayer.utils.layout.flow_layout import FlowMode

    grid = managers["grid"]

    def leave_fixed():
        layout = grid.fixed.layout
        with _set(layout, "empty_positions", lambda **_: [(0, 0)]):
            grid.fixed.leave()

    window("grid-remove-empty", leave_fixed)
    window("grid-close-videos", lambda: grid.fixed._confirm_overflow(4, 2))

    for mode, name in ((FlowMode.COLS, "column"), (FlowMode.ROWS, "row")):

        def ask_size(mode=mode):
            with _set(grid._flow.layout, "mode", mode):
                grid._flow.ask_size()

        window(f"grid-videos-per-{name}", ask_size)

    window("grid-no-room-bigger", grid.fixed._warn_no_room)
    with _set(grid._layout, "free_capacity", lambda: 1):
        window("grid-full", lambda: grid._clip_videos([None] * 4))

    d.make_active(block)
    with _set(grid, "free_capacity", lambda: 0):
        window("grid-no-room-copy", managers["duplicate"].cmd_duplicate_active)

        closed = managers["closed_videos"]
        with _set(closed, "_closes", [(None,)]):
            window("grid-no-room-reopen", closed.reopen)

    snapshots = managers["snapshots"]
    with (
        _set(VideoBlocks, "is_all_initialized", property(lambda _: False)),
        _set(snapshots, "_snapshots", {1: None}),
    ):
        window("snapshot-not-saved", lambda: snapshots.cmd_save_snapshot(1))
        window("snapshot-not-loaded", lambda: snapshots.cmd_load_snapshot(1))


def _playlist(window, manager, recent):
    """Saving the playlist on close, replacing one, one that can't be
    read or saved, a recent file gone."""
    from gridplayer.models.playlist import Playlist, UnsupportedPlaylistVersion

    playlist = Path(STAND_IN_PLAYLIST.name)

    window("playlist-save-changes", manager._ask_playlist_save)
    with _set(manager, "_saved_playlist_path", playlist):
        window("playlist-save-changes-named", manager._ask_playlist_save)

    class _Existing:
        name = playlist.name

        def is_file(self):
            return True

    window("playlist-replace", lambda: manager._is_overwrite_denied(_Existing()))

    def failing_read(error):
        def read(*_args, **_kwargs):
            raise error

        return staticmethod(read)

    with _set(Playlist, "read", failing_read(UnsupportedPlaylistVersion(99))):
        window(
            "playlist-newer",
            lambda: manager.load_playlist_file(Path(STAND_IN_PLAYLIST)),
        )
    with _set(Playlist, "read", failing_read(ValueError("not a playlist"))):
        window(
            "playlist-invalid",
            lambda: manager.load_playlist_file(Path(STAND_IN_PLAYLIST)),
        )

    class _Unsaved:
        def save(self, _path):
            raise PermissionError("Permission denied")

    window(
        "playlist-not-saved",
        lambda: manager._write_playlist(_Unsaved(), Path(STAND_IN_PLAYLIST)),
    )
    window("recent-file-gone", lambda: recent.cmd_add_video(Path(STAND_IN_FILE)))


def _settings_restart(d, window, manager):
    """Settings changed that work after a restart: the Settings dialog
    taken as closed at once, what changed taken as needing it."""
    from PyQt6.QtWidgets import QDialog

    from gridplayer.player.managers import settings

    class _Closed(QDialog):
        def exec(self):
            return QDialog.DialogCode.Rejected.value

    def restart(is_put_off):
        def open_it():
            with (
                _set(settings, "SettingsDialog", _Closed),
                _set(manager, "_apply_settings", lambda _previous: None),
                _set(manager, "_is_restart_needed", lambda _previous: True),
                _set(manager, "_is_reload_needed", lambda _previous: is_put_off),
                _set(manager, "_is_gl_output_due", lambda _previous: True),
            ):
                manager.cmd_settings()

        return open_it

    window("settings-restart", restart(False))
    window("settings-restart-videos-stay", restart(True))


def _small_dialogs(window, parent, feature):
    """Small dialogs no menu of the run's cells opens."""
    from gridplayer.dialogs.block_dialogs import BlockDialogs
    from gridplayer.dialogs.make_list import MakeListDialog
    from gridplayer.dialogs.site_translation import PickTranslationDialog
    from gridplayer.dialogs.subtitle_encoding import SetSubtitleEncodingDialog

    window(
        "make-list",
        lambda: MakeListDialog.ask(Path(STAND_IN_FILE.parent), False, parent),
    )
    window("make-list-link", lambda: MakeListDialog.ask(None, False, parent))
    window(
        "subtitle-encoding",
        lambda: SetSubtitleEncodingDialog.get_encoding(parent=parent),
    )
    languages = [("de", "German"), ("fr", "French"), ("ja", "Japanese")]
    window(
        "subtitle-auto-translated",
        lambda: PickTranslationDialog.get_language(languages, parent=parent),
    )
    window("picture-time", lambda: BlockDialogs().ask_picture_time(parent, 5))
    window("play-time", lambda: BlockDialogs().ask_play_time(parent, 30))

    if feature is None:
        return

    window("audio-languages", feature.audio.languages_dialog)
    window("subtitle-languages", feature.subtitles.languages_dialog)
    if feature.bookmarks:
        window("bookmark-rename", lambda: feature.bookmarker.rename(0))


def _cell_warnings(d, window, block, feature):
    """What a cell warns of: no picture to take, both tracks off, sound
    files VLC won't play beside a video, subtitle files MPV can't read."""
    from gridplayer.models.media import DISABLED_TRACK
    from gridplayer.widgets import video_block_audio
    from gridplayer.widgets.video_block_audio import AudioControl

    shot = (feature or block).screenshot
    with _set(shot, "_is_quiet", False):
        window("screenshot-no-frame", lambda: shot.taken(None, None))
        window("screenshot-not-saved", lambda: shot._failed("No space left on device"))

    cell = feature or block
    with _set(AudioControl, "_is_video_track_off", property(lambda _: True)):
        window("audio-both-off", lambda: cell.audio.set_track(DISABLED_TRACK))

    sounds = [Path("song.ogg"), Path("speech.opus")]
    with (
        _set(video_block_audio, "unplayable_as_audio_slave", lambda _: sounds[:1]),
        _set(video_block_audio, "silenced_by_seeking", lambda _: sounds[1:]),
        _set(cell.driver_class, "is_picky_about_audio_files", True),
    ):
        window("audio-files-awkward", lambda: cell.audio._warn_about_awkward(sounds))

    window(
        "subtitles-unreadable",
        lambda: cell.subtitles._tell_unreadable([Path("film.sup")], d.player),
    )
