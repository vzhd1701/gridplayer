# Commands

What each manager gives `ctx.commands`, and what names it. Made by `just
wiring`: don't edit it by hand. A test fails while it is out of date.

A command is named by actions (`params/actions.py`) and submenus
(`params/menu.py`), counted by the role it has in them; by the menus a
module makes as they are shown; and by the code that calls it, through
`ctx.commands`. One that nothing names is marked `-`: a slot, or
nothing. A manager marked with a system is there only on it.

## window_state

`WindowStateManager`

```text
activate_window         code: add_videos, drag_n_drop, media_session, tray
close                   -
forget_minimize_pause   code: media_session
fullscreen              actions: func 1
is_fullscreen           actions: check_if 1
is_pause_minimized      actions: check_if 1
is_window_away          code: media_session, tray
minimize                actions: func 1
quit                    actions: func 1 · code: tray
set_pause_minimized     -
toggle_pause_minimized  actions: func 1
toggle_window           code: tray
```

## video_blocks

`VideoBlocksManager`

```text
add_video_blocks                   code: grid
all                                actions: func 171
all_pause                          actions: func 1
all_play                           actions: func 1
all_play_pause                     actions: func 1
all_seek_step                      actions: func 6
all_seek_timecode                  actions: func 1
all_set_audio_delay                actions: func 1
all_set_auto_reload_timer          actions: func 1
all_set_list_fail_wait             actions: func 1
all_set_picture_time               actions: func 1
all_set_subtitle_delay             actions: func 1
clear_offsets                      actions: func 1
forget_synced_view                 code: snapshots
has_offsets                        actions: enable_if 1
is_all_audio_effect_possible       actions: enable_if 25
is_all_videos_param_set_to         actions: check_if 50
is_any_videos_have_audio           actions: show_if 44
is_any_videos_have_bookmarks       actions: show_if 2
is_any_videos_have_chapters        actions: show_if 3
is_any_videos_have_subtitles       actions: show_if 4
is_any_videos_have_video           actions: show_if 65
is_any_videos_initialized          actions: show_if 1
is_any_videos_live                 actions: show_if 1
is_any_videos_local_file           actions: show_if 7
is_any_videos_navigable            actions: show_if 6
is_any_videos_picture              actions: show_if 2
is_any_videos_playable             actions: show_if 2
is_any_videos_playable_not_live    actions: show_if 4
is_any_videos_seekable             actions: show_if 34
is_any_videos_still                actions: show_if 8
is_any_videos_stoppable            actions: show_if 1
is_disable_mouse_click_events      actions: check_if 1
is_disable_mouse_wheel_events      actions: check_if 1
is_disable_overlay                 actions: check_if 1
is_line_up_possible                actions: enable_if 1
is_overlay_hide_on_timeout         actions: check_if 1
is_overlay_show_set_to             actions: check_if 3
is_pause_sync                      actions: check_if 1
is_rate_sync                       actions: check_if 1
is_seek_sync_mode_set_to           actions: check_if 3, enable_if 1
is_show_overlay_border             actions: check_if 1
is_videos                          actions: enable_if 1
is_view_sync                       actions: check_if 1
line_up_offsets                    actions: func 1
reload_all                         actions: func 1
remove_video_blocks                code: grid
seek_step_label                    actions: value_getter 12
set_disable_mouse_click_events     -
set_disable_mouse_wheel_events     -
set_layout_drag                    code: layout_drag
set_overlay_show                   actions: func 3
set_overlays_suppressed            code: layout_edit
set_pause_sync                     -
set_rate_sync                      -
set_seek_sync_mode                 actions: func 3
set_video_decoding_stopped         code: window_state
set_view_sync                      -
toggle_disable_mouse_click_events  actions: func 1
toggle_disable_mouse_wheel_events  actions: func 1
toggle_disable_overlay             actions: func 1
toggle_overlay_hide_on_timeout     actions: func 1
toggle_pause_sync                  actions: func 1
toggle_rate_sync                   actions: func 1
toggle_show_overlay_border         actions: func 1
toggle_view_sync                   actions: func 1
video_count_batch                  code: grid
```

## grid

`GridManager`

