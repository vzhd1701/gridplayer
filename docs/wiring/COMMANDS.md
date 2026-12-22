# Commands

What each manager gives `ctx.commands`, and what names it. Made by `just
wiring`: don't edit it by hand. A test fails while it is out of date.

A command with its manager's name is for actions (`params/actions/`) and
submenus (`params/menu.py`), counted by the role it has in them, and for the
menus a module makes as they are shown. Before it is its kind: `does` for
what is chosen, `asks` for a tick, a value or whether an item is there,
`menus` for what fills a menu. One without is for the code that calls it,
through `ctx.commands`. After `calls` is what other managers call of the
manager itself, through `self._app`. One that nothing names is marked `-`.
A manager marked with a system is there only on it.

## window_state

`WindowStateManager`

```text
does   window_state.minimize                actions: func 1
does   window_state.quit                    actions: func 1
does   window_state.toggle_fullscreen       actions: func 1
does   window_state.toggle_pause_minimized  actions: func 1
asks   window_state.is_fullscreen           actions: check_if 1
asks   window_state.is_pause_minimized      actions: check_if 1
activate_window                             code: add_videos, drag_n_drop, media_session, tray
forget_minimize_pause                       code: media_session
is_window_away                              code: media_session, tray
quit                                        code: tray
toggle_window                               code: tray
```

## video_blocks

`VideoBlocksManager`

```text
does   video_blocks.ask_audio_delay                 actions: func 1
does   video_blocks.ask_auto_reload_timer           actions: func 1
does   video_blocks.ask_list_fail_wait              actions: func 1
does   video_blocks.ask_picture_time                actions: func 1
does   video_blocks.ask_subtitle_delay              actions: func 1
does   video_blocks.ask_timecode                    actions: func 1
does   video_blocks.clear_offsets                   actions: func 1
does   video_blocks.do                              actions: func 171
does   video_blocks.line_up_offsets                 actions: func 1
does   video_blocks.pause                           actions: func 1
does   video_blocks.play                            actions: func 1
does   video_blocks.play_pause                      actions: func 1
does   video_blocks.reload                          actions: func 1
does   video_blocks.seek_step                       actions: func 6
does   video_blocks.set_overlay_show                actions: func 3
does   video_blocks.set_seek_sync                   actions: func 3
does   video_blocks.toggle_mouse_click_off          actions: func 1
does   video_blocks.toggle_mouse_wheel_off          actions: func 1
does   video_blocks.toggle_overlay_border           actions: func 1
does   video_blocks.toggle_overlay_hide_on_timeout  actions: func 1
does   video_blocks.toggle_overlay_off              actions: func 1
does   video_blocks.toggle_pause_sync               actions: func 1
does   video_blocks.toggle_rate_sync                actions: func 1
does   video_blocks.toggle_view_sync                actions: func 1
asks   video_blocks.all_have_param                  actions: check_if 50
asks   video_blocks.any_has_audio                   actions: show_if 44
asks   video_blocks.any_has_bookmarks               actions: show_if 2
asks   video_blocks.any_has_chapters                actions: show_if 3
asks   video_blocks.any_has_subtitles               actions: show_if 4
asks   video_blocks.any_has_video                   actions: show_if 65
asks   video_blocks.any_is_initialized              actions: show_if 1
asks   video_blocks.any_is_live                     actions: show_if 1
asks   video_blocks.any_is_local_file               actions: show_if 7
asks   video_blocks.any_is_navigable                actions: show_if 6
asks   video_blocks.any_is_picture                  actions: show_if 2
asks   video_blocks.any_is_playable                 actions: show_if 2
asks   video_blocks.any_is_playable_not_live        actions: show_if 4
asks   video_blocks.any_is_seekable                 actions: show_if 34
asks   video_blocks.any_is_still                    actions: show_if 8
asks   video_blocks.any_is_stoppable                actions: show_if 1
asks   video_blocks.can_all_have_audio_effect       actions: enable_if 25
asks   video_blocks.can_line_up_offsets             actions: enable_if 1
asks   video_blocks.get_seek_step_label             actions: value_getter 12
asks   video_blocks.has_offsets                     actions: enable_if 1
asks   video_blocks.has_videos                      actions: enable_if 1
asks   video_blocks.is_mouse_click_off              actions: check_if 1
asks   video_blocks.is_mouse_wheel_off              actions: check_if 1
asks   video_blocks.is_overlay_border               actions: check_if 1
asks   video_blocks.is_overlay_hide_on_timeout      actions: check_if 1
asks   video_blocks.is_overlay_off                  actions: check_if 1
asks   video_blocks.is_overlay_show                 actions: check_if 3
asks   video_blocks.is_pause_sync                   actions: check_if 1
asks   video_blocks.is_rate_sync                    actions: check_if 1
asks   video_blocks.is_seek_sync                    actions: check_if 3, enable_if 1
asks   video_blocks.is_view_sync                    actions: check_if 1
add_video_blocks                                    code: grid
forget_synced_view                                  code: snapshots
remove_video_blocks                                 code: grid
set_layout_drag                                     code: layout_drag
set_overlays_suppressed                             code: layout_edit
set_video_decoding_stopped                          code: window_state
video_count_batch                                   code: grid
```

