from collections.abc import Callable, Iterator, Sequence
from functools import partial
from types import MappingProxyType
from typing import Any

from gridplayer.params.action_ids import ratio_id, template_id
from gridplayer.params.actions import ACTIONS
from gridplayer.params.actions.audio import EQUALIZER_ITEMS, LEVELLING_ITEMS
from gridplayer.params.actions.playback import PICTURE_TIME_ITEMS, PLAY_TIME_ITEMS
from gridplayer.params.static import (
    ASPECT_RATIO_PRESETS,
    CROP_RATIO_PRESETS,
    GRID_CROPS,
    GRID_TEMPLATES,
    SINGLE_MODE_CROPS,
    TILE_CROPS,
    VOLUME_MAXIMUMS,
    GridMode,
    SeekSyncMode,
    TileOverlap,
    TilePull,
    TileResize,
)
from gridplayer.utils import later
from gridplayer.utils.command_helpers import NOT

SUBMENUS: MappingProxyType[str, dict[str, Any]] = MappingProxyType(
    {
        "Jump (to)": {
            "title": later.translate("Actions", "Jump (to)"),
            "icon": "jump-to",
        },
        "Chapters": {
            "title": later.translate("Actions", "Chapters"),
            "icon": "chapters",
        },
        "Bookmarks": {
            "title": later.translate("Actions", "Bookmarks"),
            "icon": "bookmarks",
        },
        "Loop": {"title": later.translate("Actions", "Loop"), "icon": "loop"},
        "Random Loop": {
            "title": later.translate("Actions", "Random Loop"),
            "icon": "loop-random",
        },
        "When Finished": {
            "title": later.translate("Actions", "When Finished"),
            "icon": "playback-finish",
        },
        "Play Each Video For": {
            "title": later.translate("Play Time", "Play Each Video For"),
            "icon": "play-time",
        },
        "Show Pictures For": {
            "title": later.translate("Show Pictures For", "Show Pictures For"),
            "icon": "picture-time",
        },
        "At the End of the List": {
            "title": later.translate("Lists", "At the End of the List"),
            "icon": "list-end",
        },
        "When Video Fails": {
            "title": later.translate("When Video Fails", "When Video Fails"),
            "icon": "error",
        },
        "Include Subfolders": {
            "title": later.translate("Folder Navigation", "Include Subfolders"),
            "icon": "folder-tree",
        },
        "Play From Folder": {
            "title": later.translate("Play From Folder", "Play From Folder"),
            "icon": "folder-kinds",
        },
        "Speed": {"title": later.translate("Actions", "Speed"), "icon": "speed"},
        "Zoom": {"title": later.translate("Actions", "Zoom"), "icon": "zoom"},
        "Zoom to Cursor": {"title": later.translate("Zoom", "Zoom to Cursor")},
        "Picture Scaling": {
            "title": later.translate("Picture Scaling", "Picture Scaling"),
            "icon": "picture-scaling",
        },
        "View Mode": {
            "title": later.translate("Actions", "View Mode"),
            "icon": "view-mode",
        },
        "Aspect Ratio": {
            "title": later.translate("Actions", "Aspect Ratio"),
            "icon": "aspect-ratio",
        },
        "Crop": {"title": later.translate("Actions", "Crop"), "icon": "crop"},
        "Position": {"title": later.translate("Actions", "Position"), "icon": "anchor"},
        "Move Past Edges": {"title": later.translate("Actions", "Move Past Edges")},
        "Transform": {
            "title": later.translate("Actions", "Transform"),
            "icon": "rotate",
        },
        "Picture": {
            #: submenu: the video's brightness, contrast and the rest
            "title": later.translate("Actions", "Picture"),
            "icon": "params-picture",
        },
        "Deinterlace": {
            "title": later.translate("Actions", "Deinterlace"),
            "icon": "deinterlace",
        },
        "[ALL]": {"title": later.translate("Actions", "[ALL]"), "icon": "all"},
        "Grid": {"title": later.translate("Actions", "Grid"), "icon": "grid"},
        "Allow Cropping": {
            "title": later.translate("Allow Cropping", "Allow Cropping"),
            "icon": "crop",
        },
        "Overlay": {
            "title": later.translate("Playlist Settings", "Overlay"),
            "icon": "empty",
        },
        "Strip Mode": {
            "title": later.translate("Playlist Settings", "Strip Mode"),
            "icon": "single-mode-strip",
        },
        "Allow Cropping When Big": {
            "title": later.translate("Playlist Settings", "Crop Limit"),
            "icon": "crop",
        },
        # Free Tiles' Arrange Tiles and how it arranges them; in Mosaic, how
        # it does, put in the menu itself
        "Arrange": {
            "title": later.translate("Actions", "Arrange"),
            "icon": "grid-arrange-tiles",
            "inline_if": ("grid.is_mode", GridMode.MOSAIC),
        },
        "Tile Crop Limit": {
            "title": later.translate("Tile Crop", "Crop Limit"),
            "icon": "crop",
        },
        "Pull to Edge": {
            "title": later.translate("Pull to Edge", "Pull to Edge"),
            "icon": "grid-pull-to-edge",
        },
        "Tile Overlap": {
            "title": later.translate("Tile Overlap", "Tile Overlap"),
            "icon": "grid-tile-overlap",
        },
        "On Window Resize": {
            "title": later.translate("On Window Resize", "On Window Resize"),
            "icon": "grid-window-resize",
        },
        # Snap Tiles and what they snap to; in the other grids, Snap Lines
        # alone, put in the menu itself
        "Snap": {
            "title": later.translate("Actions", "Snap"),
            "icon": "snap",
            "inline_if": NOT("grid.is_free"),
        },
        "Recently Closed": {
            "title": later.translate("Actions", "Recently Closed"),
            "icon": "reopen-closed",
            # grayed out with nothing closed
            "enable_if": "closed_videos.has_any",
        },
        # a Fixed Grid of any size, or of a template; ticked as the grid
        # mode it is, with the others
        "Fixed Grid": {
            "title": later.translate("Grid Mode", "Fixed Grid"),
            "icon": "grid",
            "check_if": ("grid.is_mode", GridMode.FIXED),
            "is_choice": True,
        },
        "Cell Size": {
            "title": later.translate("Actions", "Cell Size"),
            "icon": "grid-cell-size",
        },
        "Sync": {"title": later.translate("Actions", "Sync"), "icon": "sync"},
        "Seek Sync": {"title": later.translate("Actions", "Seek"), "icon": "seek-sync"},
        "Sync Others": {
            "title": later.translate("Actions", "Sync Others"),
            "icon": "sync-others",
        },
        "Offset": {
            "title": later.translate("Actions", "Sync Offset"),
            "icon": "sync-offset",
            # grayed out unless seeks are synced by the time: of no use then
            "enable_if": ("video_blocks.is_seek_sync", SeekSyncMode.TIMECODE),
        },
        "Percent": {
            "title": later.translate("Actions", "Percent"),
            "icon": "seek-sync-percent",
        },
        "Playlist Settings": {
            "title": later.translate("Actions", "Playlist Settings"),
            "icon": "playlist-settings",
        },
        "Snapshots": {
            "title": later.translate("Actions", "Snapshots"),
            "icon": "snapshots",
        },
        "Save Snapshot": {"title": later.translate("Actions", "Save Snapshot")},
        "Delete Snapshot": {"title": later.translate("Actions", "Delete Snapshot")},
        "Tracks": {"title": later.translate("Actions", "Tracks"), "icon": "track"},
        "Audio Mode": {
            "title": later.translate("Actions", "Audio Mode"),
            "icon": "stereo-mode",
        },
        "Audio Delay": {
            "title": later.translate("Actions", "Audio Delay"),
            "icon": "delay",
        },
        "Maximum Volume": {
            "title": later.translate("Actions", "Maximum Volume"),
            "icon": "volume-max",
        },
        "Even Out Volume": {
            "title": later.translate("Actions", "Even Out Volume"),
            "icon": "even-out-volume",
        },
        "Night Mode": {
            "title": later.translate("Actions", "Night Mode"),
            "icon": "night-mode",
        },
        "Equalizer": {
            "title": later.translate("Actions", "Equalizer"),
            "icon": "equalizer",
        },
        "Subtitles": {
            "title": later.translate("Actions", "Subtitles"),
            "icon": "subtitles",
        },
        "Subtitle Delay": {
            "title": later.translate("Actions", "Subtitle Delay"),
            "icon": "delay",
        },
        "Add": {"title": later.translate("Actions", "Add"), "icon": "add"},
        "On Network Error": {
            "title": later.translate("Actions", "On Network Error"),
            "icon": "network-error",
        },
        "Playback": {
            "title": later.translate("Actions", "Playback"),
            "icon": "playback",
        },
        "Audio": {"title": later.translate("Actions", "Audio"), "icon": "audio"},
        "Video": {"title": later.translate("Actions", "Video"), "icon": "video"},
        "File": {"title": later.translate("Actions", "File"), "icon": "file"},
        "URL": {"title": later.translate("Actions", "URL"), "icon": "add-url"},
    }
)