```text
add_video_after              code: duplicate
add_videos_to_layout         code: bookmarks, lists
apply_grid_config            code: playlist
apply_grid_template          code: grid_templates
are_tiles_stackable          code: video_parameters
arrange_tiles                actions: func 1 · code: tile_edit
ask_fixed_grid_size          actions: func 2
ask_grid_size                actions: func 1
begin_grid_change            code: free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
bring_free_tile_to_front     code: free_tiles, tile_edit
can_place_grid_cell          code: grid_edit
can_resize_fixed_grid        code: grid_edit
can_set_grid_cell_span       code: grid_edit
cancel_grid_change           code: free_tiles, tile_edit
end_grid_change              code: free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
fill_tile_space              actions: func 1 · code: widgets/video_block_cell_size
fit_grid_lines               actions: func 1 · code: grid_edit
fit_tile_to_video            actions: func 1 · code: widgets/video_block_cell_size
fit_tiles_to_window          actions: func 1 · code: tile_edit
free_page                    code: free_tiles, tile_edit
free_tile_landing            code: free_tiles, tile_edit
get_cell_at                  code: drag_n_drop, menu
get_fixed_grid_size          actions: value_getter 1
get_grid_size                actions: value_getter 1
grid_area                    code: grid_edit, grid_lines
grid_cell_count              code: single_mode
grid_cell_room               code: grid_edit
grid_cell_span               code: grid_edit
grid_drop_mode               code: drag_n_drop
grid_free_capacity           code: add_videos, closed_videos, duplicate
grid_lines                   code: grid_edit
grid_place_of                code: closed_videos
grid_template_now            code: grid_templates
has_locked_tiles             actions: enable_if 1
is_grid_cell_shapable        actions: show_if 4 · code: grid_edit
is_grid_cell_sizable         actions: show_if 3
is_grid_cell_sized           actions: enable_if 1
is_grid_cell_steppable       actions: enable_if 6 · code: widgets/video_block_cell_size
is_grid_crop_set_to          actions: check_if 6
is_grid_fit                  actions: check_if 1
is_grid_fixed                code: grid_edit, grid_templates, layout_edit
is_grid_free                 actions: show_if 19, inline_if 1, toggle 1 · code: free_tiles, grid_edit, layout_edit, tile_edit
is_grid_lines_fittable       actions: enable_if 1 · code: grid_edit
is_grid_lines_moved          actions: enable_if 1 · code: grid_edit
is_grid_link                 actions: check_if 1
is_grid_match_shapes         actions: check_if 1
is_grid_mode_set_to          actions: check_if 6, show_if 36, inline_if 1, toggle 2 · code: free_tiles, grid_edit, tile_edit
is_grid_preallocate          actions: check_if 1
is_grid_redoable             actions: enable_if 1 · code: grid_edit, tile_edit
is_grid_reorder              actions: check_if 2 · code: tile_edit
is_grid_shaped_as            code: grid_templates
is_grid_size_auto            actions: enable_if 1
is_grid_sized                actions: enable_if 1
is_grid_template             actions: check_if 6
is_grid_undoable             actions: enable_if 1 · code: grid_edit, tile_edit
is_tile_animate              actions: check_if 1 · code: tile_edit
is_tile_ask_arrange          actions: check_if 1
is_tile_auto_lock            actions: check_if 1 · code: tile_edit
is_tile_crop                 actions: check_if 6
is_tile_fittable             actions: enable_if 1 · code: widgets/video_block_cell_size
is_tile_lockable             actions: enable_if 1
is_tile_locked               actions: check_if 1 · code: widgets/video_block_cell_size
is_tile_overlap              actions: check_if 3
is_tile_pull                 actions: check_if 3
is_tile_resize               actions: check_if 2
is_tile_room_makeable        actions: enable_if 1
is_tile_space_fillable       actions: enable_if 1 · code: widgets/video_block_cell_size
is_tile_stackable            actions: enable_if 2
is_tiles_stacked             actions: show_if 3 · code: video_parameters
layout_drop                  code: add_videos, drag_n_drop, tile_edit
layout_order                 code: active_block, bookmarks, lists, locations, playlist, single_mode, snapshots, video_parameters
lock_free_tile               code: tile_edit
lock_tile                    actions: func 1 · code: widgets/video_block_cell_size
make_grid_fixed              code: grid_edit
make_room                    actions: func 1
movable_lines                code: grid_lines
place_grid_cell              code: grid_edit
put_back_videos              code: closed_videos
redo_grid                    actions: func 1
reset_grid_cell_size         actions: func 1
reset_grid_lines             actions: func 1 · code: grid_edit
reset_grid_sizes             actions: func 1
resize_fixed_grid            code: grid_edit
set_add_anchor               code: menu
set_free_tiles               code: free_tiles, tile_edit
set_grid_cell_span           code: grid_edit
set_grid_crop                actions: func 6
set_grid_editing             code: grid_edit
set_grid_mode                actions: func 5 · code: layout_edit, tile_edit
set_grid_state               -
set_grid_template            actions: func 6
set_grid_weights             code: grid_edit, grid_lines
set_tile_crop                actions: func 6 · code: tile_edit
set_tile_overlap             actions: func 3 · code: tile_edit
set_tile_pull                actions: func 3 · code: tile_edit
set_tile_resize              actions: func 2 · code: tile_edit
shuffle_layout               actions: func 1 · code: playlist
stack_free_tile              code: tile_edit
stack_free_tiles             code: video_parameters
stack_tile                   actions: func 2
step_grid_cell               actions: func 6 · code: widgets/video_block_cell_size
strip_held_video_at          code: active_block
switch_grid_preallocate      actions: func 1
switch_is_grid_fit           actions: func 1
switch_is_grid_link          actions: func 1
switch_is_grid_match_shapes  actions: func 1
switch_is_grid_reorder       actions: func 2 · code: tile_edit
tile_crop                    code: tile_edit
tile_overlap                 code: free_tiles, tile_edit
tile_pull                    code: tile_edit
tile_resize                  code: tile_edit
toggle_tile_animate          actions: func 1 · code: tile_edit
toggle_tile_ask_arrange      actions: func 1
toggle_tile_auto_lock        actions: func 1 · code: tile_edit
undo_grid                    actions: func 1
unlock_all_tiles             actions: func 1
```

