# Commands

What each manager gives `ctx.commands`, and what names it. Made by `just
wiring`: don't edit it by hand. A test fails while it is out of date.

A command with its manager's name is for actions (`params/actions/`) and
submenus (`params/menu.py`), counted by the role it has in them, and for the
menus a module makes as they are shown. Before it is its kind: `does` for
what is chosen, `asks` for a tick, a value or whether an item is there,
`menus` for what fills a menu. One without is for the video blocks and their
parts, through `ctx.commands`. After `calls` is what other managers call of the
manager itself, through `self._app`. One that nothing names is marked `-`.
A manager marked with a system is there only on it.

## video_driver

`VideoDriverManager`

```text
calls  video_driver  video_blocks
```

## window_state

`WindowStateManager`

```text
does   window_state.minimize                actions: func 1
does   window_state.quit                    actions: func 1
does   window_state.toggle_fullscreen       actions: func 1
does   window_state.toggle_pause_minimized  actions: func 1
asks   window_state.is_fullscreen           actions: check_if 1
asks   window_state.is_pause_minimized      actions: check_if 1
calls  activate_window                      add_videos, drag_n_drop, media_session, tray
calls  cmd_quit                             tray
calls  forget_minimize_pause                media_session
calls  is_window_away                       media_session, tray
calls  toggle_window                        tray
calls  window_state                         playlist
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
calls  add_videos                                   grid
calls  batch                                        grid
calls  cmd_set_layout_drag                          layout_drag
calls  forget_synced_view                           snapshots
calls  is_mouse_click_off                           actions
calls  is_mouse_wheel_off                           actions
calls  is_pause_sync                                video_parameters
calls  is_rate_sync                                 video_parameters
calls  is_view_sync                                 video_parameters
calls  remove_videos                                grid
calls  seek_sync_mode                               video_parameters
calls  set_overlays_suppressed                      layout_edit
calls  set_video_decoding_stopped                   window_state
```

## grid

`GridManager`

