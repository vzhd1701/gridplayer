"""The managers, as one calls another: `self._app.closed_videos.remember(...)`.

Each is here under its `name` with its own class, so ty checks what is called
and with what, and an editor goes to it. The classes are imported for that
only: a manager needs no other to be imported.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from gridplayer.player.managers.actions import ActionsManager
    from gridplayer.player.managers.active_block import ActiveBlockManager
    from gridplayer.player.managers.add_videos import AddVideosManager
    from gridplayer.player.managers.background import BackgroundManager
    from gridplayer.player.managers.bookmarks import BookmarksManager
    from gridplayer.player.managers.closed_videos import ClosedVideosManager
    from gridplayer.player.managers.delete_file import DeleteFileManager
    from gridplayer.player.managers.dialogs import DialogsManager
    from gridplayer.player.managers.drag_n_drop import DragNDropManager
    from gridplayer.player.managers.duplicate import DuplicateManager
    from gridplayer.player.managers.free_tiles import FreeTilesManager
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.player.managers.grid_edit import GridEditManager
    from gridplayer.player.managers.grid_lines import GridLinesManager
    from gridplayer.player.managers.grid_templates import GridTemplatesManager
    from gridplayer.player.managers.lists import ListsManager
    from gridplayer.player.managers.locations import LocationsManager
    from gridplayer.player.managers.log import LogManager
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
    from gridplayer.player.managers.tiles import TilesManager
    from gridplayer.player.managers.tray import TrayManager
    from gridplayer.player.managers.update_check import UpdateCheckManager
    from gridplayer.player.managers.video_blocks import VideoBlocksManager
    from gridplayer.player.managers.video_driver import VideoDriverManager
    from gridplayer.player.managers.video_parameters import VideoParametersManager
    from gridplayer.player.managers.window_state import WindowStateManager
    from gridplayer.player.managers.ytdlp_update import YtdlpUpdateManager
    from gridplayer.player.managers.zoom_select import ZoomSelectManager


class App:
    """The managers of a player, each put here as it is made: one made later
    (see player.MANAGERS) is not here yet in a manager's `__init__`, and all
    are from `start()` on. One only some systems have is not listed, as no
    other can count on it."""

    video_driver: VideoDriverManager
    window_state: WindowStateManager
    video_blocks: VideoBlocksManager
    grid: GridManager
    tiles: TilesManager
    grid_templates: GridTemplatesManager
    grid_lines: GridLinesManager
    free_tiles: FreeTilesManager
    grid_edit: GridEditManager
    background: BackgroundManager
    tile_edit: TileEditManager
    playlist: PlaylistManager
    snapshots: SnapshotsManager
    closed_videos: ClosedVideosManager
    bookmarks: BookmarksManager
    lists: ListsManager
    screensaver: ScreensaverManager
    active_block: ActiveBlockManager
    locations: LocationsManager
    delete_file: DeleteFileManager
    duplicate: DuplicateManager
    video_parameters: VideoParametersManager
    mouse_hide: MouseHideManager
    drag_n_drop: DragNDropManager
    pan: PanManager
    zoom_select: ZoomSelectManager
    single_mode: SingleModeManager
    log: LogManager
    stream_proxy: StreamProxyManager
    add_videos: AddVideosManager
    recent_list: RecentListManager
    dialogs: DialogsManager
    settings: SettingsManager
    actions: ActionsManager
    menu: MenuManager
    media_session: MediaSessionManager
    tray: TrayManager
    update_check: UpdateCheckManager
    ytdlp_update: YtdlpUpdateManager
