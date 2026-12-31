# Managers

What the managers connect, hear of and filter, put together from what they
declare. Made by `just wiring`: don't edit it by hand. A test fails while it is
out of date.

An entry marked with a system is there only on it, a plugin's only while it is
on.

## Order

In the order they are made and started, after those each names;
stopped the other way round as the player closes.

```text
 1. video_driver       VideoDriverManager
 2. window_state       WindowStateManager
 3. video_blocks       VideoBlocksManager
 4. grid               GridManager
 5. tiles              TilesManager
 6. grid_templates     GridTemplatesManager
 7. grid_lines         GridLinesManager
 8. free_tiles         FreeTilesManager
 9. grid_edit          GridEditManager
10. background         BackgroundManager
11. tile_edit          TileEditManager
12. playlist           PlaylistManager
13. snapshots          SnapshotsManager
14. closed_videos      ClosedVideosManager
15. bookmarks          BookmarksManager             after playlist
16. lists              ListsManager                 after playlist
17. screensaver        ScreensaverManager
18. active_block       ActiveBlockManager
19. locations          LocationsManager
20. delete_file        DeleteFileManager
21. duplicate          DuplicateManager
22. video_parameters   VideoParametersManager
23. mouse_hide         MouseHideManager
24. drag_n_drop        DragNDropManager
25. pan                PanManager
26. zoom_select        ZoomSelectManager
27. single_mode        SingleModeManager
28. log                LogManager
29. stream_proxy       StreamProxyManager
30. add_videos         AddVideosManager
31. recent_list        RecentListManager
32. dialogs            DialogsManager
33. settings           SettingsManager
34. copied_links       CopiedLinksManager (plugin)
35. actions            ActionsManager
36. menu               MenuManager
37. media_session      MediaSessionManager          after actions
38. tray               TrayManager
39. update_check       UpdateCheckManager
40. ytdlp_update       YtdlpUpdateManager
41. macos_fileopen     MacOSFileOpenManager                         [macOS]
42. gpu_reset          GpuResetManager                              [Windows]
43. instance_listener  InstanceListenerManager                      [Windows, Linux]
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

playlist.error
    1. dialogs.error

playlist.grid_state_loaded
    1. grid_edit.stop
    2. tile_edit.stop
    3. grid.set_grid_state

playlist.lists_loaded
    1. lists.set_lists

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

playlist.snapshots_loaded
    1. snapshots.set_snapshots

playlist.videos_loaded
    1. video_blocks.add_videos

playlist.warning
    1. dialogs.warning

playlist.window_state_loaded
    1. window_state.restore_window_state

recent_list.error
    1. dialogs.error

recent_list.playlist_opened
    1. playlist.load_playlist_file

settings.reload
    1. video_blocks.reload_videos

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

video_blocks.player_crashed
    1. dialogs.player_crashed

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
    2. drag_n_drop.forget_closed

video_driver.crashed
    1. dialogs.player_crashed

window_state.away_changed
    1. screensaver.set_away
    2. video_blocks.update_on_show

window_state.closing
    1. player.stop_managers

window_state.pause_on_minimize
    1. video_blocks.pause_for_a_while
```

## Video blocks

What each video block is connected to as it is made, in that order. A slot
marked `(block)` is told which block it is.

```text
 1. block.about_to_close           -> video_blocks.close_single
 2. block.is_paused_change         -> video_blocks.playing_count_change
 3. block.is_meant_to_play_change  -> video_blocks.playing_count_change
 4. block.picture_shape_change     -> video_blocks.picture_shape_changed
 5. block.crashed                  -> video_blocks.player_crashed
 6. block.sync_percent             -> video_blocks.seek_sync_percent(block)
 7. block.sync_time                -> video_blocks.seek_sync_timecode(block)
 8. block.sync_percent_single      -> video_blocks.seek_all_percent
 9. block.sync_time_single         -> video_blocks.seek_others_timecode(block)
10. block.sync_paused              -> video_blocks.sync_frame_step_pause
11. block.sync_stepped             -> video_blocks.sync_frame_step(block)
12. block.sync_pause               -> video_blocks.sync_pause(block)
13. block.sync_view                -> video_blocks.sync_view(block)
14. block.sync_view_single         -> video_blocks.sync_view_single(block)
15. block.sync_rate                -> video_blocks.sync_rate(block)
16. block.time_change              -> video_blocks.follow_clock(block)
17. video_blocks.set_pause         -> block.set_pause
18. video_blocks.set_drag_ui       -> block.set_drag_ui
19. video_blocks.set_layout_drag   -> block.set_layout_drag
20. video_blocks.close_all_signal  -> block.close_silently
```

## Settings

Each slot called when the value in effect of a setting under it has
changed, in the order called. One of `block` is called on that part of
every video block.

```text
 1. video_driver.apply_log_level
    logging/log_level
 2. video_driver.apply_log_level_vlc
    logging/log_level_vlc
 3. video_driver.apply_log_level_mpv
    logging/log_level_mpv
 4. video_driver.apply_mpv_skip_frames
    player/mpv_skip_frames
 5. video_driver.apply_mpv_picture_quality
    player/mpv_picture_quality
 6. video_blocks.apply_seek_sync_mode
    playlist/seek_sync_mode
 7. video_blocks.forget_synced_view
    playlist/view_sync
 8. video_blocks.apply_subtitle_encoding
    video_defaults/subtitle_encoding
 9. video_blocks.apply_overlay_settings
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
10. background.apply
    playlist/background
    playlist/background_color
    playlist/background_title_bar_theme
11. playlist.update_window_title
    player/video_title_in_window
12. bookmarks.apply_bookmarks_shared
    playlist/bookmarks_shared
13. screensaver.refresh
    player/inhibit_screensaver
14. single_mode.apply_pause_background_videos
    playlist/pause_background_videos
15. single_mode.apply_strip
    playlist/single_mode_strip
16. single_mode.relayout
    playlist/single_mode_strip_side
17. single_mode.apply_crop
    playlist/single_mode_crop
18. log.apply_log_level
    logging/log_level
19. recent_list.clear_once_off
    player/recent_list_enabled
20. settings.apply_color_scheme
    player/color_scheme
21. settings.apply_cache_settings
    cache/mode
    cache/max_mb
22. actions.apply_bindings
    player/keymap
23. media_session.apply_enabled
    player/media_keys_background
24. media_session.refresh
    player/keymap
25. tray.apply_settings
    player/tray_icon
    player/hide_taskbar
26. gpu_reset.apply_settings                   [Windows]
    player/reload_after_gpu_reset
    player/video_driver
    player/mpv_output
27. block.sponsorblock.update
    sponsorblock/sponsor
    sponsorblock/selfpromo
    sponsorblock/interaction
    sponsorblock/intro
    sponsorblock/outro
    sponsorblock/preview
    sponsorblock/hook
    sponsorblock/filler
    sponsorblock/music_offtopic
    sponsorblock/poi_highlight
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
