"""What the menus and the keymap offer: each action's title, icon, default keys
and command. One module per domain, each `[ALL]` action after the one for a
single video; `params/menu.py` says where each is shown."""

from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any

from gridplayer.params.actions.audio import AUDIO_ACTIONS
from gridplayer.params.actions.bookmarks import BOOKMARKS_ACTIONS
from gridplayer.params.actions.crop import CROP_ACTIONS
from gridplayer.params.actions.grid import GRID_ACTIONS
from gridplayer.params.actions.lists import LISTS_ACTIONS
from gridplayer.params.actions.loop import LOOP_ACTIONS
from gridplayer.params.actions.navigation import NAVIGATION_ACTIONS
from gridplayer.params.actions.overlay import OVERLAY_ACTIONS
from gridplayer.params.actions.picture import PICTURE_ACTIONS
from gridplayer.params.actions.playback import PLAYBACK_ACTIONS
from gridplayer.params.actions.playlist import PLAYLIST_ACTIONS
from gridplayer.params.actions.program import PROGRAM_ACTIONS
from gridplayer.params.actions.seek import SEEK_ACTIONS
from gridplayer.params.actions.single_mode import SINGLE_MODE_ACTIONS
from gridplayer.params.actions.snapshots import SNAPSHOTS_ACTIONS
from gridplayer.params.actions.stream import STREAM_ACTIONS
from gridplayer.params.actions.subtitles import SUBTITLES_ACTIONS
from gridplayer.params.actions.sync import SYNC_ACTIONS
from gridplayer.params.actions.tiles import TILES_ACTIONS
from gridplayer.params.actions.video import VIDEO_ACTIONS
from gridplayer.params.actions.view import VIEW_ACTIONS
from gridplayer.utils import later

# by the name each action's id starts with, its module's
DOMAINS = MappingProxyType(
    {
        "playback": PLAYBACK_ACTIONS,
        "navigation": NAVIGATION_ACTIONS,
        "seek": SEEK_ACTIONS,
        "loop": LOOP_ACTIONS,
        "lists": LISTS_ACTIONS,
        "bookmarks": BOOKMARKS_ACTIONS,
        "view": VIEW_ACTIONS,
        "crop": CROP_ACTIONS,
        "picture": PICTURE_ACTIONS,
        "audio": AUDIO_ACTIONS,
        "subtitles": SUBTITLES_ACTIONS,
        "stream": STREAM_ACTIONS,
        "video": VIDEO_ACTIONS,
        "sync": SYNC_ACTIONS,
        "grid": GRID_ACTIONS,
        "tiles": TILES_ACTIONS,
        "snapshots": SNAPSHOTS_ACTIONS,
        "single_mode": SINGLE_MODE_ACTIONS,
        "overlay": OVERLAY_ACTIONS,
        "playlist": PLAYLIST_ACTIONS,
        "program": PROGRAM_ACTIONS,
    }
)

_actions: dict[str, dict[str, Any]] = {
    action_id: action
    for domain in DOMAINS.values()
    for action_id, action in domain.items()
}

# every action, by its id, as the keymap has it, those registered too
ACTIONS: MappingProxyType[str, dict[str, Any]] = MappingProxyType(_actions)


def register(actions: Mapping[str, dict[str, Any]]) -> Callable[[], None]:
    """More of them, a plugin's; `params.menu.register` puts them in the menu."""

    taken = _actions.keys() & actions.keys()
    if taken:
        raise ValueError(f"There is an action {sorted(taken)} already")

    _actions.update(actions)

    def undo() -> None:
        for action_id in actions:
            del _actions[action_id]

    return undo


def title_of(action: Mapping[str, Any]) -> str:
    # a title the menu fills in as it opens has a fixed one to go by here
    if "keymap_title" in action:
        return later.shown(action["keymap_title"])

    title = action["title"]
    if action.get("toggle") and isinstance(title, tuple):
        return "{} / {}".format(*map(later.shown, title))
    if isinstance(title, tuple):
        return later.shown(title[0])
    return later.shown(title)


def icon_of(action: Mapping[str, Any]) -> str | None:
    icon = action.get("icon")
    # one for off and one for on
    return icon[0] if isinstance(icon, tuple) else icon
