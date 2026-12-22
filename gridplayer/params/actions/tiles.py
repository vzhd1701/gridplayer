"""The tiles of Free Tiles and Mosaic."""

from types import MappingProxyType

from gridplayer.params.settings_fields import choices
from gridplayer.params.static import (
    TILE_CROPS,
    GridMode,
    TileOverlap,
    TilePull,
    TileResize,
    TileSnap,
)
from gridplayer.utils import later

TILES_ACTIONS = MappingProxyType(
    {
        "tiles.arrange": {
            # around the locked tiles, the pictures cut by up to Crop Limit
            "title": later.translate("Actions", "Arrange Tiles"),
            "icon": "grid-arrange-tiles",
            "func": "arrange_tiles",
            "show_if": ("is_grid_mode_set_to", GridMode.FREE),
        },
        "tiles.reorder_to_fit": {
            # Fit Shapes' Reorder to Fit, one setting, in the Arrange menu:
            # its keys are Reorder to Fit's, in the keymap once
            "title": later.translate("Reorder to Fit", "Reorder to Fit"),
            "icon": "grid-reorder",
            "func": "switch_is_grid_reorder",
            "check_if": "is_grid_reorder",
            "show_if": "is_grid_free",
            "is_keymapped": False,
        },
        **{
            f"tiles.crop.{crop}": {
                "title": later.choice(choices.tile_crops, crop),
                "icon": "empty",
                "func": ("set_tile_crop", crop),
                "check_if": ("is_tile_crop", crop),
                "is_choice": True,
                "show_if": "is_grid_free",
            }
            for crop in TILE_CROPS
        },
        "tiles.ask_before_arranging": {
            # asked before all tiles are arranged anew to make room for new
            # videos, where that loses tiles placed by hand, or for the tiles
            # Make Room moves
            "title": later.translate(
                "Ask Before Auto-Arranging", "Ask Before Auto-Arranging"
            ),
            "icon": "empty",
            "func": "toggle_tile_ask_arrange",
            "check_if": "is_tile_ask_arrange",
            "show_if": "is_grid_free",
        },
        **{
            f"tiles.pull.{pull.value}": {
                "title": later.choice(choices.tile_pull, pull),
                "icon": "empty",
                "func": ("set_tile_pull", pull),
                "check_if": ("is_tile_pull", pull),
                "is_choice": True,
                "show_if": ("is_grid_mode_set_to", GridMode.MOSAIC),
            }
            for pull in TilePull
        },
        "tiles.animate": {
            "title": later.translate("Animate Tiles", "Animate Tiles"),
            "icon": "grid-animate-tiles",
            "func": "toggle_tile_animate",
            "check_if": "is_tile_animate",
            "show_if": ("is_grid_mode_set_to", GridMode.MOSAIC),
        },
        "tiles.lock_when_moved": {
            "title": later.translate("Lock Tiles You Move", "Lock Tiles You Move"),
            "icon": "grid-tile-lock",
            "func": "toggle_tile_auto_lock",
            "check_if": "is_tile_auto_lock",
            "show_if": ("is_grid_mode_set_to", GridMode.MOSAIC),
        },
        "tiles.unlock_all": {
            "title": later.translate("Actions", "Unlock All Tiles"),
            "icon": "grid-tiles-unlock",
            "func": "unlock_all_tiles",
            "enable_if": "has_locked_tiles",
            "show_if": "is_grid_free",
        },
        "tiles.fit_to_window": {
            "title": later.translate("Actions", "Fit Tiles to Window"),
            "icon": "grid-fit-tiles",
            "func": "fit_tiles_to_window",
            "show_if": ("is_grid_mode_set_to", GridMode.FREE),
        },
        **{
            f"tiles.window_resize.{resize.value}": {
                "title": later.choice(choices.tile_resize, resize),
                "icon": "empty",
                "func": ("set_tile_resize", resize),
                "check_if": ("is_tile_resize", resize),
                "is_choice": True,
                "show_if": ("is_grid_mode_set_to", GridMode.FREE),
            }
            for resize in TileResize
        },
        **{
            f"tiles.overlap.{overlap.value}": {
                "title": later.choice(choices.tile_overlap, overlap),
                "icon": "empty",
                "func": ("set_tile_overlap", overlap),
                "check_if": ("is_tile_overlap", overlap),
                "is_choice": True,
                "show_if": ("is_grid_mode_set_to", GridMode.FREE),
            }
            for overlap in TileOverlap
        },
        "tiles.bring_to_front": {
            "title": later.translate("Actions", "Bring to Front"),
            "key": "Ctrl+Click",
            "icon": "grid-tile-front",
            "func": ("stack_tile", "front"),
            "enable_if": ("is_tile_stackable", "front"),
            "show_if": "is_tiles_stacked",
        },
        "tiles.send_to_back": {
            "title": later.translate("Actions", "Send to Back"),
            "key": "Ctrl+Shift+Click",
            "icon": "grid-tile-back",
            "func": ("stack_tile", "back"),
            "enable_if": ("is_tile_stackable", "back"),
            "show_if": "is_tiles_stacked",
        },
        "tiles.make_room": {
            # the tiles under the video's, or over it, set aside
            "title": later.translate("Actions", "Make Room"),
            "icon": "grid-make-room",
            "func": "make_room",
            "enable_if": "is_tile_room_makeable",
            "show_if": "is_tiles_stacked",
        },
        "tiles.fill_space": {
            # the tile as big as the room around it
            "title": later.translate("Actions", "Fill Space"),
            "icon": "grid-fill-space",
            "func": "fill_tile_space",
            "enable_if": "is_tile_space_fillable",
            "show_if": ("is_grid_mode_set_to", GridMode.FREE),
        },
        "tiles.fit_to_video": {
            # the bars beside the picture cut off
            "title": later.translate("Actions", "Fit Tile to Video"),
            "icon": "grid-fit-tile",
            "func": "fit_tile_to_video",
            "enable_if": "is_tile_fittable",
            "show_if": ("is_grid_mode_set_to", GridMode.FREE),
        },
        "tiles.lock": {
            # never moved, sized, pushed or gone over
            "title": later.translate("Actions", "Lock Tile"),
            "icon": "grid-tile-lock",
            "func": "lock_tile",
            "check_if": "is_tile_locked",
            "enable_if": "is_tile_lockable",
            "show_if": "is_grid_free",
        },
        "tiles.snap.tile_edges": {
            "title": later.translate("Snap To", "Tile Edges"),
            "keymap_title": later.translate("Snap To", "Snap to Tile Edges"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.TILE_EDGES),
            "check_if": ("is_tile_snap", TileSnap.TILE_EDGES),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.tile_middles": {
            "title": later.translate("Snap To", "Tile Middles"),
            "keymap_title": later.translate("Snap To", "Snap to Tile Middles"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.TILE_MIDDLES),
            "check_if": ("is_tile_snap", TileSnap.TILE_MIDDLES),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.window_edges": {
            "title": later.translate("Snap To", "Window Edges"),
            "keymap_title": later.translate("Snap To", "Snap to Window Edges"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.WINDOW_EDGES),
            "check_if": ("is_tile_snap", TileSnap.WINDOW_EDGES),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.window_middle": {
            "title": later.translate("Snap To", "Window Middle"),
            "keymap_title": later.translate("Snap To", "Snap to Window Middle"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.WINDOW_MIDDLE),
            "check_if": ("is_tile_snap", TileSnap.WINDOW_MIDDLE),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.old_place": {
            "title": later.translate("Snap To", "Old Place"),
            "keymap_title": later.translate("Snap To", "Snap to Old Place"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.OLD_PLACE),
            "check_if": ("is_tile_snap", TileSnap.OLD_PLACE),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.video_shape": {
            "title": later.translate("Snap To", "Video Shape"),
            "keymap_title": later.translate("Snap To", "Snap to Video Shape"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.VIDEO_SHAPE),
            "check_if": ("is_tile_snap", TileSnap.VIDEO_SHAPE),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
        "tiles.snap.equal_gaps": {
            "title": later.translate("Snap To", "Equal Gaps"),
            "keymap_title": later.translate("Snap To", "Snap to Equal Gaps"),
            "icon": "empty",
            "func": ("toggle_tile_snap", TileSnap.EQUAL_GAPS),
            "check_if": ("is_tile_snap", TileSnap.EQUAL_GAPS),
            "enable_if": "is_grid_line_snap",
            "show_if": "is_grid_free",
        },
    }
)