## grid

`GridManager`

```text
does   grid.arrange_tiles            actions: func 1
does   grid.ask_fixed_size           actions: func 2
does   grid.ask_size                 actions: func 1
does   grid.fill_tile_space          actions: func 1
does   grid.fit_lines                actions: func 1
does   grid.fit_tile_to_video        actions: func 1
does   grid.fit_tiles_to_window      actions: func 1
does   grid.lock_tile                actions: func 1
does   grid.make_room                actions: func 1
does   grid.redo                     actions: func 1
does   grid.reset_cell_size          actions: func 1
does   grid.reset_lines              actions: func 1
does   grid.reset_sizes              actions: func 1
does   grid.set_crop                 actions: func 6
does   grid.set_mode                 actions: func 5
does   grid.set_template             actions: func 6
does   grid.set_tile_crop            actions: func 6
does   grid.set_tile_overlap         actions: func 3
does   grid.set_tile_pull            actions: func 3
does   grid.set_tile_resize          actions: func 2
does   grid.shuffle                  actions: func 1
does   grid.stack_tile               actions: func 2
does   grid.step_cell                actions: func 6
does   grid.toggle_fit               actions: func 1
does   grid.toggle_link              actions: func 1
does   grid.toggle_match_shapes      actions: func 1
does   grid.toggle_preallocate       actions: func 1
does   grid.toggle_reorder           actions: func 2
does   grid.toggle_tile_animate      actions: func 1
does   grid.toggle_tile_ask_arrange  actions: func 1
does   grid.toggle_tile_auto_lock    actions: func 1
does   grid.undo                     actions: func 1
does   grid.unlock_all_tiles         actions: func 1
asks   grid.are_lines_moved          actions: enable_if 1
asks   grid.are_tiles_stacked        actions: show_if 3
asks   grid.can_fill_tile_space      actions: enable_if 1
asks   grid.can_fit_lines            actions: enable_if 1
asks   grid.can_fit_tile_to_video    actions: enable_if 1
asks   grid.can_lock_tile            actions: enable_if 1
asks   grid.can_make_room            actions: enable_if 1
asks   grid.can_redo                 actions: enable_if 1
asks   grid.can_shape_cell           actions: show_if 4
asks   grid.can_size_cell            actions: show_if 3
asks   grid.can_stack_tile           actions: enable_if 2
asks   grid.can_step_cell            actions: enable_if 6
asks   grid.can_undo                 actions: enable_if 1
asks   grid.get_fixed_size           actions: value_getter 1
asks   grid.get_size                 actions: value_getter 1
asks   grid.has_locked_tiles         actions: enable_if 1
asks   grid.is_any_cell_sized        actions: enable_if 1
asks   grid.is_cell_sized            actions: enable_if 1
asks   grid.is_crop                  actions: check_if 6
asks   grid.is_fit                   actions: check_if 1
asks   grid.is_free                  actions: show_if 19, inline_if 1, toggle 1
asks   grid.is_link                  actions: check_if 1
asks   grid.is_match_shapes          actions: check_if 1
asks   grid.is_mode                  actions: check_if 6, show_if 36, inline_if 1, toggle 2
asks   grid.is_preallocate           actions: check_if 1
asks   grid.is_reorder               actions: check_if 2
asks   grid.is_size_auto             actions: enable_if 1
asks   grid.is_template              actions: check_if 6
asks   grid.is_tile_animate          actions: check_if 1
asks   grid.is_tile_ask_arrange      actions: check_if 1
asks   grid.is_tile_auto_lock        actions: check_if 1
asks   grid.is_tile_crop             actions: check_if 6
asks   grid.is_tile_locked           actions: check_if 1
asks   grid.is_tile_overlap          actions: check_if 3
asks   grid.is_tile_pull             actions: check_if 3
asks   grid.is_tile_resize           actions: check_if 2
add_video_after                      code: duplicate
add_videos_to_layout                 code: bookmarks, lists
apply_grid_config                    code: playlist
apply_grid_template                  code: grid_templates
are_tiles_stackable                  code: video_parameters
arrange_tiles                        code: tile_edit
begin_grid_change                    code: free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
bring_free_tile_to_front             code: free_tiles, tile_edit
can_place_grid_cell                  code: grid_edit
can_resize_fixed_grid                code: grid_edit
can_set_grid_cell_span               code: grid_edit
cancel_grid_change                   code: free_tiles, tile_edit
end_grid_change                      code: free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
fill_tile_space                      code: widgets/video_block_cell_size
fit_grid_lines                       code: grid_edit
fit_tile_to_video                    code: widgets/video_block_cell_size
fit_tiles_to_window                  code: tile_edit
free_page                            code: free_tiles, tile_edit
free_tile_landing                    code: free_tiles, tile_edit
get_cell_at                          code: drag_n_drop, menu
grid_area                            code: grid_edit, grid_lines
grid_cell_count                      code: single_mode
grid_cell_room                       code: grid_edit
grid_cell_span                       code: grid_edit
grid_drop_mode                       code: drag_n_drop
grid_free_capacity                   code: add_videos, closed_videos, duplicate
grid_lines                           code: grid_edit
grid_place_of                        code: closed_videos
grid_template_now                    code: grid_templates
is_grid_cell_shapable                code: grid_edit
is_grid_cell_steppable               code: widgets/video_block_cell_size
is_grid_fixed                        code: grid_edit, grid_templates, layout_edit
is_grid_free                         code: free_tiles, grid_edit, layout_edit, tile_edit
is_grid_lines_fittable               code: grid_edit
is_grid_lines_moved                  code: grid_edit
is_grid_mode_set_to                  code: free_tiles, grid_edit, tile_edit
is_grid_redoable                     code: grid_edit, tile_edit
is_grid_reorder                      code: tile_edit
is_grid_shaped_as                    code: grid_templates
is_grid_undoable                     code: grid_edit, tile_edit
is_tile_animate                      code: tile_edit
is_tile_auto_lock                    code: tile_edit
is_tile_fittable                     code: widgets/video_block_cell_size
is_tile_locked                       code: widgets/video_block_cell_size
is_tile_space_fillable               code: widgets/video_block_cell_size
is_tiles_stacked                     code: video_parameters
layout_drop                          code: add_videos, drag_n_drop, tile_edit
layout_order                         code: active_block, bookmarks, lists, locations, playlist, single_mode, snapshots, video_parameters
lock_free_tile                       code: tile_edit
lock_tile                            code: widgets/video_block_cell_size
make_grid_fixed                      code: grid_edit
movable_lines                        code: grid_lines
place_grid_cell                      code: grid_edit
put_back_videos                      code: closed_videos
reset_grid_lines                     code: grid_edit
resize_fixed_grid                    code: grid_edit
set_add_anchor                       code: menu
set_free_tiles                       code: free_tiles, tile_edit
set_grid_cell_span                   code: grid_edit
set_grid_editing                     code: grid_edit
set_grid_mode                        code: layout_edit, tile_edit
set_grid_weights                     code: grid_edit, grid_lines
set_tile_crop                        code: tile_edit
set_tile_overlap                     code: tile_edit
set_tile_pull                        code: tile_edit
set_tile_resize                      code: tile_edit
shuffle_layout                       code: playlist
stack_free_tile                      code: tile_edit
stack_free_tiles                     code: video_parameters
step_grid_cell                       code: widgets/video_block_cell_size
strip_held_video_at                  code: active_block
switch_is_grid_reorder               code: tile_edit
tile_crop                            code: tile_edit
tile_overlap                         code: free_tiles, tile_edit
tile_pull                            code: tile_edit
tile_resize                          code: tile_edit
toggle_tile_animate                  code: tile_edit
toggle_tile_auto_lock                code: tile_edit
```