## grid_templates

`GridTemplatesManager`

```text
can_save_grid_template               actions: enable_if 1
delete_all_grid_templates            menus: grid_templates
delete_grid_template                 menus: grid_templates
is_grid_fixed_custom                 actions: check_if 1
is_own_grid_template                 menus: grid_templates
menu_generator_delete_grid_template  actions: menu_generator 1
menu_generator_own_grid_templates    actions: menu_generator 1
save_grid_template                   actions: func 1
set_own_grid_template                menus: grid_templates
```

## grid_lines

`GridLinesManager`

```text
is_grid_line_snap       actions: check_if 1, enable_if 7 · code: free_tiles, grid_edit, tile_edit
is_show_grid_lines      actions: check_if 1
toggle_grid_line_snap   actions: func 1 · code: grid_edit, tile_edit
toggle_show_grid_lines  actions: func 1
```

## free_tiles

`FreeTilesManager`

```text
is_tile_pressed   code: drag_n_drop
is_tile_snap      actions: check_if 7
set_tile_snaps    code: tile_edit
tile_drag_of      code: tile_edit
tile_snaps        code: tile_edit
toggle_tile_snap  actions: func 7
```

## grid_edit

`GridEditManager`

```text
edit_grid            actions: func 1
edit_grid_cells      code: layout_edit
is_editing_grid      actions: check_if 1 · code: layout_edit
pick_grid_cell_span  code: widgets/video_block_cell_size
```

## tile_edit

`TileEditManager`

```text
edit_free_tiles        code: grid_edit, layout_edit
is_editing_free_tiles  code: grid_edit
```

## playlist

`PlaylistManager`

```text
check_playlist_save     code: window_state
close_playlist          actions: func 1
force_close_playlist    code: window_state
is_playlist_changed     actions: enable_if 2
is_playlist_saved       actions: enable_if 1
is_shuffle_on_load      actions: check_if 1
open_playlist           actions: func 1
playlist_settings       actions: func 1 · code: bookmarks, lists
remember_last_playlist  code: window_state
save_playlist           actions: func 1
save_playlist_as        actions: func 1
saved_playlist_path     code: media_session
set_shuffle_on_load     -
toggle_shuffle_on_load  actions: func 1
```

## snapshots

`SnapshotsManager`

