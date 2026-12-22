"""How a video lies in its cell: zoom, position, view mode, aspect ratio."""

from types import MappingProxyType

from gridplayer.params.action_ids import ratio_id
from gridplayer.params.settings_fields import choices
from gridplayer.params.static import (
    ASPECT_RATIO_PRESETS,
    PictureScaling,
    VideoAnchor,
    VideoCellViewMode,
)
from gridplayer.utils import later

VIEW_ACTIONS = MappingProxyType(
    {
        "view.zoom.in": {
            "title": later.translate("Actions", "Zoom In"),
            "keys": ["+", "Ctrl+Wheel-Up"],
            "icon": "zoom-in",
            "func": ("active_block.do", "manual_view", "view.scale_increase"),
            "show_if": "active_block.has_video",
        },
        "view.zoom.in.all": {
            "title": later.translate("Actions", "Zoom In"),
            "key": "Shift++",
            "icon": "zoom-in",
            "func": ("video_blocks.do", "view.scale_increase"),
            "show_if": "video_blocks.any_has_video",
        },
        "view.zoom.out": {
            "title": later.translate("Actions", "Zoom Out"),
            "keys": ["-", "Ctrl+Wheel-Down"],
            "icon": "zoom-out",
            "func": ("active_block.do", "manual_view", "view.scale_decrease"),
            "show_if": "active_block.has_video",
        },
        "view.zoom.out.all": {
            "title": later.translate("Actions", "Zoom Out"),
            "key": "Shift+-",
            "icon": "zoom-out",
            "func": ("video_blocks.do", "view.scale_decrease"),
            "show_if": "video_blocks.any_has_video",
        },
        "view.zoom.to_selection": {
            "title": later.translate("Actions", "Zoom to Selection"),
            "icon": "zoom-selection",
            "func": "zoom_select.arm",
            "show_if": "active_block.has_video",
        },
        "view.zoom.reset": {
            "title": later.translate("Actions", "Zoom Reset"),
            "key": "*",
            "icon": "zoom-reset",
            "func": ("active_block.do", "manual_view", "view.scale_reset"),
            "show_if": "active_block.has_video",
        },
        "view.zoom.reset.all": {
            "title": later.translate("Actions", "Zoom Reset"),
            "key": "Shift+*",
            "icon": "zoom-reset",
            "func": ("video_blocks.do", "view.scale_reset"),
            "show_if": "video_blocks.any_has_video",
        },
        "view.zoom.to_cursor": {
            "title": later.translate("Zoom", "Zoom to Cursor"),
            "icon": "empty",
            "func": ("active_block.do", "view.toggle_zoom_to_cursor"),
            "check_if": ("active_block.has_param", "is_zoom_to_cursor", True),
            "show_if": "active_block.has_video",
        },
        "view.zoom.to_cursor.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_zoom_to_cursor", True),
            "check_if": ("video_blocks.all_have_param", "is_zoom_to_cursor", True),
            "is_choice": True,
            "show_if": "video_blocks.any_has_video",
        },
        "view.zoom.to_cursor.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_zoom_to_cursor", False),
            "check_if": ("video_blocks.all_have_param", "is_zoom_to_cursor", False),
            "is_choice": True,
            "show_if": "video_blocks.any_has_video",
        },
        **{
            f"view.scaling.{scaling.value}": {
                "title": later.choice(choices.picture_scalings, scaling),
                "icon": "empty",
                "func": ("active_block.do", "view.set_picture_scaling", scaling),
                "check_if": ("active_block.has_param", "picture_scaling", scaling),
                "is_choice": True,
                "show_if": "active_block.is_picture",
            }
            for scaling in PictureScaling
        },
        **{
            f"view.scaling.{scaling.value}.all": {
                "title": later.choice(choices.picture_scalings, scaling),
                "icon": "empty",
                "func": ("video_blocks.do", "view.set_picture_scaling", scaling),
                "check_if": ("video_blocks.all_have_param", "picture_scaling", scaling),
                "is_choice": True,
                "show_if": "video_blocks.any_is_picture",
            }
            for scaling in PictureScaling
        },
        "view.move.left": {
            "title": later.translate("Actions", "Move Left"),
            "key": "Alt+Left",
            "icon": "empty",
            "func": ("active_block.do", "manual_view", "view.shift_by", -1, 0),
            "show_if": "active_block.has_video",
        },
        "view.move.left.all": {
            "title": later.translate("Actions", "Move Left"),
            "key": "Shift+Alt+Left",
            "icon": "empty",
            "func": ("video_blocks.do", "view.shift_by", -1, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "view.move.right": {
            "title": later.translate("Actions", "Move Right"),
            "key": "Alt+Right",
            "icon": "empty",
            "func": ("active_block.do", "manual_view", "view.shift_by", 1, 0),
            "show_if": "active_block.has_video",
        },
        "view.move.right.all": {
            "title": later.translate("Actions", "Move Right"),
            "key": "Shift+Alt+Right",
            "icon": "empty",
            "func": ("video_blocks.do", "view.shift_by", 1, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "view.move.up": {
            "title": later.translate("Actions", "Move Up"),
            "key": "Alt+Up",
            "icon": "empty",
            "func": ("active_block.do", "manual_view", "view.shift_by", 0, -1),
            "show_if": "active_block.has_video",
        },
        "view.move.up.all": {
            "title": later.translate("Actions", "Move Up"),
            "key": "Shift+Alt+Up",
            "icon": "empty",
            "func": ("video_blocks.do", "view.shift_by", 0, -1),
            "show_if": "video_blocks.any_has_video",
        },
        "view.move.down": {
            "title": later.translate("Actions", "Move Down"),
            "key": "Alt+Down",
            "icon": "empty",
            "func": ("active_block.do", "manual_view", "view.shift_by", 0, 1),
            "show_if": "active_block.has_video",
        },
        "view.move.down.all": {
            "title": later.translate("Actions", "Move Down"),
            "key": "Shift+Alt+Down",
            "icon": "empty",
            "func": ("video_blocks.do", "view.shift_by", 0, 1),
            "show_if": "video_blocks.any_has_video",
        },
        "view.move_past_edges": {
            "title": later.translate("Actions", "Move Past Edges"),
            "icon": "empty",
            "func": ("active_block.do", "view.toggle_shift_past_edges"),
            "check_if": ("active_block.has_param", "is_shift_past_edges", True),
            "show_if": "active_block.has_video",
        },
        "view.move_past_edges.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_shift_past_edges", True),
            "check_if": ("video_blocks.all_have_param", "is_shift_past_edges", True),
            "is_choice": True,
            "show_if": "video_blocks.any_has_video",
        },
        "view.move_past_edges.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_shift_past_edges", False),
            "check_if": ("video_blocks.all_have_param", "is_shift_past_edges", False),
            "is_choice": True,
            "show_if": "video_blocks.any_has_video",
        },
        "view.position.set": {
            "title": later.translate("Actions", "Set Position"),
            "icon": "empty",
            "func": "video_parameters.open_zoom",
            "show_if": "active_block.has_video",
        },
        "view.position.reset": {
            "title": later.translate("Actions", "Position Reset"),
            "icon": "empty",
            "func": ("active_block.do", "manual_view", "view.shift_reset"),
            "show_if": "active_block.has_video",
        },
        "view.position.reset.all": {
            "title": later.translate("Actions", "Position Reset"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.shift_reset"),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.center": {
            "title": later.translate("Alignment", "Align Center"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.CENTER,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.CENTER),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.center.all": {
            "title": later.translate("Alignment", "Align Center"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.CENTER),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.top": {
            "title": later.translate("Alignment", "Align Top"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.TOP,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.TOP),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.top.all": {
            "title": later.translate("Alignment", "Align Top"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.TOP),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.bottom": {
            "title": later.translate("Alignment", "Align Bottom"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.BOTTOM,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.BOTTOM),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.bottom.all": {
            "title": later.translate("Alignment", "Align Bottom"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.BOTTOM),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.left": {
            "title": later.translate("Alignment", "Align Left"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.LEFT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.LEFT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.left.all": {
            "title": later.translate("Alignment", "Align Left"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.LEFT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.right": {
            "title": later.translate("Alignment", "Align Right"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.RIGHT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.RIGHT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.right.all": {
            "title": later.translate("Alignment", "Align Right"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.RIGHT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.top_left": {
            "title": later.translate("Alignment", "Align Top Left"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.TOP_LEFT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.TOP_LEFT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.top_left.all": {
            "title": later.translate("Alignment", "Align Top Left"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.TOP_LEFT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.top_right": {
            "title": later.translate("Alignment", "Align Top Right"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.TOP_RIGHT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.TOP_RIGHT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.top_right.all": {
            "title": later.translate("Alignment", "Align Top Right"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.TOP_RIGHT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.bottom_left": {
            "title": later.translate("Alignment", "Align Bottom Left"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.BOTTOM_LEFT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.BOTTOM_LEFT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.bottom_left.all": {
            "title": later.translate("Alignment", "Align Bottom Left"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.BOTTOM_LEFT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.align.bottom_right": {
            "title": later.translate("Alignment", "Align Bottom Right"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "manual_view",
                "view.set_anchor",
                VideoAnchor.BOTTOM_RIGHT,
            ),
            "check_if": ("active_block.has_param", "anchor", VideoAnchor.BOTTOM_RIGHT),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.align.bottom_right.all": {
            "title": later.translate("Alignment", "Align Bottom Right"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_anchor", VideoAnchor.BOTTOM_RIGHT),
            "show_if": "video_blocks.any_has_video",
        },
        "view.mode.fill": {
            "title": later.translate("View Mode", "Fill"),
            "icon": "view-mode-fill",
            "func": (
                "active_block.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.FILL,
            ),
            "check_if": (
                "active_block.has_param",
                "cell_view_mode",
                VideoCellViewMode.FILL,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.mode.fill.all": {
            "title": later.translate("View Mode", "Fill"),
            "icon": "view-mode-fill",
            "func": (
                "video_blocks.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.FILL,
            ),
            "show_if": "video_blocks.any_has_video",
        },
        "view.mode.fit": {
            "title": later.translate("View Mode", "Fit"),
            "icon": "view-mode-fit",
            "func": (
                "active_block.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.FIT,
            ),
            "check_if": (
                "active_block.has_param",
                "cell_view_mode",
                VideoCellViewMode.FIT,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.mode.fit.all": {
            "title": later.translate("View Mode", "Fit"),
            "icon": "view-mode-fit",
            "func": (
                "video_blocks.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.FIT,
            ),
            "show_if": "video_blocks.any_has_video",
        },
        "view.mode.stretch": {
            "title": later.translate("View Mode", "Stretch"),
            "icon": "view-mode-stretch",
            "func": (
                "active_block.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.STRETCH,
            ),
            "check_if": (
                "active_block.has_param",
                "cell_view_mode",
                VideoCellViewMode.STRETCH,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.mode.stretch.all": {
            "title": later.translate("View Mode", "Stretch"),
            "icon": "view-mode-stretch",
            "func": (
                "video_blocks.do",
                "view.set_cell_view_mode",
                VideoCellViewMode.STRETCH,
            ),
            "show_if": "video_blocks.any_has_video",
        },
        "view.aspect_ratio.from_list": {
            # "4:3 (list)": the shape the video's list says, shown where
            # nothing is picked
            "title": "%v",
            "keymap_title": later.translate("Aspect Ratio", "The list's"),
            "value_getter": "active_block.get_list_aspect_ratio_title",
            "icon": "empty",
            "func": ("active_block.do", "view.set_aspect_ratio", ""),
            "check_if": ("active_block.has_param", "aspect_ratio", ""),
            "is_choice": True,
            "show_if": "active_block.has_list_aspect_ratio",
        },
        "view.aspect_ratio.default": {
            "title": later.translate("Aspect Ratio", "Default"),
            "icon": "empty",
            "func": ("active_block.do", "view.set_aspect_ratio_own"),
            "check_if": "active_block.is_aspect_ratio_default",
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "view.aspect_ratio.default.all": {
            "title": later.translate("Aspect Ratio", "Default"),
            "icon": "empty",
            "func": ("video_blocks.do", "view.set_aspect_ratio_own"),
            "show_if": "video_blocks.any_has_video",
        },
        **{
            f"view.aspect_ratio.{ratio_id(ratio)}": {
                "title": ratio,
                "icon": "empty",
                "func": ("active_block.do", "view.set_aspect_ratio", ratio),
                "check_if": ("active_block.has_param", "aspect_ratio", ratio),
                "is_choice": True,
                "show_if": "active_block.has_video",
            }
            for ratio in ASPECT_RATIO_PRESETS
        },
        **{
            f"view.aspect_ratio.{ratio_id(ratio)}.all": {
                "title": ratio,
                "icon": "empty",
                "func": ("video_blocks.do", "view.set_aspect_ratio", ratio),
                "show_if": "video_blocks.any_has_video",
            }
            for ratio in ASPECT_RATIO_PRESETS
        },
    }
)
