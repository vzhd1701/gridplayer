from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from gridplayer.params import env
from gridplayer.player.manager import ManagersManager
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
from gridplayer.utils.qt import CAPTION_AS_BACKGROUND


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

        self.managers = {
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

        # the editors of the cells and the tiles: each changed with the grid,
        # and gone with it
        editor_connections = [
            ("grid.layout_changed", "refresh"),
            ("grid.tiles_settled", "refresh"),
            ("grid.undo_changed", "update_undo"),
            ("grid_lines.snapping_changed", "update_settings"),
            ("closed_videos.changed", "update_undo"),
            ("video_blocks.video_count_changed", "refresh"),
            ("single_mode.mode_changed", "refresh"),
            ("playlist.grid_state_loaded", "stop"),
            ("snapshots.grid_state_loaded", "stop"),
            ("window_state.closing", "stop"),
        ]

        self.connections = {
            "update_check": [
                ("s.update_check_requested", "check_if_due"),
            ],
            "ytdlp_update": [
                ("s.update_check_requested", "check_if_due"),
            ],
            "window_state": [
                ("pause_on_minimize", "video_blocks.cmd_all_pause"),
                ("away_changed", "screensaver.set_away"),
                ("away_changed", "video_blocks.update_on_show"),
            ],
            "grid": [
                ("warning", "dialogs.warning"),
                ("video_blocks.video_count_changed", "forget_grid_changes"),
                ("video_blocks.video_count_changed", "reload_video_grid"),
                ("layout_changed", "reload_video_grid"),
                ("video_blocks.picture_shape_changed", "fit_to_shapes"),
            ],
            "grid_edit": editor_connections,
            "tile_edit": editor_connections,
            "free_tiles": [
                ("grid.tiles_settled", "show_landing"),
            ],
            "background": [
                ("playlist.background_loaded", "apply"),
                ("settings.background_changed", "apply"),
            ],
            "screensaver": [
                ("video_blocks.playings_videos_count_changed", "screensaver_check")
            ],
            "mouse_hide": [
                ("video_blocks.video_count_changed", "show_cursor"),
            ],
            "media_session": [
                ("video_blocks.playings_videos_count_changed", "refresh"),
                ("video_blocks.video_count_changed", "refresh"),
                ("single_mode.mode_changed", "refresh"),
                ("playlist.playlist_file_loaded", "refresh"),
                ("playlist.playlist_saved", "refresh"),
                ("window_state.closing", "cleanup"),
            ],
            "active_block": [
                ("video_blocks.videos_removed", "forget_closed"),
                ("video_blocks.video_count_changed", "update_active_under_mouse"),
                ("grid.layout_changed", "update_active_under_mouse"),
            ],
            "drag_n_drop": [
                ("playlist_dropped", "playlist.load_playlist_file"),
                ("set_drag_ui", "video_blocks.cmd_set_drag_ui"),
                ("set_drag_ui", "window_state.activate_window"),
                ("set_drag_ui", "active_block.update_active_under_mouse"),
            ],
            "single_mode": [
                ("mode_changed", "grid.on_single_mode_changed"),
                ("video_blocks.video_count_changed", "set_video_count"),
            ],
            "video_blocks": [
                ("reload_all_closed", "video_driver.cleanup"),
            ],
            "settings": [
                ("reload", "video_blocks.reload_videos"),
                ("set_screensaver", "screensaver.refresh"),
                ("set_media_keys_background", "media_session.set_enabled"),
                ("set_video_title_in_window", "playlist.set_video_title_in_window"),
                ("set_log_level", "log.set_log_level"),
                ("set_log_level", "video_driver.set_log_level"),
                ("set_log_level_vlc", "video_driver.set_log_level_vlc"),
                ("set_log_level_mpv", "video_driver.set_log_level_mpv"),
                ("set_mpv_skip_frames", "video_driver.set_mpv_skip_frames"),
                (
                    "set_mpv_picture_quality",
                    "video_driver.set_mpv_picture_quality",
                ),
                ("set_recent_list_enabled", "recent_list.set_recent_list_state"),
                ("keymap_changed", "actions.apply_bindings"),
                # after the keymap's own, which its buttons go by
                ("keymap_changed", "media_session.refresh"),
                (
                    "set_disable_mouse_click_events",
                    "video_blocks.set_disable_mouse_click_events",
                ),
                (
                    "set_disable_mouse_wheel_events",
                    "video_blocks.set_disable_mouse_wheel_events",
                ),
                ("set_disable_overlay", "video_blocks.set_disable_overlay"),
                (
                    "set_pause_background_videos",
                    "single_mode.set_pause_background_videos",
                ),
                ("set_single_mode_strip", "single_mode.set_strip"),
                ("set_single_mode_strip_side", "single_mode.relayout"),
                ("set_single_mode_crop", "single_mode.apply_crop"),
                ("set_pause_minimized", "window_state.set_pause_minimized"),
                (
                    "set_show_overlay_border",
                    "video_blocks.set_show_overlay_border",
                ),
                (
                    "set_overlay_hide_on_timeout",
                    "video_blocks.set_overlay_hide_on_timeout",
                ),
                ("set_overlay_timeout", "video_blocks.set_overlay_timeout"),
                (
                    "set_subtitle_encoding",
                    "video_blocks.apply_subtitle_encoding",
                ),
                (
                    "sponsorblock_changed",
                    "video_blocks.apply_sponsorblock_settings",
                ),
            ],
            "playlist": [
                ("s.arguments_received", "process_arguments"),
                ("s.restore_requested", "restore_last_playlist"),
                ("playlist_file_loaded", "recent_list.add_recent_playlist"),
                ("playlist_saved", "recent_list.add_recent_playlist"),
                ("playlist_closed", "video_blocks.close_all"),
                ("playlist_closed", "window_state.restore_initial_size"),
                ("video_blocks.video_count_changed", "update_window_title"),
                ("single_mode.mode_changed", "update_window_title"),
                ("window_state_loaded", "window_state.restore_window_state"),
                ("grid_state_loaded", "grid.set_grid_state"),
                ("snapshots_loaded", "snapshots.set_snapshots"),
                ("seek_sync_mode_loaded", "video_blocks.set_seek_sync_mode"),
                ("view_sync_loaded", "video_blocks.set_view_sync"),
                ("pause_sync_loaded", "video_blocks.set_pause_sync"),
                ("rate_sync_loaded", "video_blocks.set_rate_sync"),
                ("shuffle_on_load_loaded", "playlist.set_shuffle_on_load"),
                (
                    "disable_mouse_click_events_loaded",
                    "video_blocks.set_disable_mouse_click_events",
                ),
                (
                    "disable_mouse_wheel_events_loaded",
                    "video_blocks.set_disable_mouse_wheel_events",
                ),
                (
                    "disable_overlay_loaded",
                    "video_blocks.set_disable_overlay",
                ),
                (
                    "pause_background_videos_loaded",
                    "single_mode.set_pause_background_videos",
                ),
                (
                    "pause_minimized_loaded",
                    "window_state.set_pause_minimized",
                ),
                (
                    "show_overlay_border_loaded",
                    "video_blocks.set_show_overlay_border",
                ),
                ("single_mode_crop_loaded", "single_mode.apply_crop"),
                (
                    "overlay_hide_on_timeout_loaded",
                    "video_blocks.set_overlay_hide_on_timeout",
                ),
                (
                    "overlay_timeout_loaded",
                    "video_blocks.set_overlay_timeout",
                ),
                (
                    "subtitle_encoding_loaded",
                    "video_blocks.apply_subtitle_encoding",
                ),
                ("videos_loaded", "video_blocks.add_videos"),
                ("alert", "window_state.activate_window"),
                ("error", "dialogs.error"),
            ],
            "closed_videos": [
                ("playlist.playlist_closed", "forget"),
                ("warning", "dialogs.warning"),
            ],
            "duplicate": [
                ("warning", "dialogs.warning"),
            ],
            "snapshots": [
                ("grid_state_loaded", "grid.set_grid_state"),
                ("video_blocks.video_count_changed", "clear_snapshots"),
                ("warning", "dialogs.warning"),
            ],
            # after the playlist's own: the cells close before their
            # bookmarks are cleared away
            "bookmarks": [
                ("playlist.bookmarks_loaded", "set_bookmarks"),
                ("playlist.bookmarks_shared_loaded", "set_bookmarks_shared"),
                ("playlist.playlist_closed", "clear"),
                ("settings.set_bookmarks_shared", "set_bookmarks_shared"),
            ],
            # after the playlist's own as well: the cells close before the
            # lists they play from are cleared away
            "lists": [
                ("playlist.lists_loaded", "set_lists"),
                ("playlist.playlist_closed", "clear"),
                ("error", "dialogs.error"),
                ("window_state.closing", "cleanup"),
            ],
            "add_videos": [
                ("videos_added", "grid.add_videos_to_layout"),
                ("videos_added", "window_state.activate_window"),
                ("error", "dialogs.error"),
                ("failed", "dialogs.failed"),
            ],
            "recent_list": [
                ("playlist_opened", "playlist.load_playlist_file"),
                ("error", "dialogs.error"),
            ],
            "tray": [
                ("settings.tray_settings_changed", "apply_settings"),
                # whether the taskbar button can go depends on the icon
                ("changed", "window_state.apply_taskbar"),
                ("window_state.closing", "cleanup"),
            ],
        }

        if env.IS_MACOS:
            self.managers["macos_fileopen"] = MacOSFileOpenManager
            self.connections["macos_fileopen"] = [
                ("file_opened", "playlist.process_arguments")
            ]
            self.global_event_filters.append("macos_fileopen")
        else:
            self.managers["instance_listener"] = InstanceListenerManager
            self.connections["instance_listener"] = [
                # the window back from the tray before the files come in
                ("activate_requested", "window_state.activate_window"),
                ("files_opened", "playlist.process_arguments"),
                ("window_state.closing", "cleanup"),
            ]

        self.global_event_filters.append("mouse_hide")
        # takes a press on a line between cells before anything else would
        self.global_event_filters.append("grid_lines")
        # and a press on a tile's edge, or a drag of the tile, in Free Tiles
        self.global_event_filters.append("free_tiles")
        # takes its press before a drag would move the video, or the picture
        self.global_event_filters.append("zoom_select")
        # Linux in-window drag is a fake drag (KWin cursor + GNOME modifiers).
        self.global_event_filters.append("drag_n_drop")
        # wherever the middle button goes once pressed on a video
        self.global_event_filters.append("pan")

        self.event_filters = [
            "window_state",
            # the editors of the cells and tiles follow the player as it moves
            "grid_edit",
            "tile_edit",
            "drag_n_drop",
            "active_block",
            "menu",
            # After other filters: only consumes when a mouse chord matches.
            # Receives events targeted at the Player (empty chrome), not VideoBlocks.
            "actions",
        ]

        self.init()

    def process_arguments(self, argv):
        self.arguments_received.emit(argv)

    def restore_last_playlist(self):
        self.restore_requested.emit()

    def check_for_updates(self):
        self.update_check_requested.emit()