## grid_templates

`GridTemplatesManager`

```text
does   grid_templates.delete          menus: grid_templates
does   grid_templates.delete_all      menus: grid_templates
does   grid_templates.save            actions: func 1
does   grid_templates.set_own         menus: grid_templates
asks   grid_templates.can_save        actions: enable_if 1
asks   grid_templates.is_custom_size  actions: check_if 1
asks   grid_templates.is_own          menus: grid_templates
menus  grid_templates.delete_menu     actions: menu_generator 1
menus  grid_templates.own_menu        actions: menu_generator 1
```

## grid_lines

`GridLinesManager`

```text
does   grid_lines.toggle_shown  actions: func 1
does   grid_lines.toggle_snap   actions: func 1
asks   grid_lines.is_shown      actions: check_if 1
asks   grid_lines.is_snap       actions: check_if 1, enable_if 7
is_grid_line_snap               code: free_tiles, grid_edit, tile_edit
toggle_grid_line_snap           code: grid_edit, tile_edit
```

## free_tiles

`FreeTilesManager`

```text
does   free_tiles.toggle_snap  actions: func 7
asks   free_tiles.is_snap      actions: check_if 7
is_tile_pressed                code: drag_n_drop
set_tile_snaps                 code: tile_edit
tile_drag_of                   code: tile_edit
tile_snaps                     code: tile_edit
```

