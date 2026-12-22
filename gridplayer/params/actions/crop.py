"""A video's crop and aspect ratio."""

from types import MappingProxyType

from gridplayer.params.static import ASPECT_RATIO_PRESETS, CROP_RATIO_PRESETS
from gridplayer.utils import later

CROP_ACTIONS = MappingProxyType(
    {
        "Set Crop": {
            "title": later.translate("Crop", "Custom…"),
            "keymap_title": later.translate("Actions", "Set Crop"),
            "icon": "empty",
            "func": "open_video_view",
            "check_if": "is_active_crop_custom",
            "is_choice": True,
            "show_if": "is_active_has_video",
        },
        "Crop Left +": {
            "title": later.translate("Actions", "Crop Left +"),
            "key": "U",
            "icon": "empty",
            "func": ("active", "view.crop", 1, 0, 0, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Left + [ALL]": {
            "title": later.translate("Actions", "Crop Left +"),
            "key": "Shift+U",
            "icon": "empty",
            "func": ("all", "view.crop", 1, 0, 0, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Left -": {
            "title": later.translate("Actions", "Crop Left -"),
            "key": "I",
            "icon": "empty",
            "func": ("active", "view.crop", -1, 0, 0, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Left - [ALL]": {
            "title": later.translate("Actions", "Crop Left -"),
            "key": "Shift+I",
            "icon": "empty",
            "func": ("all", "view.crop", -1, 0, 0, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Top +": {
            "title": later.translate("Actions", "Crop Top +"),
            "key": "O",
            "icon": "empty",
            "func": ("active", "view.crop", 0, 1, 0, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Top + [ALL]": {
            "title": later.translate("Actions", "Crop Top +"),
            "key": "Shift+O",
            "icon": "empty",
            "func": ("all", "view.crop", 0, 1, 0, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Top -": {
            "title": later.translate("Actions", "Crop Top -"),
            "key": "P",
            "icon": "empty",
            "func": ("active", "view.crop", 0, -1, 0, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Top - [ALL]": {
            "title": later.translate("Actions", "Crop Top -"),
            "key": "Shift+P",
            "icon": "empty",
            "func": ("all", "view.crop", 0, -1, 0, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Right +": {
            "title": later.translate("Actions", "Crop Right +"),
            "key": "Alt+U",
            "icon": "empty",
            "func": ("active", "view.crop", 0, 0, 1, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Right + [ALL]": {
            "title": later.translate("Actions", "Crop Right +"),
            "key": "Shift+Alt+U",
            "icon": "empty",
            "func": ("all", "view.crop", 0, 0, 1, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Right -": {
            "title": later.translate("Actions", "Crop Right -"),
            "key": "Alt+I",
            "icon": "empty",
            "func": ("active", "view.crop", 0, 0, -1, 0),
            "show_if": "is_active_has_video",
        },
        "Crop Right - [ALL]": {
            "title": later.translate("Actions", "Crop Right -"),
            "key": "Shift+Alt+I",
            "icon": "empty",
            "func": ("all", "view.crop", 0, 0, -1, 0),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Bottom +": {
            "title": later.translate("Actions", "Crop Bottom +"),
            "key": "Alt+O",
            "icon": "empty",
            "func": ("active", "view.crop", 0, 0, 0, 1),
            "show_if": "is_active_has_video",
        },
        "Crop Bottom + [ALL]": {
            "title": later.translate("Actions", "Crop Bottom +"),
            "key": "Shift+Alt+O",
            "icon": "empty",
            "func": ("all", "view.crop", 0, 0, 0, 1),
            "show_if": "is_any_videos_have_video",
        },
        "Crop Bottom -": {
            "title": later.translate("Actions", "Crop Bottom -"),
            "key": "Alt+P",
            "icon": "empty",
            "func": ("active", "view.crop", 0, 0, 0, -1),
            "show_if": "is_active_has_video",
        },
        "Crop Bottom - [ALL]": {
            "title": later.translate("Actions", "Crop Bottom -"),
            "key": "Shift+Alt+P",
            "icon": "empty",
            "func": ("all", "view.crop", 0, 0, 0, -1),
            "show_if": "is_any_videos_have_video",
        },
        "Crop List": {
            # "16:9 (list)": the shape the video's list says, cut to where
            # nothing is picked
            "title": "%v",
            "keymap_title": later.translate("Crop", "The list's"),
            "value_getter": "active_list_crop_ratio_title",
            "icon": "empty",
            "func": ("active", "view.crop_reset"),
            "check_if": "is_active_crop_listed",
            "is_choice": True,
            "show_if": "is_active_list_crop_ratio",
        },
        "Crop Reset": {
            "title": later.translate("Crop", "Off"),
            "keymap_title": later.translate("Actions", "Crop Reset"),
            "key": "Y",
            "icon": "empty",
            "func": ("active", "view.crop_off"),
            "check_if": "is_active_crop_off",
            "is_choice": True,
            "show_if": "is_active_has_video",
        },
        "Crop Reset [ALL]": {
            "title": later.translate("Crop", "Off"),
            "keymap_title": later.translate("Actions", "Crop Reset"),
            "key": "Shift+Y",
            "icon": "empty",
            "func": ("all", "view.crop_off"),
            "show_if": "is_any_videos_have_video",
        },
        **{
            f"Crop {ratio}": {
                "title": ratio,
                "icon": "empty",
                "func": ("active", "view.set_crop_ratio", ratio),
                "check_if": ("is_active_param_set_to", "crop_ratio", ratio),
                "is_choice": True,
                "show_if": "is_active_has_video",
            }
            for ratio in CROP_RATIO_PRESETS
        },
        **{
            f"Crop {ratio} [ALL]": {
                "title": ratio,
                "icon": "empty",
                "func": ("all", "view.set_crop_ratio", ratio),
                "show_if": "is_any_videos_have_video",
            }
            for ratio in CROP_RATIO_PRESETS
        },
        "Aspect Ratio List": {
            # "4:3 (list)": the shape the video's list says, shown where
            # nothing is picked
            "title": "%v",
            "keymap_title": later.translate("Aspect Ratio", "The list's"),
            "value_getter": "active_list_aspect_ratio_title",
            "icon": "empty",
            "func": ("active", "view.set_aspect_ratio", ""),
            "check_if": ("is_active_param_set_to", "aspect_ratio", ""),
            "is_choice": True,
            "show_if": "is_active_list_aspect_ratio",
        },
        "Aspect Ratio Default": {
            "title": later.translate("Aspect Ratio", "Default"),
            "icon": "empty",
            "func": ("active", "view.set_aspect_ratio_own"),
            "check_if": "is_active_aspect_ratio_default",
            "is_choice": True,
            "show_if": "is_active_has_video",
        },
        "Aspect Ratio Default [ALL]": {
            "title": later.translate("Aspect Ratio", "Default"),
            "icon": "empty",
            "func": ("all", "view.set_aspect_ratio_own"),
            "show_if": "is_any_videos_have_video",
        },
        **{
            f"Aspect Ratio {ratio}": {
                "title": ratio,
                "icon": "empty",
                "func": ("active", "view.set_aspect_ratio", ratio),
                "check_if": ("is_active_param_set_to", "aspect_ratio", ratio),
                "is_choice": True,
                "show_if": "is_active_has_video",
            }
            for ratio in ASPECT_RATIO_PRESETS
        },
        **{
            f"Aspect Ratio {ratio} [ALL]": {
                "title": ratio,
                "icon": "empty",
                "func": ("all", "view.set_aspect_ratio", ratio),
                "show_if": "is_any_videos_have_video",
            }
            for ratio in ASPECT_RATIO_PRESETS
        },
    }
)
