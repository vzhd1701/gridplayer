"""A video's crop."""

from types import MappingProxyType

from gridplayer.params.action_ids import ratio_id
from gridplayer.params.static import CROP_RATIO_PRESETS
from gridplayer.utils import later

CROP_ACTIONS = MappingProxyType(
    {
        "crop.set": {
            "title": later.translate("Crop", "Custom…"),
            "keymap_title": later.translate("Actions", "Set Crop"),
            "icon": "empty",
            "func": "video_parameters.open_view",
            "check_if": "active_block.is_crop_custom",
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "crop.left.more": {
            "title": later.translate("Actions", "Crop Left +"),
            "key": "U",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 1, 0, 0, 0),
            "show_if": "active_block.has_video",
        },
        "crop.left.more.all": {
            "title": later.translate("Actions", "Crop Left +"),
            "key": "Shift+U",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 1, 0, 0, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.left.less": {
            "title": later.translate("Actions", "Crop Left -"),
            "key": "I",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", -1, 0, 0, 0),
            "show_if": "active_block.has_video",
        },
        "crop.left.less.all": {
            "title": later.translate("Actions", "Crop Left -"),
            "key": "Shift+I",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", -1, 0, 0, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.top.more": {
            "title": later.translate("Actions", "Crop Top +"),
            "key": "O",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, 1, 0, 0),
            "show_if": "active_block.has_video",
        },
        "crop.top.more.all": {
            "title": later.translate("Actions", "Crop Top +"),
            "key": "Shift+O",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, 1, 0, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.top.less": {
            "title": later.translate("Actions", "Crop Top -"),
            "key": "P",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, -1, 0, 0),
            "show_if": "active_block.has_video",
        },
        "crop.top.less.all": {
            "title": later.translate("Actions", "Crop Top -"),
            "key": "Shift+P",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, -1, 0, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.right.more": {
            "title": later.translate("Actions", "Crop Right +"),
            "key": "Alt+U",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, 0, 1, 0),
            "show_if": "active_block.has_video",
        },
        "crop.right.more.all": {
            "title": later.translate("Actions", "Crop Right +"),
            "key": "Shift+Alt+U",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, 0, 1, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.right.less": {
            "title": later.translate("Actions", "Crop Right -"),
            "key": "Alt+I",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, 0, -1, 0),
            "show_if": "active_block.has_video",
        },
        "crop.right.less.all": {
            "title": later.translate("Actions", "Crop Right -"),
            "key": "Shift+Alt+I",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, 0, -1, 0),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.bottom.more": {
            "title": later.translate("Actions", "Crop Bottom +"),
            "key": "Alt+O",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, 0, 0, 1),
            "show_if": "active_block.has_video",
        },
        "crop.bottom.more.all": {
            "title": later.translate("Actions", "Crop Bottom +"),
            "key": "Shift+Alt+O",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, 0, 0, 1),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.bottom.less": {
            "title": later.translate("Actions", "Crop Bottom -"),
            "key": "Alt+P",
            "icon": "empty",
            "func": ("active_block.do", "view.crop", 0, 0, 0, -1),
            "show_if": "active_block.has_video",
        },
        "crop.bottom.less.all": {
            "title": later.translate("Actions", "Crop Bottom -"),
            "key": "Shift+Alt+P",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop", 0, 0, 0, -1),
            "show_if": "video_blocks.any_has_video",
        },
        "crop.from_list": {
            # "16:9 (list)": the shape the video's list says, cut to where
            # nothing is picked
            "title": "%v",
            "keymap_title": later.translate("Crop", "The list's"),
            "value_getter": "active_block.get_list_crop_ratio_title",
            "icon": "empty",
            "func": ("active_block.do", "view.crop_reset"),
            "check_if": "active_block.is_crop_listed",
            "is_choice": True,
            "show_if": "active_block.has_list_crop_ratio",
        },
        "crop.reset": {
            "title": later.translate("Crop", "Off"),
            "keymap_title": later.translate("Actions", "Crop Reset"),
            "key": "Y",
            "icon": "empty",
            "func": ("active_block.do", "view.crop_off"),
            "check_if": "active_block.is_crop_off",
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "crop.reset.all": {
            "title": later.translate("Crop", "Off"),
            "keymap_title": later.translate("Actions", "Crop Reset"),
            "key": "Shift+Y",
            "icon": "empty",
            "func": ("video_blocks.do", "view.crop_off"),
            "show_if": "video_blocks.any_has_video",
        },
        **{
            f"crop.ratio.{ratio_id(ratio)}": {
                "title": ratio,
                "icon": "empty",
                "func": ("active_block.do", "view.set_crop_ratio", ratio),
                "check_if": ("active_block.has_param", "crop_ratio", ratio),
                "is_choice": True,
                "show_if": "active_block.has_video",
            }
            for ratio in CROP_RATIO_PRESETS
        },
        **{
            f"crop.ratio.{ratio_id(ratio)}.all": {
                "title": ratio,
                "icon": "empty",
                "func": ("video_blocks.do", "view.set_crop_ratio", ratio),
                "show_if": "video_blocks.any_has_video",
            }
            for ratio in CROP_RATIO_PRESETS
        },
    }
)