## grid_edit

`GridEditManager`

```text
does   grid_edit.toggle      actions: func 1
asks   grid_edit.is_editing  actions: check_if 1
edit_grid_cells              code: layout_edit
is_editing_grid              code: layout_edit
pick_grid_cell_span          code: widgets/video_block_cell_size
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
does   playlist.close                   actions: func 1
does   playlist.open                    actions: func 1
does   playlist.save                    actions: func 1
does   playlist.save_as                 actions: func 1
does   playlist.settings                actions: func 1
does   playlist.toggle_shuffle_on_load  actions: func 1
asks   playlist.is_changed              actions: enable_if 2
asks   playlist.is_saved                actions: enable_if 1
asks   playlist.is_shuffle_on_load      actions: check_if 1
check_playlist_save                     code: window_state
force_close_playlist                    code: window_state
playlist_settings                       code: bookmarks, lists
remember_last_playlist                  code: window_state
saved_playlist_path                     code: media_session
```

## snapshots

`SnapshotsManager`

```text
does   snapshots.delete  actions: func 10
does   snapshots.load    actions: func 10
does   snapshots.save    actions: func 10
asks   snapshots.has     actions: show_if 20
```

## closed_videos

`ClosedVideosManager`

```text
does   closed_videos.reopen   actions: func 1 · menus: closed_videos
asks   closed_videos.has_any  actions: enable_if 2
menus  closed_videos.menu     actions: menu_generator 1
calls  has_any                grid_edit, tile_edit
calls  remember               grid, video_blocks
```

## bookmarks

`BookmarksManager`

```text
does   bookmarks.in_playlist    actions: func 1
does   bookmarks.toggle_shared  actions: func 1
asks   bookmarks.is_shared      actions: check_if 1
bookmarks_page                  code: playlist
bookmarks_to_save               code: playlist
confirm_bookmarks_shared        code: playlist
forget_bookmarks_of_cells_gone  code: playlist
is_bookmarks_shared             code: playlist
```

## lists

`ListsManager`

