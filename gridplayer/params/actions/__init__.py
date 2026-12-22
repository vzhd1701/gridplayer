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

DOMAINS = (
    PLAYBACK_ACTIONS,
    NAVIGATION_ACTIONS,
    SEEK_ACTIONS,
    LOOP_ACTIONS,
    LISTS_ACTIONS,
    BOOKMARKS_ACTIONS,
    VIEW_ACTIONS,
    CROP_ACTIONS,
    PICTURE_ACTIONS,
    AUDIO_ACTIONS,
    SUBTITLES_ACTIONS,
    STREAM_ACTIONS,
    VIDEO_ACTIONS,
    SYNC_ACTIONS,
    GRID_ACTIONS,
    TILES_ACTIONS,
    SNAPSHOTS_ACTIONS,
    SINGLE_MODE_ACTIONS,
    OVERLAY_ACTIONS,
    PLAYLIST_ACTIONS,
    PROGRAM_ACTIONS,
)

# every action, by its name in the keymap
ACTIONS = MappingProxyType(
    {name: action for domain in DOMAINS for name, action in domain.items()}
)