```text
delete_snapshot     actions: func 10
is_snapshot_exists  actions: show_if 20
load_snapshot       actions: func 10
save_snapshot       actions: func 10
```

## closed_videos

`ClosedVideosManager`

```text
is_any_video_closed             actions: enable_if 2 · code: grid_edit, tile_edit
menu_generator_recently_closed  actions: menu_generator 1
remember_closed                 code: grid, video_blocks
reopen_closed_video             actions: func 1 · menus: closed_videos
```

## bookmarks

`BookmarksManager`

```text
bookmarks_in_playlist           actions: func 1
bookmarks_page                  code: playlist
bookmarks_to_save               code: playlist
confirm_bookmarks_shared        code: playlist
forget_bookmarks_of_cells_gone  code: playlist
is_bookmarks_shared             actions: check_if 1 · code: playlist
toggle_bookmarks_shared         actions: func 1
```

## lists

`ListsManager`

```text
forget_left_lists        code: playlist
is_active_list_cell      actions: show_if 14
is_active_video_set      actions: show_if 1
is_any_videos_list_cell  actions: show_if 7
let_go_of_list_window    code: playlist
list_window_for          code: widgets/video_block_navigation
lists_in_playlist        actions: func 1
lists_page               code: playlist
lists_to_save            code: playlist
make_list_for            code: video_parameters
manage_list              actions: func 1
open_list_in_new_cell    -
```

## active_block

`ActiveBlockManager`

```text
active                          actions: func 226, check_if 4, value_getter 6 · menus: active_block · code: actions
active_list_aspect_ratio_title  actions: value_getter 1
active_list_crop_ratio_title    actions: value_getter 1
get_video_block_at              -
get_video_block_under_mouse     code: drag_n_drop, pan, zoom_select
is_active_aspect_ratio_default  actions: check_if 1
is_active_audio_default         menus: active_block
is_active_audio_device          menus: active_block
is_active_audio_device_default  menus: active_block
is_active_audio_device_missing  menus: active_block
is_active_audio_disabled        menus: active_block
is_active_audio_language        menus: active_block
is_active_audio_preferred       menus: active_block
is_active_audio_track           menus: active_block
is_active_bookmark_here         menus: active_block
is_active_bookmark_reachable    menus: active_block
is_active_chapter_playing       menus: active_block
is_active_chapter_reachable     menus: active_block
is_active_crop_custom           actions: check_if 1
is_active_crop_listed           actions: check_if 1
is_active_crop_off              actions: check_if 1
is_active_has_audio             actions: show_if 43 · menus: active_block
is_active_has_bookmarks         actions: show_if 3 · menus: active_block
is_active_has_chapters          actions: show_if 4 · menus: active_block
is_active_has_subtitles         actions: show_if 4
is_active_has_video             actions: show_if 90
is_active_initialized           actions: show_if 3 · menus: active_block
is_active_list_aspect_ratio     actions: show_if 1
is_active_list_crop_ratio       actions: show_if 1
is_active_live                  actions: show_if 5
is_active_local_file            actions: show_if 6 · menus: active_block
is_active_multistream           actions: show_if 1 · menus: active_block
is_active_navigable             actions: show_if 6
is_active_param_set_to          actions: check_if 119, show_if 2, toggle 2 · menus: active_block
is_active_pausable              actions: show_if 1
is_active_picture               actions: show_if 2
is_active_playable              actions: show_if 5
is_active_playing_file          actions: show_if 4
is_active_runtime_param_set_to  -
is_active_seekable              actions: show_if 45
is_active_still                 actions: show_if 8
is_active_stoppable             actions: show_if 1
is_active_subtitle_default      menus: active_block
is_active_subtitle_disabled     menus: active_block
is_active_subtitle_preferred    menus: active_block
is_active_subtitle_site         menus: active_block
is_active_subtitle_track        menus: active_block
is_audio_effect_possible        actions: enable_if 24
is_deinterlace_mode_possible    actions: enable_if 10
is_subtitle_file_readable       menus: active_block
menu_generator_audio_device     actions: menu_generator 1
menu_generator_audio_track      actions: menu_generator 1
menu_generator_bookmarks        actions: menu_generator 1
menu_generator_chapters         actions: menu_generator 1
menu_generator_stream_quality   actions: menu_generator 1
menu_generator_subtitle_track   actions: menu_generator 1
menu_generator_video_track      actions: menu_generator 1
next_active                     actions: func 1
previous_active                 actions: func 1
update_active_under_mouse       code: layout_drag, single_mode
```