```text
does   lists.in_playlist      actions: func 1
does   lists.manage           actions: func 1
asks   lists.active_has_list  actions: show_if 14
asks   lists.any_has_list     actions: show_if 7
asks   lists.can_manage       actions: show_if 1
forget_left_lists             code: playlist
let_go_of_list_window         code: playlist
list_window_for               code: widgets/video_block_navigation
lists_page                    code: playlist
lists_to_save                 code: playlist
make_list_for                 code: video_parameters
```

## active_block

`ActiveBlockManager`

```text
does   active_block.do                           actions: func 226 · menus: active_block
does   active_block.next                         actions: func 1
does   active_block.previous                     actions: func 1
asks   active_block.ask                          actions: check_if 4, value_getter 6 · menus: active_block
asks   active_block.can_deinterlace              actions: enable_if 10
asks   active_block.can_have_audio_effect        actions: enable_if 24
asks   active_block.can_reach_bookmark           menus: active_block
asks   active_block.can_reach_chapter            menus: active_block
asks   active_block.can_read_subtitle_file       menus: active_block
asks   active_block.get_list_aspect_ratio_title  actions: value_getter 1
asks   active_block.get_list_crop_ratio_title    actions: value_getter 1
asks   active_block.has_audio                    actions: show_if 43 · menus: active_block
asks   active_block.has_bookmarks                actions: show_if 3 · menus: active_block
asks   active_block.has_chapters                 actions: show_if 4 · menus: active_block
asks   active_block.has_list_aspect_ratio        actions: show_if 1
asks   active_block.has_list_crop_ratio          actions: show_if 1
asks   active_block.has_param                    actions: check_if 119, show_if 2, toggle 2 · menus: active_block
asks   active_block.has_subtitles                actions: show_if 4
asks   active_block.has_video                    actions: show_if 90
asks   active_block.is_aspect_ratio_default      actions: check_if 1
asks   active_block.is_at_bookmark               menus: active_block
asks   active_block.is_audio_default             menus: active_block
asks   active_block.is_audio_device              menus: active_block
asks   active_block.is_audio_device_default      menus: active_block
asks   active_block.is_audio_device_missing      menus: active_block
asks   active_block.is_audio_disabled            menus: active_block
asks   active_block.is_audio_language            menus: active_block
asks   active_block.is_audio_preferred           menus: active_block
asks   active_block.is_audio_track               menus: active_block
asks   active_block.is_crop_custom               actions: check_if 1
asks   active_block.is_crop_listed               actions: check_if 1
asks   active_block.is_crop_off                  actions: check_if 1
asks   active_block.is_in_chapter                menus: active_block
asks   active_block.is_initialized               actions: show_if 3 · menus: active_block
asks   active_block.is_live                      actions: show_if 5
asks   active_block.is_local_file                actions: show_if 6 · menus: active_block
asks   active_block.is_multistream               actions: show_if 1 · menus: active_block
asks   active_block.is_navigable                 actions: show_if 6
asks   active_block.is_pausable                  actions: show_if 1
asks   active_block.is_picture                   actions: show_if 2
asks   active_block.is_playable                  actions: show_if 5
asks   active_block.is_playing_file              actions: show_if 4
asks   active_block.is_seekable                  actions: show_if 45
asks   active_block.is_still                     actions: show_if 8
asks   active_block.is_stoppable                 actions: show_if 1
asks   active_block.is_subtitle_default          menus: active_block
asks   active_block.is_subtitle_disabled         menus: active_block
asks   active_block.is_subtitle_preferred        menus: active_block
asks   active_block.is_subtitle_site             menus: active_block
asks   active_block.is_subtitle_track            menus: active_block
menus  active_block.audio_device_menu            actions: menu_generator 1
menus  active_block.audio_track_menu             actions: menu_generator 1
menus  active_block.bookmarks_menu               actions: menu_generator 1
menus  active_block.chapters_menu                actions: menu_generator 1
menus  active_block.stream_quality_menu          actions: menu_generator 1
menus  active_block.subtitle_track_menu          actions: menu_generator 1
menus  active_block.video_track_menu             actions: menu_generator 1
active                                           code: actions
get_video_block_under_mouse                      code: drag_n_drop, pan, zoom_select
update_active_under_mouse                        code: layout_drag, single_mode
```

