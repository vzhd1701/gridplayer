"""A setting changed, whichever way, reaches what goes by it: from the
Settings window, unless the playlist has a value of its own, from the Playlist
window, and as a playlist opens and closes. The overlays' and the colour
behind the videos; what is synced; and in Single Mode, the strip. A video's
own subtitle encoding stays its own through all of it. What another player open
saves changes nothing in this one."""

import json
import subprocess
import sys

from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.models.playlist import Playlist
from gridplayer.params.keymap import (
    default_keymap,
    merge_keymap,
)
from gridplayer.params.static import (
    Background,
    OverlayShow,
    SeekSyncMode,
    StripMode,
    UnsavedChangesMode,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings

SETTINGS = {"playlist/unsaved_changes": UnsavedChangesMode.DISCARD}

OWN, DEFAULT = "#1e3a5f", "#5f1e3a"


def _change_in(d, block, action: str, change) -> None:
    """A settings window opened, changed, and closed with OK."""

    def answer(dialog):
        change(dialog)
        dialog.accept()

    d.through_modal(lambda: d.act(block, action), action, answer)


def _timeout_in(d, block, action: str, seconds: int) -> None:
    _change_in(
        d,
        block,
        action,
        lambda dialog: dialog.widget("playlist/overlay_timeout").setValue(seconds),
    )


def _syncs(d) -> list[bool]:
    """Whether each is on, as the Sync menu ticks it."""

    return [
        d.ask("video_blocks.is_seek_sync", SeekSyncMode.PERCENT),
        d.ask("video_blocks.is_view_sync"),
        d.ask("video_blocks.is_pause_sync"),
        d.ask("video_blocks.is_rate_sync"),
        d.ask("playlist.is_shuffle_on_load"),
    ]


def _syncs_changed(d) -> None:
    for key in ("view_sync", "pause_sync", "rate_sync", "shuffle_on_load"):
        d.change_setting(f"playlist/{key}", True)
    d.change_setting("playlist/seek_sync_mode", SeekSyncMode.PERCENT)
    d.check("synced as the Settings window says", _syncs(d) == [True] * 5, _syncs(d))

    d.managers.video_blocks.toggle_pause_sync()
    d.check("the menu turns one off", not d.ask("video_blocks.is_pause_sync"))

    d.managers.playlist.cmd_force_close_playlist()
    d.check("on again, closed", d.ask("video_blocks.is_pause_sync"))

    for key in ("view_sync", "pause_sync", "rate_sync", "shuffle_on_load"):
        d.change_setting(f"playlist/{key}", False)
    d.change_setting("playlist/seek_sync_mode", SeekSyncMode.DISABLED)
    d.check("and off with them", _syncs(d) == [False] * 5, _syncs(d))


def _saved_elsewhere(values: dict) -> None:
    """By a process of its own, as another player's is, and read by this one's
    QSettings as it next saves."""

    code = (
        "import json, sys; from PyQt6.QtCore import QSettings;"
        "store = QSettings(sys.argv[1], QSettings.Format.IniFormat);"
        "[store.setValue(*item) for item in json.loads(sys.argv[2]).items()];"
        "store.sync()"
    )
    # what this one has yet to write would go over it
    Settings().sync()
    texts = json.dumps({key: str(value) for key, value in values.items()})
    subprocess.run(
        [sys.executable, "-c", code, Settings().filename, texts],
        check=True,
        timeout=60,
    )
    Settings().set("player/equalizer_bands_shown", True)
    Settings().sync()


def _in_file(key: str) -> str:
    return str(Settings().settings.value(key))


def _saved_by_another_player(d) -> None:
    """Both save to one file: each goes by its own settings all the same."""

    # none of these has a manager told of it
    asked = {
        "pause_sync": "video_blocks.is_pause_sync",
        "rate_sync": "video_blocks.is_rate_sync",
        "disable_mouse_click_events": "video_blocks.is_mouse_click_off",
        "disable_mouse_wheel_events": "video_blocks.is_mouse_wheel_off",
        "pause_minimized": "window_state.is_pause_minimized",
        "shuffle_on_load": "playlist.is_shuffle_on_load",
    }

    def now():
        return [d.ask(command) for command in asked.values()]

    before = now()
    others = [not value for value in before]
    _saved_elsewhere(
        {f"playlist/{key}": v for key, v in zip(asked, others, strict=True)}
    )
    read = [_in_file(f"playlist/{key}") for key in asked]
    d.check("another player's are in the file", read == [str(v) for v in others], read)
    d.check("another player's settings leave this one be", now() == before, now())

    # OK in the Playlist window with nothing touched, then with one thing
    timeout = "playlist/overlay_timeout"
    for change, own in (
        (lambda _dialog: None, {}),
        (lambda dialog: dialog.widget(timeout).setValue(7), {timeout: 7}),
    ):
        d.through_modal(
            d.managers.playlist.cmd_playlist_settings,
            "playlist.settings",
            lambda dialog, change=change: (change(dialog), dialog.accept()),
        )
        d.check("nor does the Playlist window take them up", now() == before, now())
        kept = PlaylistSettings().as_dict()
        d.check("and only what was changed there is its own", kept == own, kept)

    d.managers.video_blocks.toggle_pause_sync()
    d.check("one changed here is", now() == [others[0], *before[1:]], now())

    d.managers.playlist.cmd_force_close_playlist()
    d.check("nor does the next playlist", now() == before, now())

    # OK in the Settings window, with one thing changed
    step = "playlist/zoom_step"
    d.through_modal(
        d.managers.settings.cmd_settings,
        "program.settings",
        lambda dialog: (dialog.widget(step).setValue(15), dialog.accept()),
    )
    d.check("nor does the Settings window", now() == before, now())
    read = [_in_file(f"playlist/{key}") for key in asked]
    d.check("which leaves theirs in the file", read == [str(v) for v in others], read)
    d.check("and saves its own", _in_file(step) == "15", _in_file(step))

    for key, value in zip(asked, before, strict=True):
        d.change_setting(f"playlist/{key}", value)
    d.check("and changed back at once", now() == before, now())


def _shortcuts_of_another_player(d) -> None:
    """All of them are one value in the file: one set here is set beside the
    other player's, not in place of them."""

    def keys(action_id):
        return d.managers.actions._bindings[action_id]

    before = keys("grid.undo")
    _saved_elsewhere({"player/keymap": json.dumps({"grid.undo": ["F9"]})})
    d.check("a shortcut set elsewhere waits", keys("grid.undo") == before)

    def set_one(dialog):
        editor = dialog.widget("player/keymap")
        shown = merge_keymap(default_keymap(), editor.get_sparse_bindings())
        editor.set_bindings({**shown, "video.reload": ["F10"]})
        dialog.accept()

    d.through_modal(d.managers.settings.cmd_settings, "program.settings", set_one)

    saved = json.loads(_in_file("player/keymap"))
    both = {"grid.undo": ["F9"], "video.reload": ["F10"]}
    d.check("one set here is saved beside it", saved == both, saved)
    now = {action_id: keys(action_id) for action_id in both}
    d.check("and both work here", now == both, now)

    d.change_setting("player/keymap", KeymapOverrides({}))


def _strip_changed(d) -> None:
    d.open(*d.media.clips)
    d.wait_until(
        lambda: len(d.cells) == 3 and all(c.is_video_initialized for c in d.cells),
        "three play",
    )
    big, *others = d.cells
    big.subtitles.set_encoding("KOI8-R")
    d.wait_until(lambda: big.is_video_initialized, "opened again")

    d.make_active(big)
    d.act(big, "single_mode.toggle")

    def strip(mode):
        def change(dialog):
            combo = dialog.widget("playlist/single_mode_strip")
            combo.setCurrentIndex(combo.findData(mode))

        _change_in(d, big, "playlist.settings", change)

    def state():
        return [(c.isVisible(), not c.video_params.is_paused) for c in others]

    d.check("the others out of sight, paused", state() == [(False, False)] * 2)

    strip(StripMode.SWAP)
    d.wait_until(lambda: state() == [(True, True)] * 2, "in the strip, playing")

    strip(StripMode.OFF)
    d.wait_until(lambda: state() == [(False, False)] * 2, "out of sight again")

    encoding = big.video_params.subtitle_encoding
    d.check("the video's own encoding is left be", encoding == "KOI8-R", encoding)


def scenario(d):
    d.open(d.media.feature)
    block = d.wait_for_cell("feature.mkv")

    def overlay():
        return d.player._context.overlay

    def color():
        return d.player.palette().window().color().name()

    _timeout_in(d, block, "program.settings", 9)
    d.check("the Settings window's timeout", overlay().timeout_s == 9)

    d.change_setting("playlist/background_color", DEFAULT)
    d.change_setting("playlist/background", Background.CUSTOM)
    d.check("the Settings window's colour", color() == DEFAULT)

    d.managers.video_blocks.choose_overlay_show(OverlayShow.NEVER)
    d.check("the menu's choice", overlay().show is OverlayShow.NEVER)

    d.change_setting("playlist/overlay_show", OverlayShow.ALWAYS)
    d.check(
        "a default changed leaves the playlist's own value",
        overlay().show is OverlayShow.NEVER,
    )

    _timeout_in(d, block, "playlist.settings", 4)
    d.check("the Playlist window's timeout", overlay().timeout_s == 4)
    d.check("and the rest left be", overlay().show is OverlayShow.NEVER)

    d.managers.playlist.load_playlist(
        Playlist(background_color=OWN, overlay_timeout=12)
    )
    d.check("a playlist's own timeout, opened", overlay().timeout_s == 12)
    d.check("a playlist's own colour", color() == OWN)
    d.check("not the one's before", overlay().show is OverlayShow.ALWAYS)

    d.managers.playlist.cmd_force_close_playlist()
    d.check("the default again, closed", overlay().timeout_s == 9)
    d.check("and its colour", color() == DEFAULT)
    d.check("with nothing its own", PlaylistSettings().as_dict() == {})

    _syncs_changed(d)
    _saved_by_another_player(d)
    _shortcuts_of_another_player(d)
    _strip_changed(d)
