from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from gridplayer.player.manager import ManagersManager
from gridplayer.player.managers.actions import ActionsManager
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.add_videos import AddVideosManager
from gridplayer.player.managers.background import BackgroundManager
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.bookmarks import BookmarksManager
from gridplayer.player.managers.closed_videos import ClosedVideosManager
from gridplayer.player.managers.delete_file import DeleteFileManager
from gridplayer.player.managers.dialogs import DialogsManager
from gridplayer.player.managers.drag_n_drop import DragNDropManager
from gridplayer.player.managers.duplicate import DuplicateManager
from gridplayer.player.managers.free_tiles import FreeTilesManager
from gridplayer.player.managers.gpu_reset import GpuResetManager
from gridplayer.player.managers.grid import GridManager
from gridplayer.player.managers.grid_edit import GridEditManager
from gridplayer.player.managers.grid_lines import GridLinesManager
from gridplayer.player.managers.grid_templates import GridTemplatesManager
from gridplayer.player.managers.instance_listener import InstanceListenerManager
from gridplayer.player.managers.lists import ListsManager
from gridplayer.player.managers.locations import LocationsManager
from gridplayer.player.managers.log import LogManager
from gridplayer.player.managers.macos_fileopen import MacOSFileOpenManager
from gridplayer.player.managers.media_session import MediaSessionManager
from gridplayer.player.managers.menu import MenuManager
from gridplayer.player.managers.mouse_hide import MouseHideManager
from gridplayer.player.managers.pan import PanManager
from gridplayer.player.managers.playlist import PlaylistManager
from gridplayer.player.managers.recent_list import RecentListManager
from gridplayer.player.managers.screensaver import ScreensaverManager
from gridplayer.player.managers.settings import SettingsManager
from gridplayer.player.managers.single_mode import SingleModeManager
from gridplayer.player.managers.snapshots import SnapshotsManager
from gridplayer.player.managers.stream_proxy import StreamProxyManager
from gridplayer.player.managers.tile_edit import TileEditManager
from gridplayer.player.managers.tray import TrayManager
from gridplayer.player.managers.update_check import UpdateCheckManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.player.managers.video_driver import VideoDriverManager
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.player.managers.window_state import WindowStateManager
from gridplayer.player.managers.ytdlp_update import YtdlpUpdateManager
from gridplayer.player.managers.zoom_select import ZoomSelectManager
from gridplayer.player.wiring import Declarations, current_platform
from gridplayer.utils.qt import CAPTION_AS_BACKGROUND

# The order the managers' connections are made in, and so the order a
# signal's slots are called in: kept as it was in this file, until the
# managers are put in the order they need each other.
_CONNECTION_ORDER = (
    "update_check",
    "ytdlp_update",
    "window_state",
    "grid",
    "grid_edit",
    "tile_edit",
    "free_tiles",
    "background",
    "screensaver",
    "mouse_hide",
    "media_session",
    "active_block",
    "drag_n_drop",
    "single_mode",
    "video_blocks",
    "settings",
    "playlist",
    "closed_videos",
    "duplicate",
    "snapshots",
    "bookmarks",
    "lists",
    "add_videos",
    "recent_list",
    "tray",
    "gpu_reset",
    "macos_fileopen",
    "instance_listener",
)


def declared(platform: str) -> Declarations:
    """The managers a player is made of on `platform`, what they connect
    and which filter events: see docs/WIRING.md for all of it."""

    managers: dict[str, type[ManagerBase]] = {
        "video_driver": VideoDriverManager,
        "window_state": WindowStateManager,
        "video_blocks": VideoBlocksManager,
        "grid": GridManager,
        "grid_templates": GridTemplatesManager,
        "grid_lines": GridLinesManager,
        "free_tiles": FreeTilesManager,
        "grid_edit": GridEditManager,
        "background": BackgroundManager,
        "tile_edit": TileEditManager,
        "playlist": PlaylistManager,
        "snapshots": SnapshotsManager,
        "closed_videos": ClosedVideosManager,
        "bookmarks": BookmarksManager,
        "lists": ListsManager,
        "screensaver": ScreensaverManager,
        "active_block": ActiveBlockManager,
        "locations": LocationsManager,
        "delete_file": DeleteFileManager,
        "duplicate": DuplicateManager,
        "video_parameters": VideoParametersManager,
        "mouse_hide": MouseHideManager,
        "drag_n_drop": DragNDropManager,
        "pan": PanManager,
        "zoom_select": ZoomSelectManager,
        "single_mode": SingleModeManager,
        "log": LogManager,
        "stream_proxy": StreamProxyManager,
        "add_videos": AddVideosManager,
        "recent_list": RecentListManager,
        "dialogs": DialogsManager,
        "settings": SettingsManager,
        "actions": ActionsManager,
        "menu": MenuManager,
        "media_session": MediaSessionManager,
        "tray": TrayManager,
        "update_check": UpdateCheckManager,
        "ytdlp_update": YtdlpUpdateManager,
    }

    global_event_filters = []

    if platform == "windows":
        managers["gpu_reset"] = GpuResetManager

    if platform == "macos":
        managers["macos_fileopen"] = MacOSFileOpenManager
        global_event_filters.append("macos_fileopen")
    else:
        managers["instance_listener"] = InstanceListenerManager

    global_event_filters.append("mouse_hide")
    # takes a press on a line between cells before anything else would
    global_event_filters.append("grid_lines")
    # and a press on a tile's edge, or a drag of the tile, in Free Tiles
    global_event_filters.append("free_tiles")
    # takes its press before a drag would move the video, or the picture
    global_event_filters.append("zoom_select")
    # Linux in-window drag is a fake drag (KWin cursor + GNOME modifiers).
    global_event_filters.append("drag_n_drop")
    # wherever the middle button goes once pressed on a video
    global_event_filters.append("pan")

    event_filters = [
        "window_state",
        # the editors of the cells and tiles follow the player as it moves
        "grid_edit",
        "tile_edit",
        "drag_n_drop",
        "active_block",
        "menu",
        # Put in last, so asked first of an event sent to the Player (its
        # empty chrome, not the videos): takes only a mouse chord that matches.
        "actions",
    ]

    connections = {
        name: list(managers[name].connections)
        for name in _CONNECTION_ORDER
        if name in managers and managers[name].connections
    }
    unordered = [
        name
        for name, manager in managers.items()
        if manager.connections and name not in _CONNECTION_ORDER
    ]
    if unordered:
        raise ValueError(f"connections of {unordered} not in _CONNECTION_ORDER")

    return Declarations(
        managers=managers,
        connections=connections,
        event_filters=event_filters,
        global_event_filters=global_event_filters,
    )


class Player(QWidget, ManagersManager):
    arguments_received = pyqtSignal(list)
    restore_requested = pyqtSignal()
    update_check_requested = pyqtSignal()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        # the title bar over the videos is the background, not a dialog's
        self.setProperty(CAPTION_AS_BACKGROUND, True)

        declarations = declared(current_platform())
        self.managers = declarations.managers
        self.connections = declarations.connections
        self.event_filters = declarations.event_filters
        self.global_event_filters = declarations.global_event_filters

        self.init()

    def process_arguments(self, argv):
        self.arguments_received.emit(argv)

    def restore_last_playlist(self):
        self.restore_requested.emit()

    def check_for_updates(self):
        self.update_check_requested.emit()