## locations

`LocationsManager`

```text
does   locations.copy_active_file_name    actions: func 1
does   locations.copy_active_file_path    actions: func 1
does   locations.copy_active_url          actions: func 1
does   locations.copy_active_url_at_time  actions: func 1
does   locations.copy_all                 actions: func 1
does   locations.open_active_url          actions: func 1
does   locations.show_active_in_folder    actions: func 1
asks   locations.active_has_url_at_time   actions: show_if 1
asks   locations.active_is_file           actions: show_if 3
asks   locations.active_is_url            actions: show_if 1
asks   locations.active_is_web_url        actions: show_if 1
```

## delete_file

`DeleteFileManager`

```text
does   delete_file.delete_active      actions: func 1
asks   delete_file.can_delete_active  actions: show_if 1
```

## duplicate

`DuplicateManager`

```text
does   duplicate.duplicate_active      actions: func 1
asks   duplicate.can_duplicate_active  actions: show_if 1
```

## video_parameters

`VideoParametersManager`

```text
does   video_parameters.open                        actions: func 1
does   video_parameters.open_all                    actions: func 1
does   video_parameters.open_equalizer              actions: func 1
does   video_parameters.open_equalizer_all          actions: func 1
does   video_parameters.open_view                   actions: func 1
does   video_parameters.open_zoom                   actions: func 1
does   video_parameters.reset_all_pictures          actions: func 1
asks   video_parameters.active_has_changed_picture  actions: enable_if 1
asks   video_parameters.active_has_effect           actions: check_if 6
asks   video_parameters.any_has_changed_picture     actions: enable_if 1
asks   video_parameters.can_active_have_effect      actions: enable_if 6
open_video_parameters_for                           code: widgets/video_block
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
does   zoom_select.arm  actions: func 1
```

## single_mode

`SingleModeManager`

```text
does   single_mode.next                            actions: func 1
does   single_mode.previous                        actions: func 1
does   single_mode.set_crop                        actions: func 6
does   single_mode.set_strip                       actions: func 3
does   single_mode.set_strip_side                  actions: func 5
does   single_mode.show_big                        actions: func 1
does   single_mode.toggle                          actions: func 1
does   single_mode.toggle_pause_background_videos  actions: func 1
asks   single_mode.active_is_in_strip              actions: show_if 1
asks   single_mode.can_toggle                      actions: show_if 1
asks   single_mode.has_several_videos              actions: show_if 11
asks   single_mode.is_crop                         actions: check_if 6
asks   single_mode.is_on                           actions: enable_if 1, show_if 16, toggle 1
asks   single_mode.is_pause_background_videos      actions: check_if 1
asks   single_mode.is_strip                        actions: check_if 3, enable_if 5
asks   single_mode.is_strip_side                   actions: check_if 5
single_mode_video                                  code: single_mode
strip_videos                                       code: grid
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
does   add_videos.add_files           actions: func 1
does   add_videos.add_folder          actions: func 1
does   add_videos.add_from_clipboard  actions: func 1
does   add_videos.add_urls            actions: func 1
asks   add_videos.is_clipboard_full   actions: enable_if 1
add_media                             code: drag_n_drop, playlist, recent_list
read_for_cell                         code: widgets/video_block
```

## recent_list

`RecentListManager`

```text
does   recent_list.add_video        menus: recent_list
does   recent_list.clear_playlists  menus: recent_list
does   recent_list.clear_videos     menus: recent_list
does   recent_list.open_playlist    menus: recent_list
asks   recent_list.has_playlists    actions: enable_if 1
asks   recent_list.has_videos       actions: enable_if 1
asks   recent_list.is_enabled       actions: show_if 2
menus  recent_list.playlists_menu   actions: menu_generator 1
menus  recent_list.videos_menu      actions: menu_generator 1
add_recent_uris                     code: add_videos
add_recent_videos                   code: drag_n_drop
```

## dialogs

`DialogsManager`

```text
does   dialogs.about  actions: func 1
warning               code: widgets/video_block, widgets/video_block_audio, widgets/video_block_screenshot
```

## settings

`SettingsManager`

```text
does   settings.open  actions: func 1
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