SECTIONS = MappingProxyType(
    {
        "video_active": [
            "playback.play_pause",
            "playback.stop",
            "---",
            (
                "Cell Size",
                "grid.cell.bigger",
                "grid.cell.smaller",
                "grid.reset_cell_size",
                "---",
                "grid.cell.wider",
                "grid.cell.narrower",
                "grid.cell.taller",
                "grid.cell.shorter",
            ),
            "tiles.fill_space",
            "tiles.fit_to_video",
            "tiles.bring_to_front",
            "tiles.send_to_back",
            "tiles.make_room",
            "tiles.lock",
            "single_mode.show_big",
            "single_mode.toggle",
            (
                "Strip Mode",
                "single_mode.strip.off",
                "single_mode.strip.swap",
                "single_mode.strip.fixed",
                "---",
                "single_mode.strip_side.auto",
                "single_mode.strip_side.right",
                "single_mode.strip_side.left",
                "single_mode.strip_side.bottom",
                "single_mode.strip_side.top",
            ),
            (
                "Allow Cropping When Big",
                *(f"single_mode.crop.{crop}" for crop in SINGLE_MODE_CROPS),
            ),
            "single_mode.previous_video",
            "single_mode.next_video",
            "---",
            (
                "Audio",
                "audio.track",
                (
                    "Audio Delay",
                    "audio.delay.set",
                    "---",
                    "audio.delay.later",
                    "audio.delay.earlier",
                    "audio.delay.reset",
                ),
                (
                    "Audio Mode",
                    "audio.mode.original",
                    "audio.mode.stereo",
                    "audio.mode.reverse_stereo",
                    "audio.mode.left",
                    "audio.mode.right",
                    "audio.mode.dolby_surround",
                    "audio.mode.headphones",
                    "audio.mode.mono",
                ),
                "audio.device",
                "---",
                "audio.volume.up",
                "audio.volume.down",
                "audio.mute_unmute",
                (
                    "Maximum Volume",
                    *(f"audio.max_volume.{percent}" for percent in VOLUME_MAXIMUMS),
                ),
                "---",
                ("Even Out Volume", *(name for name, _ in LEVELLING_ITEMS)),
                "audio.night_mode",
                (
                    "Equalizer",
                    *(name for name, _ in EQUALIZER_ITEMS),
                    "---",
                    "audio.equalizer.custom",
                ),
            ),
            (
                "Video",
                "video.track",
                (
                    "Zoom",
                    "view.zoom.in",
                    "view.zoom.out",
                    "view.zoom.to_selection",
                    "view.zoom.reset",
                    "---",
                    "view.zoom.to_cursor",
                    (
                        "Picture Scaling",
                        "view.scaling.smooth",
                        "view.scaling.pixelated",
                    ),
                ),
                (
                    "View Mode",
                    "view.mode.fill",
                    "view.mode.fit",
                    "view.mode.stretch",
                ),
                (
                    "Aspect Ratio",
                    "view.aspect_ratio.from_list",
                    "view.aspect_ratio.default",
                    *(
                        f"view.aspect_ratio.{ratio_id(ratio)}"
                        for ratio in ASPECT_RATIO_PRESETS
                    ),
                ),
                (
                    "Crop",
                    "crop.from_list",
                    "crop.reset",
                    *(f"crop.ratio.{ratio_id(ratio)}" for ratio in CROP_RATIO_PRESETS),
                    "crop.set",
                    "---",
                    "crop.left.more",
                    "crop.left.less",
                    "crop.top.more",
                    "crop.top.less",
                    "crop.right.more",
                    "crop.right.less",
                    "crop.bottom.more",
                    "crop.bottom.less",
                ),
                (
                    "Position",
                    "view.align.center",
                    "view.align.top",
                    "view.align.bottom",
                    "view.align.left",
                    "view.align.right",
                    "view.align.top_left",
                    "view.align.top_right",
                    "view.align.bottom_left",
                    "view.align.bottom_right",
                    "---",
                    "view.move.left",
                    "view.move.right",
                    "view.move.up",
                    "view.move.down",
                    "view.move_past_edges",
                    "---",
                    "view.position.set",
                    "view.position.reset",
                ),
                (
                    "Transform",
                    "picture.transform.rotate_90",
                    "picture.transform.rotate_180",
                    "picture.transform.rotate_270",
                    "picture.transform.flip_horizontally",
                    "picture.transform.flip_vertically",
                    "picture.transform.transpose",
                    "picture.transform.anti_transpose",
                    "picture.transform.none",
                ),
                (
                    "Picture",
                    "picture.brightness.up",
                    "picture.brightness.down",
                    "picture.contrast.up",
                    "picture.contrast.down",
                    "---",
                    "picture.effect.invert",
                    "picture.effect.grayscale",
                    "picture.effect.sepia",
                    "picture.effect.posterize",
                    "picture.effect.sharpen",
                    "picture.effect.grain",
                    "---",
                    "picture.reset",
                ),
                (
                    "Deinterlace",
                    "picture.deinterlace.auto",
                    "picture.deinterlace.on",
                    "picture.deinterlace.off",
                    "---",
                    "picture.deinterlace_mode.auto",
                    "picture.deinterlace_mode.discard",
                    "picture.deinterlace_mode.blend",
                    "picture.deinterlace_mode.mean",
                    "picture.deinterlace_mode.bob",
                    "picture.deinterlace_mode.linear",
                    "picture.deinterlace_mode.x",
                    "picture.deinterlace_mode.yadif",
                    "picture.deinterlace_mode.yadif_2x",
                    "picture.deinterlace_mode.phosphor",
                    "picture.deinterlace_mode.ivtc",
                ),
                "---",
                "video.screenshot",
            ),
            (
                "Subtitles",
                "subtitles.track",
                (
                    "Subtitle Delay",
                    "subtitles.delay.set",
                    "---",
                    "subtitles.delay.later",
                    "subtitles.delay.earlier",
                    "subtitles.delay.reset",
                ),
            ),
            (
                "Playback",
                "navigation.previous_file",
                "navigation.next_file",
                "navigation.random_file",
                "navigation.include_subfolders",
                (
                    "Play From Folder",
                    "navigation.folder_files.same_kind",
                    "---",
                    "navigation.folder_files.videos",
                    "navigation.folder_files.music",
                    "navigation.folder_files.pictures",
                    "---",
                    "navigation.folder_files.everything",
                ),
                "---",
                "lists.manage",
                (
                    "At the End of the List",
                    "lists.at_end.start_over",
                    "lists.at_end.pause",
                    "lists.at_end.stop",
                    "lists.at_end.close",
                ),
                (
                    "When Video Fails",
                    "lists.when_video_fails.show_error",
                    "lists.when_video_fails.play_next",
                    "---",
                    "lists.when_video_fails.wait",
                ),
                "lists.leave",
                "---",
                (
                    "Jump (to)",
                    (
                        "Percent",
                        "seek.to_percent.0",
                        "seek.to_percent.10",
                        "seek.to_percent.20",
                        "seek.to_percent.30",
                        "seek.to_percent.40",
                        "seek.to_percent.50",
                        "seek.to_percent.60",
                        "seek.to_percent.70",
                        "seek.to_percent.80",
                        "seek.to_percent.90",
                    ),
                    "seek.to_timecode",
                    "seek.random",
                    "---",
                    "seek.next_frame",
                    "seek.previous_frame",
                    "---",
                    "seek.forward_percent.1",
                    "seek.forward_percent.5",
                    "seek.forward_percent.10",
                    "seek.back_percent.1",
                    "seek.back_percent.5",
                    "seek.back_percent.10",
                    "---",
                    "seek.forward.short",
                    "seek.forward.medium",
                    "seek.forward.long",
                    "seek.back.short",
                    "seek.back.medium",
                    "seek.back.long",
                ),
                (
                    "Chapters",
                    "seek.previous_chapter",
                    "seek.next_chapter",
                    "---",
                    "seek.chapter_list",
                ),
                (
                    "Bookmarks",
                    "bookmarks.add",
                    "bookmarks.previous",
                    "bookmarks.next",
                    "bookmarks.manage",
                    "---",
                    "bookmarks.list",
                ),
                (
                    "Loop",
                    "loop.random",
                    "---",
                    "loop.set_start",
                    "loop.set_end",
                    "loop.chapter",
                    "loop.reset",
                ),
                (
                    "When Finished",
                    "playback.when_finished.loop_file",
                    "---",
                    "playback.when_finished.next_file",
                    "playback.when_finished.previous_file",
                    "playback.when_finished.random_file",
                    "---",
                    "playback.when_finished.pause",
                    "playback.when_finished.stop",
                    "playback.when_finished.close",
                ),
                (
                    "Play Each Video For",
                    *(name for name, _ in PLAY_TIME_ITEMS),
                    "---",
                    "playback.play_time.other",
                ),
                (
                    "Show Pictures For",
                    *(name for name, _ in PICTURE_TIME_ITEMS),
                    "---",
                    "playback.picture_time.other",
                ),
                (
                    "Speed",
                    "playback.speed.up",
                    "playback.speed.down",
                    "playback.speed.reset",
                ),
                (
                    "Offset",
                    "sync.offset.set",
                    "---",
                    "sync.offset.forward.1_frame",
                    "sync.offset.back.1_frame",
                    "sync.offset.forward.100_ms",
                    "sync.offset.back.100_ms",
                    "sync.offset.forward.1_s",
                    "sync.offset.back.1_s",
                    "---",
                    "sync.offset.reset",
                ),
            ),
            (
                "Sync Others",
                "sync.seek_others.percent",
                "sync.seek_others.timecode",
                "---",
                "sync.view_others",
            ),
            "stream.quality",
            (
                "File",
                "video.copy_file_name",
                "video.copy_file_path",
                "---",
                "video.show_in_folder",
                "---",
                "video.delete_file",
            ),
            (
                "URL",
                "video.copy_url",
                "video.copy_url_at_current_time",
                "---",
                "video.open_in_browser",
            ),
            "video.rename",
            "video.duplicate",
            "video.reload",
            "stream.auto_reload",
            (
                "On Network Error",
                "stream.on_network_error.show_error",
                "stream.on_network_error.retry_times",
                "stream.on_network_error.retry_forever",
                "---",
                "stream.on_network_error.attempts",
            ),
            "picture.parameters",
            "video.close",
        ],
        "video_all": [
            (
                "[ALL]",
                "playback.play_pause.all",
                "playback.play.all",
                "playback.pause.all",
                "playback.stop.all",
                "---",
                (
                    "Audio",
                    (
                        "Audio Mode",
                        "audio.mode.original.all",
                        "audio.mode.stereo.all",
                        "audio.mode.reverse_stereo.all",
                        "audio.mode.left.all",
                        "audio.mode.right.all",
                        "audio.mode.dolby_surround.all",
                        "audio.mode.headphones.all",
                        "audio.mode.mono.all",
                    ),
                    (
                        "Audio Delay",
                        "audio.delay.set.all",
                        "---",
                        "audio.delay.later.all",
                        "audio.delay.earlier.all",
                        "audio.delay.reset.all",
                    ),
                    "---",
                    "audio.volume.up.all",
                    "audio.volume.down.all",
                    "audio.mute.all",
                    "audio.unmute.all",
                    (
                        "Maximum Volume",
                        *(
                            f"audio.max_volume.{percent}.all"
                            for percent in VOLUME_MAXIMUMS
                        ),
                    ),
                    "---",
                    (
                        "Even Out Volume",
                        *(f"{name}.all" for name, _ in LEVELLING_ITEMS),
                    ),
                    (
                        "Night Mode",
                        "audio.night_mode.on.all",
                        "audio.night_mode.off.all",
                    ),
                    (
                        "Equalizer",
                        *(f"{name}.all" for name, _ in EQUALIZER_ITEMS),
                        "---",
                        "audio.equalizer.custom.all",
                    ),
                ),
                (
                    "Video",
                    (
                        "Zoom",
                        "view.zoom.in.all",
                        "view.zoom.out.all",
                        "view.zoom.reset.all",
                        "---",
                        (
                            "Zoom to Cursor",
                            "view.zoom.to_cursor.on.all",
                            "view.zoom.to_cursor.off.all",
                        ),
                        (
                            "Picture Scaling",
                            "view.scaling.smooth.all",
                            "view.scaling.pixelated.all",
                        ),
                    ),
                    (
                        "View Mode",
                        "view.mode.fill.all",
                        "view.mode.fit.all",
                        "view.mode.stretch.all",
                    ),
                    (
                        "Aspect Ratio",
                        "view.aspect_ratio.default.all",
                        *(
                            f"view.aspect_ratio.{ratio_id(ratio)}.all"
                            for ratio in ASPECT_RATIO_PRESETS
                        ),
                    ),
                    (
                        "Crop",
                        "crop.reset.all",
                        *(
                            f"crop.ratio.{ratio_id(ratio)}.all"
                            for ratio in CROP_RATIO_PRESETS
                        ),
                        "---",
                        "crop.left.more.all",
                        "crop.left.less.all",
                        "crop.top.more.all",
                        "crop.top.less.all",
                        "crop.right.more.all",
                        "crop.right.less.all",
                        "crop.bottom.more.all",
                        "crop.bottom.less.all",
                    ),
                    (
                        "Position",
                        "view.align.center.all",
                        "view.align.top.all",
                        "view.align.bottom.all",
                        "view.align.left.all",
                        "view.align.right.all",
                        "view.align.top_left.all",
                        "view.align.top_right.all",
                        "view.align.bottom_left.all",
                        "view.align.bottom_right.all",
                        "---",
                        "view.move.left.all",
                        "view.move.right.all",
                        "view.move.up.all",
                        "view.move.down.all",
                        (
                            "Move Past Edges",
                            "view.move_past_edges.on.all",
                            "view.move_past_edges.off.all",
                        ),
                        "---",
                        "view.position.reset.all",
                    ),
                    (
                        "Transform",
                        "picture.transform.rotate_90.all",
                        "picture.transform.rotate_180.all",
                        "picture.transform.rotate_270.all",
                        "picture.transform.flip_horizontally.all",
                        "picture.transform.flip_vertically.all",
                        "picture.transform.transpose.all",
                        "picture.transform.anti_transpose.all",
                        "picture.transform.none.all",
                    ),
                    "picture.reset.all",
                    "---",
                    "video.screenshot.all",
                ),
                (
                    "Subtitles",
                    (
                        "Subtitle Delay",
                        "subtitles.delay.set.all",
                        "---",
                        "subtitles.delay.later.all",
                        "subtitles.delay.earlier.all",
                        "subtitles.delay.reset.all",
                    ),
                ),
                (
                    "Playback",
                    "navigation.previous_file.all",
                    "navigation.next_file.all",
                    "navigation.random_file.all",
                    (
                        "Include Subfolders",
                        "navigation.include_subfolders.on.all",
                        "navigation.include_subfolders.off.all",
                    ),
                    (
                        "Play From Folder",
                        "navigation.folder_files.same_kind.all",
                        "---",
                        "navigation.folder_files.videos.all",
                        "navigation.folder_files.music.all",
                        "navigation.folder_files.pictures.all",
                        "---",
                        "navigation.folder_files.everything.all",
                    ),
                    "---",
                    (
                        "At the End of the List",
                        "lists.at_end.start_over.all",
                        "lists.at_end.pause.all",
                        "lists.at_end.stop.all",
                        "lists.at_end.close.all",
                    ),
                    (
                        "When Video Fails",
                        "lists.when_video_fails.show_error.all",
                        "lists.when_video_fails.play_next.all",
                        "---",
                        "lists.when_video_fails.wait.all",
                    ),
                    "---",
                    (
                        "Jump (to)",
                        (
                            "Percent",
                            "seek.to_percent.0.all",
                            "seek.to_percent.10.all",
                            "seek.to_percent.20.all",
                            "seek.to_percent.30.all",
                            "seek.to_percent.40.all",
                            "seek.to_percent.50.all",
                            "seek.to_percent.60.all",
                            "seek.to_percent.70.all",
                            "seek.to_percent.80.all",
                            "seek.to_percent.90.all",
                        ),
                        "seek.to_timecode.all",
                        "seek.random.all",
                        "---",
                        "seek.next_frame.all",
                        "seek.previous_frame.all",
                        "---",
                        "seek.forward_percent.1.all",
                        "seek.forward_percent.5.all",
                        "seek.forward_percent.10.all",
                        "seek.back_percent.1.all",
                        "seek.back_percent.5.all",
                        "seek.back_percent.10.all",
                        "---",
                        "seek.forward.short.all",
                        "seek.forward.medium.all",
                        "seek.forward.long.all",
                        "seek.back.short.all",
                        "seek.back.medium.all",
                        "seek.back.long.all",
                    ),
                    (
                        "Chapters",
                        "seek.previous_chapter.all",
                        "seek.next_chapter.all",
                    ),
                    (
                        "Bookmarks",
                        "bookmarks.previous.all",
                        "bookmarks.next.all",
                    ),
                    (
                        "Loop",
                        (
                            "Random Loop",
                            "loop.random.on.all",
                            "loop.random.off.all",
                        ),
                        "---",
                        "loop.set_start.all",
                        "loop.set_end.all",
                        "loop.chapter.all",
                        "loop.reset.all",
                    ),
                    (
                        "When Finished",
                        "playback.when_finished.loop_file.all",
                        "---",
                        "playback.when_finished.next_file.all",
                        "playback.when_finished.previous_file.all",
                        "playback.when_finished.random_file.all",
                        "---",
                        "playback.when_finished.pause.all",
                        "playback.when_finished.stop.all",
                        "playback.when_finished.close.all",
                    ),
                    (
                        "Play Each Video For",
                        *(f"{name}.all" for name, _ in PLAY_TIME_ITEMS),
                        "---",
                        "playback.play_time.other.all",
                    ),
                    (
                        "Show Pictures For",
                        *(f"{name}.all" for name, _ in PICTURE_TIME_ITEMS),
                        "---",
                        "playback.picture_time.other.all",
                    ),
                    (
                        "Speed",
                        "playback.speed.up.all",
                        "playback.speed.down.all",
                        "playback.speed.reset.all",
                    ),
                ),
                "---",
                "picture.parameters.all",
                "---",
                "video.reload.all",
                "stream.auto_reload.all",
                "---",
                "video.copy_paths_and_urls.all",
            ),
            (
                "Snapshots",
                (
                    "Save Snapshot",
                    "snapshots.save.1",
                    "snapshots.save.2",
                    "snapshots.save.3",
                    "snapshots.save.4",
                    "snapshots.save.5",
                    "snapshots.save.6",
                    "snapshots.save.7",
                    "snapshots.save.8",
                    "snapshots.save.9",
                    "snapshots.save.0",
                ),
                (
                    "Delete Snapshot",
                    "snapshots.delete.1",
                    "snapshots.delete.2",
                    "snapshots.delete.3",
                    "snapshots.delete.4",
                    "snapshots.delete.5",
                    "snapshots.delete.6",
                    "snapshots.delete.7",
                    "snapshots.delete.8",
                    "snapshots.delete.9",
                    "snapshots.delete.0",
                ),
                "snapshots.load.1",
                "snapshots.load.2",
                "snapshots.load.3",
                "snapshots.load.4",
                "snapshots.load.5",
                "snapshots.load.6",
                "snapshots.load.7",
                "snapshots.load.8",
                "snapshots.load.9",
                "snapshots.load.0",
            ),
        ],
        "playlist": [
            (
                "Sync",
                (
                    "Seek Sync",
                    "sync.seek.off",
                    "sync.seek.percent",
                    "sync.seek.timecode",
                ),
                "sync.offset.line_up",
                "sync.offset.clear_all",
                "---",
                "sync.view",
                "sync.play_pause",
                "sync.speed",
            ),
            (
                "Grid",
                "grid.undo",
                "grid.redo",
                "---",
                "grid.shuffle",
                "grid.shuffle_on_load",
                "---",
                "grid.mode.rows_first",
                "grid.mode.columns_first",
                "grid.mode.fit_shapes",
                (
                    "Fixed Grid",
                    "grid.mode.fixed",
                    "---",
                    *(f"grid.template.{template_id(name)}" for name in GRID_TEMPLATES),
                    "---",
                    "grid.template.own",
                    "---",
                    "grid.template.save",
                    "grid.template.delete",
                ),
                "grid.mode.free_tiles",
                "grid.mode.mosaic",
                "---",
                (
                    "Arrange",
                    "tiles.arrange",
                    "tiles.reorder_to_fit",
                    ("Tile Crop Limit", *(f"tiles.crop.{crop}" for crop in TILE_CROPS)),
                    "---",
                    "tiles.ask_before_arranging",
                ),
                (
                    "Pull to Edge",
                    *(f"tiles.pull.{pull.value}" for pull in TilePull),
                ),
                "tiles.animate",
                "tiles.lock_when_moved",
                "tiles.unlock_all",
                "tiles.fit_to_window",
                (
                    "On Window Resize",
                    *(f"tiles.window_resize.{r.value}" for r in TileResize),
                ),
                (
                    "Tile Overlap",
                    *(f"tiles.overlap.{o.value}" for o in TileOverlap),
                ),
                "grid.videos_per_line",
                "grid.fit_cells",
                "grid.match_shapes",
                (
                    "Allow Cropping",
                    *(f"grid.crop.{crop}" for crop in GRID_CROPS),
                ),
                "grid.reorder_to_fit",
                "grid.reset_sizes",
                "grid.fixed_size",
                "grid.show_all_cells",
                "---",
                "grid.lines.fit_to_videos",
                "grid.lines.reset",
                "---",
                (
                    "Snap",
                    "grid.lines.snap",
                    "---",
                    "tiles.snap.tile_edges",
                    "tiles.snap.tile_middles",
                    "tiles.snap.window_edges",
                    "tiles.snap.window_middle",
                    "tiles.snap.old_place",
                    "tiles.snap.video_shape",
                    "tiles.snap.equal_gaps",
                ),
                "grid.link_rows",
                "---",
                "grid.edit",
            ),
            (
                "Playlist Settings",
                "playlist.settings",
                "---",
                "lists.in_playlist",
                "bookmarks.in_playlist",
                "bookmarks.share",
                "---",
                (
                    "Overlay",
                    "overlay.show.when_pointer_stops",
                    "overlay.show.always",
                    "overlay.show.never",
                    "---",
                    "overlay.border",
                ),
                "playback.pause_background_videos",
                "playback.pause_when_minimized",
                "playlist.disable_mouse_clicks",
                "playlist.disable_mouse_wheel",
                "grid.lines.show",
            ),
        ],
        "program": [
            (
                "Add",
                "playlist.add.files",
                "playlist.add.folder",
                "playlist.add.urls",
                "playlist.add.clipboard",
                "playlist.add.recent",
            ),
            (
                "Recently Closed",
                "video.reopen_closed",
                "---",
                "video.recently_closed",
            ),
            "playlist.open",
            "playlist.open_recent",
            "playlist.save",
            "playlist.save_as",
            "playlist.close",
            "---",
            "program.settings",
            "program.about",
            "---",
            "program.fullscreen",
            "program.minimize",
            "program.quit",
        ],
    }
)


