"""The grid: its mode, size, cells, templates and lines."""

from types import MappingProxyType

from gridplayer.params.static import GridMode
from gridplayer.utils.command_helpers import NOT, OR
from gridplayer.utils.qt import translate

GRID_ACTIONS = MappingProxyType(
    {
        "Shuffle Grid": {
            "title": translate("Actions", "Shuffle"),
            "key": "Alt+R",
            "icon": "loop-random",
            "func": "shuffle_layout",
            "show_if": "is_more_than_one_video",
        },
        "Shuffle Grid On Load": {
            "title": translate("Playlist Settings", "Shuffle On Load"),
            "icon": "loop-random",
            "func": "toggle_shuffle_on_load",
            "check_if": "is_shuffle_on_load",
        },
        "Rows First": {
            "title": translate("Grid Mode", "Auto (Rows First)"),
            "icon": "grid-rows-first",
            "func": ("set_grid_mode", GridMode.AUTO_ROWS),
            "check_if": ("is_grid_mode_set_to", GridMode.AUTO_ROWS),
            "is_choice": True,
        },
        "Columns First": {
            "title": translate("Grid Mode", "Auto (Columns First)"),
            "icon": "grid-columns-first",
            "func": ("set_grid_mode", GridMode.AUTO_COLS),
            "check_if": ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            "is_choice": True,
        },
        "Fit Shapes": {
            "title": translate("Grid Mode", "Auto (Fit Shapes)"),
            "icon": "grid-fit-shapes",
            "func": ("set_grid_mode", GridMode.AUTO_SHAPES),
            "check_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
            "is_choice": True,
        },
        "Fit Cells": {
            "title": translate("Fill Gaps", "Fill Gaps"),
            "icon": "grid-fit",
            "func": "switch_is_grid_fit",
            "check_if": "is_grid_fit",
            "show_if": OR(
                ("is_grid_mode_set_to", GridMode.AUTO_ROWS),
                ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            ),
        },
        "Match Shapes": {
            "title": translate("Match Shapes", "Match Shapes"),
            "icon": "aspect-ratio",
            "func": "switch_is_grid_match_shapes",
            "check_if": "is_grid_match_shapes",
            "enable_if": "is_grid_size_auto",
            "show_if": OR(
                ("is_grid_mode_set_to", GridMode.AUTO_ROWS),
                ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            ),
        },
        "Reorder to Fit": {
            "title": translate("Reorder to Fit", "Reorder to Fit"),
            "icon": "grid-reorder",
            "func": "switch_is_grid_reorder",
            "check_if": "is_grid_reorder",
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Reset Sizes": {
            "title": translate("Actions", "Reset Sizes"),
            "icon": "reset",
            "func": "reset_grid_sizes",
            "enable_if": "is_grid_sized",
            "show_if": OR(
                ("is_grid_mode_set_to", GridMode.FIXED),
                ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
            ),
        },
        "Reset Cell Size": {
            "title": translate("Actions", "Reset Size"),
            "keymap_title": translate("Actions", "Reset Cell Size"),
            "icon": "reset",
            "func": "reset_grid_cell_size",
            "enable_if": "is_grid_cell_sized",
            "show_if": "is_grid_cell_sizable",
        },
        "Allow Cropping 0%": {
            "title": translate("Allow Cropping", "Off"),
            "icon": "empty",
            "func": ("set_grid_crop", 0),
            "check_if": ("is_grid_crop_set_to", 0),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Allow Cropping 5%": {
            "title": translate("Allow Cropping", "5%"),
            "icon": "empty",
            "func": ("set_grid_crop", 5),
            "check_if": ("is_grid_crop_set_to", 5),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Allow Cropping 10%": {
            "title": translate("Allow Cropping", "10%"),
            "icon": "empty",
            "func": ("set_grid_crop", 10),
            "check_if": ("is_grid_crop_set_to", 10),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Allow Cropping 20%": {
            "title": translate("Allow Cropping", "20%"),
            "icon": "empty",
            "func": ("set_grid_crop", 20),
            "check_if": ("is_grid_crop_set_to", 20),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Allow Cropping 30%": {
            "title": translate("Allow Cropping", "30%"),
            "icon": "empty",
            "func": ("set_grid_crop", 30),
            "check_if": ("is_grid_crop_set_to", 30),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Allow Cropping 50%": {
            "title": translate("Allow Cropping", "50%"),
            "icon": "empty",
            "func": ("set_grid_crop", 50),
            "check_if": ("is_grid_crop_set_to", 50),
            "is_choice": True,
            "show_if": ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
        },
        "Size: %v": {
            "title": (
                translate("Grid Size", "Per Row: %v"),
                translate("Grid Size", "Per Column: %v"),
            ),
            "keymap_title": translate("Grid Size", "Set Videos per Row or Column"),
            "toggle": ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            "icon": "grid-size",
            "func": "ask_grid_size",
            "value_getter": "get_grid_size",
            "show_if": OR(
                ("is_grid_mode_set_to", GridMode.AUTO_ROWS),
                ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            ),
        },
        "Fixed Grid": {
            # first in the Fixed Grid menu, before its templates: a Fixed
            # Grid of the size asked for, or another size for the one there
            "title": translate("Actions", "Choose Size…"),
            "keymap_title": translate("Grid Mode", "Fixed Grid"),
            "icon": "grid",
            "func": "ask_fixed_grid_size",
            "check_if": "is_grid_fixed_custom",
            "is_choice": True,
        },
        "Free Tiles": {
            # the cells made tiles where they are, to move and size by hand
            "title": translate("Grid Mode", "Free Tiles"),
            "icon": "grid-free-tiles",
            "func": ("set_grid_mode", GridMode.FREE),
            "check_if": ("is_grid_mode_set_to", GridMode.FREE),
            "is_choice": True,
        },
        "Mosaic": {
            # tiles filling the window, the others arranged around one moved
            # or sized by hand
            "title": translate("Grid Mode", "Mosaic"),
            "icon": "grid-mosaic",
            "func": ("set_grid_mode", GridMode.MOSAIC),
            "check_if": ("is_grid_mode_set_to", GridMode.MOSAIC),
            "is_choice": True,
        },
        "Grid Size: %v": {
            "title": translate("Actions", "Grid Size: %v"),
            "keymap_title": translate("Actions", "Set Grid Size"),
            "icon": "grid-size",
            "func": "ask_fixed_grid_size",
            "value_getter": "get_fixed_grid_size",
            "show_if": ("is_grid_mode_set_to", GridMode.FIXED),
        },
        "Show All Cells": {
            "title": translate("Actions", "Show All Cells"),
            "icon": "grid-show-all",
            "func": "switch_grid_preallocate",
            "check_if": "is_grid_preallocate",
            "show_if": ("is_grid_mode_set_to", GridMode.FIXED),
        },
        "Edit Grid": {
            # a Fixed Grid's cells, or Free Tiles' tiles; an Auto grid made
            # the one that keeps it as it is
            "title": translate("Actions", "Edit Grid"),
            "icon": "grid-edit",
            "func": "edit_grid",
            "check_if": "is_editing_grid",
            "enable_if": NOT("is_single_mode"),
        },
        "Make Cell Bigger": {
            "title": translate("Actions", "Bigger"),
            "keymap_title": translate("Actions", "Make Cell Bigger"),
            "icon": "grid-cell-bigger",
            "func": ("step_grid_cell", "bigger"),
            "enable_if": ("is_grid_cell_steppable", "bigger"),
            "show_if": "is_grid_cell_sizable",
        },
        "Make Cell Smaller": {
            "title": translate("Actions", "Smaller"),
            "keymap_title": translate("Actions", "Make Cell Smaller"),
            "icon": "grid-cell-smaller",
            "func": ("step_grid_cell", "smaller"),
            "enable_if": ("is_grid_cell_steppable", "smaller"),
            "show_if": "is_grid_cell_sizable",
        },
        "Make Cell Wider": {
            "title": translate("Actions", "Wider"),
            "keymap_title": translate("Actions", "Make Cell Wider"),
            "icon": "grid-cell-wider",
            "func": ("step_grid_cell", "wider"),
            "enable_if": ("is_grid_cell_steppable", "wider"),
            "show_if": "is_grid_cell_shapable",
        },
        "Make Cell Narrower": {
            "title": translate("Actions", "Narrower"),
            "keymap_title": translate("Actions", "Make Cell Narrower"),
            "icon": "grid-cell-narrower",
            "func": ("step_grid_cell", "narrower"),
            "enable_if": ("is_grid_cell_steppable", "narrower"),
            "show_if": "is_grid_cell_shapable",
        },
        "Make Cell Taller": {
            "title": translate("Actions", "Taller"),
            "keymap_title": translate("Actions", "Make Cell Taller"),
            "icon": "grid-cell-taller",
            "func": ("step_grid_cell", "taller"),
            "enable_if": ("is_grid_cell_steppable", "taller"),
            "show_if": "is_grid_cell_shapable",
        },
        "Make Cell Shorter": {
            "title": translate("Actions", "Shorter"),
            "keymap_title": translate("Actions", "Make Cell Shorter"),
            "icon": "grid-cell-shorter",
            "func": ("step_grid_cell", "shorter"),
            "enable_if": ("is_grid_cell_steppable", "shorter"),
            "show_if": "is_grid_cell_shapable",
        },
        "Grid Template 1 + 2": {
            "title": translate("Actions", "1 + 2"),
            "keymap_title": translate("Actions", "Template 1 + 2"),
            "icon": "grid-template-1-2",
            "func": ("set_grid_template", "1 + 2"),
            "check_if": ("is_grid_template", "1 + 2"),
            "is_choice": True,
        },
        "Grid Template 1 + 3": {
            "title": translate("Actions", "1 + 3"),
            "keymap_title": translate("Actions", "Template 1 + 3"),
            "icon": "grid-template-1-3",
            "func": ("set_grid_template", "1 + 3"),
            "check_if": ("is_grid_template", "1 + 3"),
            "is_choice": True,
        },
        "Grid Template 1 + 5": {
            "title": translate("Actions", "1 + 5"),
            "keymap_title": translate("Actions", "Template 1 + 5"),
            "icon": "grid-template-1-5",
            "func": ("set_grid_template", "1 + 5"),
            "check_if": ("is_grid_template", "1 + 5"),
            "is_choice": True,
        },
        "Grid Template 1 + 7": {
            "title": translate("Actions", "1 + 7"),
            "keymap_title": translate("Actions", "Template 1 + 7"),
            "icon": "grid-template-1-7",
            "func": ("set_grid_template", "1 + 7"),
            "check_if": ("is_grid_template", "1 + 7"),
            "is_choice": True,
        },
        "Grid Template 1 + 12": {
            "title": translate("Actions", "1 + 12"),
            "keymap_title": translate("Actions", "Template 1 + 12"),
            "icon": "grid-template-1-12",
            "func": ("set_grid_template", "1 + 12"),
            "check_if": ("is_grid_template", "1 + 12"),
            "is_choice": True,
        },
        "Grid Template 2 + 8": {
            "title": translate("Actions", "2 + 8"),
            "keymap_title": translate("Actions", "Template 2 + 8"),
            "icon": "grid-template-2-8",
            "func": ("set_grid_template", "2 + 8"),
            "check_if": ("is_grid_template", "2 + 8"),
            "is_choice": True,
        },
        "Own Grid Templates": {
            # the templates of one's own go straight into the Fixed Grid
            # menu, so this title is never shown
            "title": translate("Actions", "Templates"),
            "icon": "empty",
            "menu_generator": "menu_generator_own_grid_templates",
            "is_menu_inline": True,
        },
        "Save Grid Template": {
            "title": translate("Actions", "Save as Template…"),
            "keymap_title": translate("Actions", "Save Grid as Template"),
            "icon": "add",
            "func": "save_grid_template",
            "enable_if": "can_save_grid_template",
        },
        "Delete Grid Template": {
            "title": translate("Actions", "Delete Template"),
            "icon": "trash",
            "menu_generator": "menu_generator_delete_grid_template",
        },
        "Undo Grid Change": {
            "title": translate("Actions", "Undo"),
            "keymap_title": translate("Actions", "Undo Grid Change"),
            "icon": "grid-undo",
            "key": "Ctrl+Z",
            "func": "undo_grid",
            "enable_if": "is_grid_undoable",
        },
        "Redo Grid Change": {
            "title": translate("Actions", "Redo"),
            "keymap_title": translate("Actions", "Redo Grid Change"),
            "icon": "grid-redo",
            "keys": ["Ctrl+Y", "Ctrl+Shift+Z"],
            "func": "redo_grid",
            "enable_if": "is_grid_redoable",
        },
        "Fit Lines to Videos": {
            "title": translate("Actions", "Fit Lines to Videos"),
            "icon": "grid-fit-lines",
            "func": "fit_grid_lines",
            "enable_if": "is_grid_lines_fittable",
            "show_if": NOT(
                OR(
                    ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
                    "is_grid_free",
                )
            ),
        },
        "Reset Lines": {
            "title": translate("Actions", "Reset Lines"),
            "icon": "grid-reset-lines",
            "func": "reset_grid_lines",
            "enable_if": "is_grid_lines_moved",
            "show_if": NOT(
                OR(
                    ("is_grid_mode_set_to", GridMode.AUTO_SHAPES),
                    "is_grid_free",
                )
            ),
        },
        "Snap Lines": {
            "title": (
                translate("Snap Lines", "Snap Lines"),
                translate("Snap Lines", "Snap Tiles"),
            ),
            "keymap_title": translate("Snap Lines", "Snap Lines"),
            "toggle": "is_grid_free",
            # in Free Tiles, in the Snap menu, which has it
            "icon": ("snap", "empty"),
            "func": "toggle_grid_line_snap",
            "check_if": "is_grid_line_snap",
            "show_if": NOT(("is_grid_mode_set_to", GridMode.AUTO_SHAPES)),
        },
        "Link Rows": {
            "title": (
                translate("Link Rows", "Link Rows"),
                translate("Link Rows", "Link Columns"),
            ),
            "toggle": ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            "icon": "empty",
            "func": "switch_is_grid_link",
            "check_if": "is_grid_link",
            "show_if": OR(
                ("is_grid_mode_set_to", GridMode.AUTO_ROWS),
                ("is_grid_mode_set_to", GridMode.AUTO_COLS),
            ),
        },
        "Show Grid Lines": {
            "title": translate("Playlist Settings", "Show grid lines on hover"),
            "icon": "empty",
            "func": "toggle_show_grid_lines",
            "check_if": "is_show_grid_lines",
        },
    }
)
