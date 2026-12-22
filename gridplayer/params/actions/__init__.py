"""What the menus and the keymap offer: each action's title, icon, default keys
and command. One module per domain, each `[ALL]` action after the one for a
single video; `params/menu.py` says where each is shown."""

from types import MappingProxyType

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

# every action, by its id, as the keymap has it
ACTIONS = MappingProxyType(
    {
        action_id: action
        for domain in DOMAINS.values()
        for action_id, action in domain.items()
    }
)