def places(is_wanted: Callable[[str], bool]) -> Iterator[tuple[str, tuple[str, ...]]]:
    """Where the menu has the actions wanted, in its order: each with the
    titles of the submenus it is in."""

    for section in SECTIONS.values():
        yield from _places_in(section, (), is_wanted)


def _places_in(
    items: Sequence, submenus: tuple[str, ...], is_wanted: Callable[[str], bool]
) -> Iterator[tuple[str, tuple[str, ...]]]:
    for item in items:
        if isinstance(item, tuple):
            title = later.shown(SUBMENUS[item[0]]["title"])
            yield from _places_in(item[1:], (*submenus, title), is_wanted)
        elif is_wanted(item):
            yield item, submenus


def register(items: Sequence, *, after: str) -> Callable[[], None]:
    """More items, a plugin's: after the first there is of the action or the
    submenu named, in the same menu."""

    unknown = [i for i in items if i != "---" and i not in ACTIONS]
    if unknown:
        raise ValueError(f"No action {unknown} to put in the menu")

    for section in SECTIONS.values():
        added = _with_items(section, items, after)
        if added is not None:
            before = list(section)
            section[:] = added
            return partial(_put_back, section, before)

    raise ValueError(f"The menu has no {after!r} to put {list(items)} after")


def _put_back(section: list, before: list) -> None:
    section[:] = before


def _with_items(menu: Sequence, items: Sequence, after: str) -> list | None:
    """A section or a submenu with the items put in, None if `after` isn't
    in it."""

    for index, item in enumerate(menu):
        is_submenu = isinstance(item, tuple)

        if (item[0] if is_submenu else item) == after:
            return [*menu[: index + 1], *items, *menu[index + 1 :]]

        if is_submenu:
            # past its own name
            added = _with_items(item[1:], items, after)
            if added is not None:
                return [*menu[:index], (item[0], *added), *menu[index + 1 :]]

    return None
