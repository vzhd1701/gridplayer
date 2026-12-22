"""The grid: its mode, size, cells, templates and lines."""

from types import MappingProxyType

from gridplayer.params.static import GridMode
from gridplayer.utils import later
from gridplayer.utils.command_helpers import NOT, OR

GRID_ACTIONS = MappingProxyType(
    {
        "grid.shuffle": {
            "title": later.translate("Actions", "Shuffle"),
            "key": "Alt+R",
            "icon": "loop-random",
            "func": "grid.shuffle",
            "show_if": "single_mode.has_several_videos",
        },
        "grid.shuffle_on_load": {
            "title": later.translate("Playlist Settings", "Shuffle On Load"),
            "icon": "loop-random",
            "func": "playlist.toggle_shuffle_on_load",
            "check_if": "playlist.is_shuffle_on_load",
        },
        "grid.mode.rows_first": {
            "title": later.translate("Grid Mode", "Auto (Rows First)"),
            "icon": "grid-rows-first",
            "func": ("grid.set_mode", GridMode.AUTO_ROWS),
            "check_if": ("grid.is_mode", GridMode.AUTO_ROWS),
            "is_choice": True,
        },
        "grid.mode.columns_first": {
            "title": later.translate("Grid Mode", "Auto (Columns First)"),
            "icon": "grid-columns-first",
            "func": ("grid.set_mode", GridMode.AUTO_COLS),
            "check_if": ("grid.is_mode", GridMode.AUTO_COLS),
            "is_choice": True,
        },
        "grid.mode.fit_shapes": {
            "title": later.translate("Grid Mode", "Auto (Fit Shapes)"),
            "icon": "grid-fit-shapes",
            "func": ("grid.set_mode", GridMode.AUTO_SHAPES),
            "check_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
            "is_choice": True,
        },
        "grid.fit_cells": {
            "title": later.translate("Fill Gaps", "Fill Gaps"),
            "icon": "grid-fit",
            "func": "grid.toggle_fit",
            "check_if": "grid.is_fit",
            "show_if": OR(
                ("grid.is_mode", GridMode.AUTO_ROWS),
                ("grid.is_mode", GridMode.AUTO_COLS),
            ),
        },
        "grid.match_shapes": {
            "title": later.translate("Match Shapes", "Match Shapes"),
            "icon": "aspect-ratio",
            "func": "grid.toggle_match_shapes",
            "check_if": "grid.is_match_shapes",
            "enable_if": "grid.is_size_auto",
            "show_if": OR(
                ("grid.is_mode", GridMode.AUTO_ROWS),
                ("grid.is_mode", GridMode.AUTO_COLS),
            ),
        },
        "grid.reorder_to_fit": {
            "title": later.translate("Reorder to Fit", "Reorder to Fit"),
            "icon": "grid-reorder",
            "func": "grid.toggle_reorder",
            "check_if": "grid.is_reorder",
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.reset_sizes": {
            "title": later.translate("Actions", "Reset Sizes"),
            "icon": "reset",
            "func": "grid.reset_sizes",
            "enable_if": "grid.is_any_cell_sized",
            "show_if": OR(
                ("grid.is_mode", GridMode.FIXED),
                ("grid.is_mode", GridMode.AUTO_SHAPES),
            ),
        },
        "grid.reset_cell_size": {
            "title": later.translate("Actions", "Reset Size"),
            "keymap_title": later.translate("Actions", "Reset Cell Size"),
            "icon": "reset",
            "func": "grid.reset_cell_size",
            "enable_if": "grid.is_cell_sized",
            "show_if": "grid.can_size_cell",
        },
        "grid.crop.0": {
            "title": later.translate("Allow Cropping", "Off"),
            "icon": "empty",
            "func": ("grid.set_crop", 0),
            "check_if": ("grid.is_crop", 0),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.crop.5": {
            "title": later.translate("Allow Cropping", "5%"),
            "icon": "empty",
            "func": ("grid.set_crop", 5),
            "check_if": ("grid.is_crop", 5),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.crop.10": {
            "title": later.translate("Allow Cropping", "10%"),
            "icon": "empty",
            "func": ("grid.set_crop", 10),
            "check_if": ("grid.is_crop", 10),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.crop.20": {
            "title": later.translate("Allow Cropping", "20%"),
            "icon": "empty",
            "func": ("grid.set_crop", 20),
            "check_if": ("grid.is_crop", 20),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.crop.30": {
            "title": later.translate("Allow Cropping", "30%"),
            "icon": "empty",
            "func": ("grid.set_crop", 30),
            "check_if": ("grid.is_crop", 30),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.crop.50": {
            "title": later.translate("Allow Cropping", "50%"),
            "icon": "empty",
            "func": ("grid.set_crop", 50),
            "check_if": ("grid.is_crop", 50),
            "is_choice": True,
            "show_if": ("grid.is_mode", GridMode.AUTO_SHAPES),
        },
        "grid.videos_per_line": {
            "title": (
                later.translate("Grid Size", "Per Row: %v"),
                later.translate("Grid Size", "Per Column: %v"),
            ),
            "keymap_title": later.translate(
                "Grid Size", "Set Videos per Row or Column"
            ),
            "toggle": ("grid.is_mode", GridMode.AUTO_COLS),
            "icon": "grid-size",
            "func": "grid.ask_size",
            "value_getter": "grid.get_size",
            "show_if": OR(
                ("grid.is_mode", GridMode.AUTO_ROWS),
                ("grid.is_mode", GridMode.AUTO_COLS),
            ),
        },
        "grid.mode.fixed": {
            # first in the Fixed Grid menu, before its templates: a Fixed
            # Grid of the size asked for, or another size for the one there
            "title": later.translate("Actions", "Choose Size…"),
            "keymap_title": later.translate("Grid Mode", "Fixed Grid"),
            "icon": "grid",
            "func": "grid.ask_fixed_size",
            "check_if": "grid_templates.is_custom_size",
            "is_choice": True,
        },
        "grid.mode.free_tiles": {
            # the cells made tiles where they are, to move and size by hand
            "title": later.translate("Grid Mode", "Free Tiles"),
            "icon": "grid-free-tiles",
            "func": ("grid.set_mode", GridMode.FREE),
            "check_if": ("grid.is_mode", GridMode.FREE),
            "is_choice": True,
        },
        "grid.mode.mosaic": {
            # tiles filling the window, the others arranged around one moved
            # or sized by hand
            "title": later.translate("Grid Mode", "Mosaic"),
            "icon": "grid-mosaic",
            "func": ("grid.set_mode", GridMode.MOSAIC),
            "check_if": ("grid.is_mode", GridMode.MOSAIC),
            "is_choice": True,
        },
        "grid.fixed_size": {
            "title": later.translate("Actions", "Grid Size: %v"),
            "keymap_title": later.translate("Actions", "Set Grid Size"),
            "icon": "grid-size",
            "func": "grid.ask_fixed_size",
            "value_getter": "grid.get_fixed_size",
            "show_if": ("grid.is_mode", GridMode.FIXED),
        },
        "grid.show_all_cells": {
            "title": later.translate("Actions", "Show All Cells"),
            "icon": "grid-show-all",
            "func": "grid.toggle_preallocate",
            "check_if": "grid.is_preallocate",
            "show_if": ("grid.is_mode", GridMode.FIXED),
        },
        "grid.edit": {
            # a Fixed Grid's cells, or Free Tiles' tiles; an Auto grid made
            # the one that keeps it as it is
            "title": later.translate("Actions", "Edit Grid"),
            "icon": "grid-edit",
            "func": "grid_edit.toggle",
            "check_if": "grid_edit.is_editing",
            "enable_if": NOT("single_mode.is_on"),
        },
        "grid.cell.bigger": {
            "title": later.translate("Actions", "Bigger"),
            "keymap_title": later.translate("Actions", "Make Cell Bigger"),
            "icon": "grid-cell-bigger",
            "func": ("grid.step_cell", "bigger"),
            "enable_if": ("grid.can_step_cell", "bigger"),
            "show_if": "grid.can_size_cell",
        },
        "grid.cell.smaller": {
            "title": later.translate("Actions", "Smaller"),
            "keymap_title": later.translate("Actions", "Make Cell Smaller"),
            "icon": "grid-cell-smaller",
            "func": ("grid.step_cell", "smaller"),
            "enable_if": ("grid.can_step_cell", "smaller"),
            "show_if": "grid.can_size_cell",
        },
        "grid.cell.wider": {
            "title": later.translate("Actions", "Wider"),
            "keymap_title": later.translate("Actions", "Make Cell Wider"),
            "icon": "grid-cell-wider",
            "func": ("grid.step_cell", "wider"),
            "enable_if": ("grid.can_step_cell", "wider"),
            "show_if": "grid.can_shape_cell",
        },
        "grid.cell.narrower": {
            "title": later.translate("Actions", "Narrower"),
            "keymap_title": later.translate("Actions", "Make Cell Narrower"),
            "icon": "grid-cell-narrower",
            "func": ("grid.step_cell", "narrower"),
            "enable_if": ("grid.can_step_cell", "narrower"),
            "show_if": "grid.can_shape_cell",
        },
        "grid.cell.taller": {
            "title": later.translate("Actions", "Taller"),
            "keymap_title": later.translate("Actions", "Make Cell Taller"),
            "icon": "grid-cell-taller",
            "func": ("grid.step_cell", "taller"),
            "enable_if": ("grid.can_step_cell", "taller"),
            "show_if": "grid.can_shape_cell",
        },
        "grid.cell.shorter": {
            "title": later.translate("Actions", "Shorter"),
            "keymap_title": later.translate("Actions", "Make Cell Shorter"),
            "icon": "grid-cell-shorter",
            "func": ("grid.step_cell", "shorter"),
            "enable_if": ("grid.can_step_cell", "shorter"),
            "show_if": "grid.can_shape_cell",
        },
        "grid.template.1_2": {
            "title": later.translate("Actions", "1 + 2"),
            "keymap_title": later.translate("Actions", "Template 1 + 2"),
            "icon": "grid-template-1-2",
            "func": ("grid.set_template", "1 + 2"),
            "check_if": ("grid.is_template", "1 + 2"),
            "is_choice": True,
        },
        "grid.template.1_3": {
            "title": later.translate("Actions", "1 + 3"),
            "keymap_title": later.translate("Actions", "Template 1 + 3"),
            "icon": "grid-template-1-3",
            "func": ("grid.set_template", "1 + 3"),
            "check_if": ("grid.is_template", "1 + 3"),
            "is_choice": True,
        },
        "grid.template.1_5": {
            "title": later.translate("Actions", "1 + 5"),
            "keymap_title": later.translate("Actions", "Template 1 + 5"),
            "icon": "grid-template-1-5",
            "func": ("grid.set_template", "1 + 5"),
            "check_if": ("grid.is_template", "1 + 5"),
            "is_choice": True,
        },
        "grid.template.1_7": {
            "title": later.translate("Actions", "1 + 7"),
            "keymap_title": later.translate("Actions", "Template 1 + 7"),
            "icon": "grid-template-1-7",
            "func": ("grid.set_template", "1 + 7"),
            "check_if": ("grid.is_template", "1 + 7"),
            "is_choice": True,
        },
        "grid.template.1_12": {
            "title": later.translate("Actions", "1 + 12"),
            "keymap_title": later.translate("Actions", "Template 1 + 12"),
            "icon": "grid-template-1-12",
            "func": ("grid.set_template", "1 + 12"),
            "check_if": ("grid.is_template", "1 + 12"),
            "is_choice": True,
        },
        "grid.template.2_8": {
            "title": later.translate("Actions", "2 + 8"),
            "keymap_title": later.translate("Actions", "Template 2 + 8"),
            "icon": "grid-template-2-8",
            "func": ("grid.set_template", "2 + 8"),
            "check_if": ("grid.is_template", "2 + 8"),
            "is_choice": True,
        },
        "grid.template.own": {
            # the templates of one's own go straight into the Fixed Grid
            # menu, so this title is never shown
            "title": later.translate("Actions", "Templates"),
            "icon": "empty",
            "menu_generator": "grid_templates.own_menu",
            "is_menu_inline": True,
        },
        "grid.template.save": {
            "title": later.translate("Actions", "Save as Template…"),
            "keymap_title": later.translate("Actions", "Save Grid as Template"),
            "icon": "add",
            "func": "grid_templates.save",
            "enable_if": "grid_templates.can_save",
        },
        "grid.template.delete": {
            "title": later.translate("Actions", "Delete Template"),
            "icon": "trash",
            "menu_generator": "grid_templates.delete_menu",
        },
        "grid.undo": {
            "title": later.translate("Actions", "Undo"),
            "keymap_title": later.translate("Actions", "Undo Grid Change"),
            "icon": "grid-undo",
            "key": "Ctrl+Z",
            "func": "grid.undo",
            "enable_if": "grid.can_undo",
        },
        "grid.redo": {
            "title": later.translate("Actions", "Redo"),
            "keymap_title": later.translate("Actions", "Redo Grid Change"),
            "icon": "grid-redo",
            "keys": ["Ctrl+Y", "Ctrl+Shift+Z"],
            "func": "grid.redo",
            "enable_if": "grid.can_redo",
        },
        "grid.lines.fit_to_videos": {
            "title": later.translate("Actions", "Fit Lines to Videos"),
            "icon": "grid-fit-lines",
            "func": "grid.fit_lines",
            "enable_if": "grid.can_fit_lines",
            "show_if": NOT(
                OR(
                    ("grid.is_mode", GridMode.AUTO_SHAPES),
                    "grid.is_free",
                )
            ),
        },
        "grid.lines.reset": {
            "title": later.translate("Actions", "Reset Lines"),
            "icon": "grid-reset-lines",
            "func": "grid.reset_lines",
            "enable_if": "grid.are_lines_moved",
            "show_if": NOT(
                OR(
                    ("grid.is_mode", GridMode.AUTO_SHAPES),
                    "grid.is_free",
                )
            ),
        },
        "grid.lines.snap": {
            "title": (
                later.translate("Snap Lines", "Snap Lines"),
                later.translate("Snap Lines", "Snap Tiles"),
            ),
            "keymap_title": later.translate("Snap Lines", "Snap Lines"),
            "toggle": "grid.is_free",
            # in Free Tiles, in the Snap menu, which has it
            "icon": ("snap", "empty"),
            "func": "grid_lines.toggle_snap",
            "check_if": "grid_lines.is_snap",
            "show_if": NOT(("grid.is_mode", GridMode.AUTO_SHAPES)),
        },
        "grid.link_rows": {
            "title": (
                later.translate("Link Rows", "Link Rows"),
                later.translate("Link Rows", "Link Columns"),
            ),
            "toggle": ("grid.is_mode", GridMode.AUTO_COLS),
            "icon": "empty",
            "func": "grid.toggle_link",
            "check_if": "grid.is_link",
            "show_if": OR(
                ("grid.is_mode", GridMode.AUTO_ROWS),
                ("grid.is_mode", GridMode.AUTO_COLS),
            ),
        },
        "grid.lines.show": {
            "title": later.translate("Playlist Settings", "Show grid lines on hover"),
            "icon": "empty",
            "func": "grid_lines.toggle_shown",
            "check_if": "grid_lines.is_shown",
        },
    }
)