```text
does   grid.ask_fixed_size         actions: func 2
does   grid.ask_size               actions: func 1
does   grid.fit_lines              actions: func 1
does   grid.redo                   actions: func 1
does   grid.reset_cell_size        actions: func 1
does   grid.reset_lines            actions: func 1
does   grid.reset_sizes            actions: func 1
does   grid.set_crop               actions: func 6
does   grid.set_mode               actions: func 5
does   grid.set_template           actions: func 6
does   grid.set_tile_crop          actions: func 6
does   grid.set_tile_resize        actions: func 2
does   grid.shuffle                actions: func 1
does   grid.step_cell              actions: func 6
does   grid.toggle_fit             actions: func 1
does   grid.toggle_link            actions: func 1
does   grid.toggle_match_shapes    actions: func 1
does   grid.toggle_preallocate     actions: func 1
does   grid.toggle_reorder         actions: func 2
does   grid.undo                   actions: func 1
asks   grid.are_lines_moved        actions: enable_if 1
asks   grid.can_fit_lines          actions: enable_if 1
asks   grid.can_redo               actions: enable_if 1
asks   grid.can_shape_cell         actions: show_if 4
asks   grid.can_size_cell          actions: show_if 3
asks   grid.can_step_cell          actions: enable_if 6
asks   grid.can_undo               actions: enable_if 1
asks   grid.get_fixed_size         actions: value_getter 1
asks   grid.get_size               actions: value_getter 1
asks   grid.is_any_cell_sized      actions: enable_if 1
asks   grid.is_cell_sized          actions: enable_if 1
asks   grid.is_crop                actions: check_if 6
asks   grid.is_fit                 actions: check_if 1
asks   grid.is_free                actions: show_if 19, inline_if 1, toggle 1
asks   grid.is_link                actions: check_if 1
asks   grid.is_match_shapes        actions: check_if 1
asks   grid.is_mode                actions: check_if 6, show_if 36, inline_if 1, toggle 2
asks   grid.is_preallocate         actions: check_if 1
asks   grid.is_reorder             actions: check_if 2
asks   grid.is_size_auto           actions: enable_if 1
asks   grid.is_template            actions: check_if 6
asks   grid.is_tile_crop           actions: check_if 6
asks   grid.is_tile_resize         actions: check_if 2
is_grid_cell_steppable             code: widgets/video_block_cell_size
step_grid_cell                     code: widgets/video_block_cell_size
calls  add_video_after             duplicate
calls  add_videos_to_layout        bookmarks, lists
calls  apply_grid_config           playlist, settings
calls  area_size                   tiles
calls  arrange_tiles               tiles
calls  ask_to_arrange              tiles
calls  begin_grid_change           free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
calls  can_place_grid_cell         grid_edit
calls  can_redo                    grid_edit, tile_edit
calls  can_resize_fixed_grid       grid_edit
calls  can_set_grid_cell_span      grid_edit
calls  can_undo                    grid_edit, tile_edit
calls  cancel_grid_change          free_tiles, tile_edit
calls  cell_count                  single_mode
calls  cmd_apply_grid_template     grid_templates
calls  cmd_fit_grid_lines          grid_edit
calls  cmd_layout_drop             add_videos, drag_n_drop, tile_edit
calls  cmd_place_grid_cell         grid_edit
calls  cmd_reset_grid_lines        grid_edit
calls  cmd_resize_fixed_grid       grid_edit
calls  cmd_set_grid_cell_span      grid_edit
calls  cmd_set_grid_mode           layout_edit, tile_edit
calls  cmd_set_tile_crop           tile_edit
calls  cmd_set_tile_resize         tile_edit
calls  cmd_shuffle_layout          playlist
calls  cmd_switch_is_grid_reorder  tile_edit
calls  end_grid_change             free_tiles, grid_edit, grid_lines, layout_drag, tile_edit
calls  free_capacity               add_videos, closed_videos, duplicate
calls  free_page                   free_tiles, tile_edit
calls  free_tile_landing           free_tiles, tile_edit
calls  get_cell_at                 drag_n_drop, menu
calls  grid_area                   grid_edit, grid_lines
calls  grid_cell_room              grid_edit
calls  grid_cell_span              grid_edit
calls  grid_drop_mode              drag_n_drop
calls  grid_lines                  grid_edit
calls  grid_state                  grid_edit, playlist, settings, snapshots
calls  grid_template_now           grid_templates
calls  is_fixed                    grid_edit, grid_templates, layout_edit
calls  is_free                     free_tiles, grid_edit, layout_edit, tile_edit, tiles
calls  is_grid_cell_shapable       grid_edit
calls  is_grid_lines_fittable      grid_edit
calls  is_grid_lines_moved         grid_edit
calls  is_grid_shaped_as           grid_templates
calls  is_mode                     free_tiles, grid_edit, tile_edit, tiles
calls  is_reordered                tile_edit
calls  is_shape_known              tiles
calls  lay_out_again               tiles
calls  layout_changed              tiles
calls  layout_order                active_block, bookmarks, lists, locations, playlist, single_mode, snapshots, video_parameters
calls  make_grid_fixed             grid_edit
calls  movable_lines               grid_lines
calls  place_of                    closed_videos
calls  put_back_videos             closed_videos
calls  set_add_anchor              menu
calls  set_free_tiles              free_tiles, tile_edit
calls  set_grid_editing            grid_edit
calls  set_grid_weights            grid_edit, grid_lines
calls  shape_of                    tiles
calls  strip_held_video_at         active_block
calls  tile_crop                   tile_edit
calls  tile_resize                 tile_edit
calls  tiles                       tiles
calls  tiles_placed                tiles
calls  undoable                    tiles
```

## tiles

`TilesManager`

```text
does   tiles.arrange             actions: func 1
does   tiles.fill_space          actions: func 1
does   tiles.fit_to_video        actions: func 1
does   tiles.fit_to_window       actions: func 1
does   tiles.make_room           actions: func 1
does   tiles.set_overlap         actions: func 3
does   tiles.set_pull            actions: func 3
does   tiles.stack               actions: func 2
does   tiles.toggle_animated     actions: func 1
does   tiles.toggle_ask_arrange  actions: func 1
does   tiles.toggle_auto_lock    actions: func 1
does   tiles.toggle_lock         actions: func 1
does   tiles.unlock_all          actions: func 1
asks   tiles.are_stacked         actions: show_if 3
asks   tiles.can_fill_space      actions: enable_if 1
asks   tiles.can_fit_to_video    actions: enable_if 1
asks   tiles.can_lock            actions: enable_if 1
asks   tiles.can_make_room       actions: enable_if 1
asks   tiles.can_stack           actions: enable_if 2
asks   tiles.has_locked          actions: enable_if 1
asks   tiles.is_animated         actions: check_if 1
asks   tiles.is_ask_arrange      actions: check_if 1
asks   tiles.is_auto_lock        actions: check_if 1
asks   tiles.is_locked           actions: check_if 1
asks   tiles.is_overlap          actions: check_if 3
asks   tiles.is_pull             actions: check_if 3
fill_tile_space                  code: widgets/video_block_cell_size
fit_tile_to_video                code: widgets/video_block_cell_size
is_tile_fittable                 code: widgets/video_block_cell_size
is_tile_locked                   code: widgets/video_block_cell_size
is_tile_space_fillable           code: widgets/video_block_cell_size
lock_tile                        code: widgets/video_block_cell_size
calls  are_stacked               video_parameters
calls  arrange                   tile_edit
calls  bring_to_front            free_tiles, tile_edit
calls  can_stack_any             video_parameters
calls  fit_to_window             tile_edit
calls  is_animated               tile_edit
calls  is_auto_lock              tile_edit
calls  overlap                   free_tiles, tile_edit
calls  pull                      tile_edit
calls  set_locked                tile_edit
calls  set_overlap               tile_edit
calls  set_pull                  tile_edit
calls  stack                     tile_edit
calls  stack_all                 video_parameters
calls  toggle_animated           tile_edit
calls  toggle_auto_lock          tile_edit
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
calls  is_snapping              free_tiles, grid_edit, tile_edit
calls  toggle_snapping          grid_edit, tile_edit
```

