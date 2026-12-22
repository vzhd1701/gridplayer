# Managers

What the managers connect, hear of and filter, put together from what they
declare. Made by `just wiring`: don't edit it by hand. A test fails while it is
out of date.

An entry marked with a system is there only on it.

## Order

In the order they are made and started, after those each names;
stopped the other way round as the player closes.

```text
 1. video_driver       VideoDriverManager
 2. window_state       WindowStateManager
 3. video_blocks       VideoBlocksManager
 4. grid               GridManager
 5. grid_templates     GridTemplatesManager
 6. grid_lines         GridLinesManager
 7. free_tiles         FreeTilesManager
 8. grid_edit          GridEditManager
 9. background         BackgroundManager
10. tile_edit          TileEditManager
11. playlist           PlaylistManager
12. snapshots          SnapshotsManager
13. closed_videos      ClosedVideosManager
14. bookmarks          BookmarksManager         after playlist
15. lists              ListsManager             after playlist
16. screensaver        ScreensaverManager
17. active_block       ActiveBlockManager
18. locations          LocationsManager
19. delete_file        DeleteFileManager
20. duplicate          DuplicateManager
21. video_parameters   VideoParametersManager
22. mouse_hide         MouseHideManager
23. drag_n_drop        DragNDropManager
24. pan                PanManager
25. zoom_select        ZoomSelectManager
26. single_mode        SingleModeManager
27. log                LogManager
28. stream_proxy       StreamProxyManager
29. add_videos         AddVideosManager
30. recent_list        RecentListManager
31. dialogs            DialogsManager
32. settings           SettingsManager
33. actions            ActionsManager
34. menu               MenuManager
35. media_session      MediaSessionManager
36. tray               TrayManager
37. update_check       UpdateCheckManager
38. ytdlp_update       YtdlpUpdateManager
39. macos_fileopen     MacOSFileOpenManager                     [macOS]
40. gpu_reset          GpuResetManager                          [Windows]
41. instance_listener  InstanceListenerManager                  [Windows, Linux]
```

## Signals

Each signal and the slots it calls, in the order called: the order they
are connected in. A signal of `player` is the player window's own.