## locations

`LocationsManager`

```text
copy_active_file_name    actions: func 1
copy_active_file_path    actions: func 1
copy_active_url          actions: func 1
copy_active_url_at_time  actions: func 1
copy_all_locations       actions: func 1
is_active_file           actions: show_if 3
is_active_url            actions: show_if 1
is_active_url_at_time    actions: show_if 1
is_active_web_url        actions: show_if 1
open_active_url          actions: func 1
show_active_in_folder    actions: func 1
```

## delete_file

`DeleteFileManager`

```text
delete_active_file   actions: func 1
is_active_deletable  actions: show_if 1
```

## duplicate

`DuplicateManager`

```text
duplicate_active      actions: func 1
is_active_duplicable  actions: show_if 1
```

## video_parameters

`VideoParametersManager`

```text
is_active_effect_on        actions: check_if 6
is_active_effect_possible  actions: enable_if 6
is_active_picture_changed  actions: enable_if 1
is_any_picture_changed     actions: enable_if 1
is_video_parameters_open   -
open_equalizer             actions: func 1
open_equalizer_all         actions: func 1
open_video_parameters      actions: func 1
open_video_parameters_all  actions: func 1
open_video_parameters_for  code: widgets/video_block
open_video_view            actions: func 1
open_video_zoom            actions: func 1
reset_all_pictures         actions: func 1
```

## drag_n_drop

`DragNDropManager`

```text
forget_drag_press       code: layout_drag
handle_fake_drag_click  code: actions
```

## pan

`PanManager`

```text
is_pan_press  code: drag_n_drop, free_tiles
```

## zoom_select

`ZoomSelectManager`

```text
arm_zoom_selection  actions: func 1
```

## single_mode

`SingleModeManager`

```text
is_active_in_strip                actions: show_if 1
is_more_than_one_video            actions: show_if 11
is_pause_background_videos        actions: check_if 1
is_single_mode                    actions: enable_if 1, show_if 16, toggle 1
is_single_mode_available          actions: show_if 1
is_single_mode_crop_set_to        actions: check_if 6
is_single_mode_strip_set_to       actions: check_if 3, enable_if 5
is_single_mode_strip_side_set_to  actions: check_if 5
next_single_video                 actions: func 1
previous_single_video             actions: func 1
set_pause_background_videos       -
set_single_mode_crop              actions: func 6
set_single_mode_strip             actions: func 3
set_single_mode_strip_side        actions: func 5
show_big                          actions: func 1
single_mode_video                 code: single_mode
strip_videos                      code: grid
toggle_pause_background_videos    actions: func 1
toggle_single_video               actions: func 1
```

## stream_proxy

`StreamProxyManager`

```text
add_stream      code: widgets/video_block_stream
stream_failure  code: widgets/video_block_stream
```

## add_videos

`AddVideosManager`

```text
add_folder          actions: func 1
add_from_clipboard  actions: func 1
add_media           code: drag_n_drop, playlist, recent_list
add_urls            actions: func 1
add_videos          actions: func 1
is_clipboard_full   actions: enable_if 1
read_for_cell       code: widgets/video_block
```

## recent_list

`RecentListManager`

```text
add_recent_uris                  code: add_videos
add_recent_videos                code: drag_n_drop
add_video                        menus: recent_list
clear_recent_playlists           menus: recent_list
clear_recent_videos              menus: recent_list
is_any_recent_playlists          actions: enable_if 1
is_any_recent_videos             actions: enable_if 1
is_recent_list_enabled           actions: show_if 2
menu_generator_recent_playlists  actions: menu_generator 1
menu_generator_recent_videos     actions: menu_generator 1
open_recent_playlist             menus: recent_list
```

## dialogs

`DialogsManager`

```text
about    actions: func 1
warning  code: widgets/video_block, widgets/video_block_audio, widgets/video_block_screenshot
```

## settings

`SettingsManager`

```text
settings  actions: func 1
```

## menu

`MenuManager`

```text
fill_menu  code: video_parameters
```

## tray

`TrayManager`

```text
show_tray_note  code: window_state
```