## free_tiles

`FreeTilesManager`

```text
does   free_tiles.toggle_snap  actions: func 7
asks   free_tiles.is_snap      actions: check_if 7
calls  is_tile_pressed         drag_n_drop
calls  set_tile_snaps          tile_edit
calls  tile_drag_of            tile_edit
calls  tile_snaps              tile_edit
```

## grid_edit

`GridEditManager`

```text
does   grid_edit.toggle      actions: func 1
asks   grid_edit.is_editing  actions: check_if 1
pick_grid_cell_span          code: widgets/video_block_cell_size
calls  cmd_edit_grid_cells   layout_edit
calls  is_editing_grid       layout_edit
```

## tile_edit

`TileEditManager`

```text
calls  cmd_edit_free_tiles  grid_edit, layout_edit
calls  is_editing           grid_edit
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
calls  check_playlist_save              window_state
calls  cmd_force_close_playlist         window_state
calls  cmd_playlist_settings            bookmarks, lists
calls  is_shuffle_on_load               grid
calls  remember_last_playlist           window_state
calls  saved_playlist_path              media_session
```

## snapshots

`SnapshotsManager`

```text
does   snapshots.delete  actions: func 10
does   snapshots.load    actions: func 10
does   snapshots.save    actions: func 10
asks   snapshots.has     actions: show_if 20
calls  snapshots         playlist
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
does   bookmarks.in_playlist           actions: func 1
does   bookmarks.toggle_shared         actions: func 1
asks   bookmarks.is_shared             actions: check_if 1
calls  bookmarks_page                  playlist
calls  bookmarks_to_save               playlist
calls  confirm_bookmarks_shared        playlist, settings
calls  forget_bookmarks_of_cells_gone  playlist
calls  is_shared                       playlist
```

## lists

`ListsManager`

```text
does   lists.in_playlist      actions: func 1
does   lists.manage           actions: func 1
asks   lists.active_has_list  actions: show_if 14
asks   lists.any_has_list     actions: show_if 7
asks   lists.can_manage       actions: show_if 1
list_window_for               code: widgets/video_block_navigation
calls  forget_left_lists      playlist
calls  is_list_window_edited  gpu_reset
calls  let_go_of_list_window  playlist
calls  lists_page             playlist
calls  lists_to_save          playlist
calls  make_list_for          video_parameters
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
calls  block                                     actions, delete_file, drag_n_drop, duplicate, grid, lists, locations, menu, single_mode, tiles, video_blocks, video_parameters, zoom_select
calls  cmd_active                                actions
calls  get_video_block_under_mouse               drag_n_drop, pan, zoom_select
calls  update_active_under_mouse                 layout_drag, single_mode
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
calls  forget_press            layout_drag
calls  handle_fake_drag_click  actions
```

## pan

`PanManager`

```text
calls  is_pan_press  drag_n_drop, free_tiles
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
calls  is_on                                       active_block, drag_n_drop, free_tiles, grid, grid_edit, grid_lines, layout_edit, tile_edit, tiles, video_blocks
calls  is_pause_background_videos                  video_blocks
calls  strip_videos                                grid
calls  video_shown_alone                           active_block, media_session, playlist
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
read_for_cell                         code: widgets/video_block
calls  add_media                      drag_n_drop, playlist, plugins/copied_links/manager, recent_list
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
calls  add_recent_uris              add_videos
calls  add_recent_videos            drag_n_drop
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

## copied_links

`CopiedLinksManager (plugin)`

```text
does   copied_links.toggle_watching  actions: func 1 · menus: plugins/copied_links/manager
asks   copied_links.is_watching      actions: check_if 1 · menus: plugins/copied_links/manager
```

## actions

`ActionsManager`

```text
calls  by_id  layout_edit, menu, video_parameters
```

## menu

`MenuManager`

```text
calls  fill_menu  video_parameters
```

## tray

`TrayManager`

```text
calls  is_shown   window_state
calls  show_note  window_state
```