```text
add_videos.error
    1. dialogs.error

add_videos.failed
    1. dialogs.failed

add_videos.videos_added
    1. grid.add_videos_to_layout
    2. window_state.activate_window

closed_videos.changed
    1. grid_edit.update_undo
    2. tile_edit.update_undo

closed_videos.warning
    1. dialogs.warning

drag_n_drop.playlist_dropped
    1. playlist.load_playlist_file

drag_n_drop.set_drag_ui
    1. video_blocks.cmd_set_drag_ui
    2. window_state.activate_window
    3. active_block.update_active_under_mouse

duplicate.warning
    1. dialogs.warning

gpu_reset.reload_needed  [Windows]
    1. video_blocks.reload_videos

grid.layout_changed
    1. grid.reload_video_grid
    2. grid_edit.refresh
    3. tile_edit.refresh
    4. active_block.update_active_under_mouse

grid.tiles_settled
    1. free_tiles.show_landing
    2. grid_edit.refresh
    3. tile_edit.refresh

grid.undo_changed
    1. grid_edit.update_undo
    2. tile_edit.update_undo

grid.warning
    1. dialogs.warning

grid_lines.snapping_changed
    1. grid_edit.update_settings
    2. tile_edit.update_settings

instance_listener.activate_requested  [Windows, Linux]
    1. window_state.activate_window

instance_listener.files_opened  [Windows, Linux]
    1. playlist.process_arguments

lists.error
    1. dialogs.error

macos_fileopen.file_opened  [macOS]
    1. playlist.process_arguments

player.arguments_received
    1. playlist.process_arguments

player.restore_requested
    1. playlist.restore_last_playlist

player.update_check_requested
    1. update_check.check_if_due
    2. ytdlp_update.check_if_due

playlist.alert
    1. window_state.activate_window

playlist.bookmarks_loaded
    1. bookmarks.set_bookmarks

playlist.bookmarks_shared_loaded
    1. bookmarks.set_bookmarks_shared

playlist.disable_mouse_click_events_loaded
    1. video_blocks.set_disable_mouse_click_events

playlist.disable_mouse_wheel_events_loaded
    1. video_blocks.set_disable_mouse_wheel_events

playlist.error
    1. dialogs.error

playlist.grid_state_loaded
    1. grid_edit.stop
    2. tile_edit.stop
    3. grid.set_grid_state

playlist.lists_loaded
    1. lists.set_lists

playlist.pause_background_videos_loaded
    1. single_mode.set_pause_background_videos

playlist.pause_minimized_loaded
    1. window_state.set_pause_minimized

playlist.pause_sync_loaded
    1. video_blocks.set_pause_sync

playlist.playlist_closed
    1. video_blocks.close_all
    2. window_state.restore_initial_size
    3. closed_videos.forget
    4. bookmarks.clear
    5. lists.clear

playlist.playlist_file_loaded
    1. recent_list.add_recent_playlist
    2. media_session.refresh

playlist.playlist_saved
    1. recent_list.add_recent_playlist
    2. media_session.refresh

playlist.rate_sync_loaded
    1. video_blocks.set_rate_sync

playlist.seek_sync_mode_loaded
    1. video_blocks.set_seek_sync_mode

playlist.shuffle_on_load_loaded
    1. playlist.set_shuffle_on_load

playlist.single_mode_crop_loaded
    1. single_mode.apply_crop

playlist.snapshots_loaded
    1. snapshots.set_snapshots

playlist.subtitle_encoding_loaded
    1. video_blocks.apply_subtitle_encoding

playlist.videos_loaded
    1. video_blocks.add_videos

playlist.view_sync_loaded
    1. video_blocks.set_view_sync

playlist.window_state_loaded
    1. window_state.restore_window_state

recent_list.error
    1. dialogs.error

recent_list.playlist_opened
    1. playlist.load_playlist_file

settings.gpu_reset_settings_changed  [Windows]
    1. gpu_reset.apply_settings

settings.keymap_changed
    1. actions.apply_bindings
    2. media_session.refresh

settings.reload
    1. video_blocks.reload_videos

settings.set_bookmarks_shared
    1. bookmarks.set_bookmarks_shared

settings.set_disable_mouse_click_events
    1. video_blocks.set_disable_mouse_click_events

settings.set_disable_mouse_wheel_events
    1. video_blocks.set_disable_mouse_wheel_events

settings.set_log_level
    1. log.set_log_level
    2. video_driver.set_log_level

settings.set_log_level_mpv
    1. video_driver.set_log_level_mpv

settings.set_log_level_vlc
    1. video_driver.set_log_level_vlc

settings.set_media_keys_background
    1. media_session.set_enabled

settings.set_mpv_picture_quality
    1. video_driver.set_mpv_picture_quality

settings.set_mpv_skip_frames
    1. video_driver.set_mpv_skip_frames

settings.set_pause_background_videos
    1. single_mode.set_pause_background_videos

settings.set_pause_minimized
    1. window_state.set_pause_minimized

settings.set_recent_list_enabled
    1. recent_list.set_recent_list_state

settings.set_screensaver
    1. screensaver.refresh

settings.set_single_mode_crop
    1. single_mode.apply_crop

settings.set_single_mode_strip
    1. single_mode.set_strip

settings.set_single_mode_strip_side
    1. single_mode.relayout

settings.set_subtitle_encoding
    1. video_blocks.apply_subtitle_encoding

settings.set_video_title_in_window
    1. playlist.set_video_title_in_window

settings.sponsorblock_changed
    1. video_blocks.apply_sponsorblock_settings

settings.tray_settings_changed
    1. tray.apply_settings

single_mode.mode_changed
    1. grid_edit.refresh
    2. tile_edit.refresh
    3. playlist.update_window_title
    4. grid.on_single_mode_changed
    5. media_session.refresh

snapshots.grid_state_loaded
    1. grid_edit.stop
    2. tile_edit.stop
    3. grid.set_grid_state

snapshots.warning
    1. dialogs.warning

tray.changed
    1. window_state.apply_taskbar

video_blocks.picture_shape_changed
    1. grid.fit_to_shapes

video_blocks.playings_videos_count_changed
    1. screensaver.screensaver_check
    2. media_session.refresh

video_blocks.reload_all_closed
    1. video_driver.cleanup

video_blocks.video_count_changed
     1. grid.forget_grid_changes
     2. grid.reload_video_grid
     3. grid_edit.refresh
     4. tile_edit.refresh
     5. playlist.update_window_title
     6. snapshots.clear_snapshots
     7. active_block.update_active_under_mouse
     8. mouse_hide.show_cursor
     9. single_mode.set_video_count
    10. media_session.refresh

video_blocks.videos_reloaded
    1. window_state.take_new_cells
    2. grid.reload_video_grid
    3. grid_edit.refresh
    4. tile_edit.refresh
    5. playlist.update_window_title
    6. active_block.update_active_under_mouse
    7. mouse_hide.show_cursor
    8. single_mode.take_new_cells
    9. media_session.refresh

video_blocks.videos_removed
    1. active_block.forget_closed

window_state.away_changed
    1. screensaver.set_away
    2. video_blocks.update_on_show

window_state.closing
    1. player.stop_managers

window_state.pause_on_minimize
    1. video_blocks.cmd_all_pause
```

## Settings

Each slot called when the value in effect of a setting under it has
changed, in the order called.

```text
1. video_blocks.apply_overlay_settings
    playlist/overlay_show
    playlist/overlay_delayed
    playlist/overlay_delay
    playlist/overlay_timeout
    playlist/overlay_keep_pointed
    playlist/overlay_fade
    playlist/overlay_on_load
    playlist/overlay_line
    playlist/overlay_marks
    playlist/overlay_marks_shown
    playlist/overlay_opacity
    playlist/overlay_parts
    playlist/show_overlay_border
2. background.apply
    playlist/background
    playlist/background_color
    playlist/background_title_bar_theme
```

## Event filters

Every event of the application, in the order asked: the first to take
one keeps it from the rest.

```text
1. macos_fileopen  [macOS]
2. mouse_hide
3. grid_lines
4. free_tiles
5. zoom_select
6. drag_n_drop
7. pan
```

The player window's, in the order asked: what is sent to the window,
and a drag or a drop a video's overlay passes on (`filter_event`).

```text
1. actions
2. menu
3. active_block
4. drag_n_drop
5. grid_edit
6. tile_edit
7. window_state
```
