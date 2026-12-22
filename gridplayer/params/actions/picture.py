"""The picture itself: turned or flipped, deinterlaced, brightness and the rest."""

from types import MappingProxyType

from gridplayer.params.static import (
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from gridplayer.utils import later

PICTURE_ACTIONS = MappingProxyType(
    {
        "picture.transform.rotate_90": {
            "title": later.translate("Transform", "Rotate 90"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.ROTATE_90),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.ROTATE_90,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.rotate_90.all": {
            "title": later.translate("Transform", "Rotate 90"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.ROTATE_90),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.rotate_180": {
            "title": later.translate("Transform", "Rotate 180"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.ROTATE_180),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.ROTATE_180,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.rotate_180.all": {
            "title": later.translate("Transform", "Rotate 180"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.ROTATE_180),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.rotate_270": {
            "title": later.translate("Transform", "Rotate 270"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.ROTATE_270),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.ROTATE_270,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.rotate_270.all": {
            "title": later.translate("Transform", "Rotate 270"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.ROTATE_270),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.flip_horizontally": {
            "title": later.translate("Transform", "Flip Horizontally"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.HFLIP),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.HFLIP,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.flip_horizontally.all": {
            "title": later.translate("Transform", "Flip Horizontally"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.HFLIP),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.flip_vertically": {
            "title": later.translate("Transform", "Flip Vertically"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.VFLIP),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.VFLIP,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.flip_vertically.all": {
            "title": later.translate("Transform", "Flip Vertically"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.VFLIP),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.transpose": {
            "title": later.translate("Transform", "Transpose"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.TRANSPOSE),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.TRANSPOSE,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.transpose.all": {
            "title": later.translate("Transform", "Transpose"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.TRANSPOSE),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.anti_transpose": {
            "title": later.translate("Transform", "Anti-transpose"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.ANTITRANSPOSE),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.ANTITRANSPOSE,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.anti_transpose.all": {
            "title": later.translate("Transform", "Anti-transpose"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.ANTITRANSPOSE),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.transform.none": {
            "title": later.translate("Transform", "No Transform"),
            "icon": "empty",
            "func": ("active_block.do", "set_transform", VideoTransform.NONE),
            "check_if": (
                "active_block.has_param",
                "transform",
                VideoTransform.NONE,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.transform.none.all": {
            "title": later.translate("Transform", "No Transform"),
            "icon": "empty",
            "func": ("video_blocks.do", "set_transform", VideoTransform.NONE),
            "show_if": "video_blocks.any_has_video",
        },
        "picture.deinterlace.auto": {
            "title": later.translate("Deinterlace", "Automatic"),
            "icon": "empty",
            "func": ("active_block.do", "set_deinterlace", VideoDeinterlace.AUTO),
            "check_if": (
                "active_block.has_param",
                "deinterlace",
                VideoDeinterlace.AUTO,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace.on": {
            "title": later.translate("Deinterlace", "On"),
            "icon": "empty",
            "func": ("active_block.do", "set_deinterlace", VideoDeinterlace.ON),
            "check_if": (
                "active_block.has_param",
                "deinterlace",
                VideoDeinterlace.ON,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace.off": {
            "title": later.translate("Deinterlace", "Off"),
            "icon": "empty",
            "func": ("active_block.do", "set_deinterlace", VideoDeinterlace.OFF),
            "check_if": (
                "active_block.has_param",
                "deinterlace",
                VideoDeinterlace.OFF,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.auto": {
            "title": later.translate("Deinterlace Mode", "Auto"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.AUTO,
            ),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.AUTO,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.discard": {
            "title": later.translate("Deinterlace Mode", "Discard"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.DISCARD,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.DISCARD),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.DISCARD,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.blend": {
            "title": later.translate("Deinterlace Mode", "Blend"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.BLEND,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.BLEND),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.BLEND,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.mean": {
            "title": later.translate("Deinterlace Mode", "Mean"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.MEAN,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.MEAN),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.MEAN,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.bob": {
            "title": later.translate("Deinterlace Mode", "Bob"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.BOB,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.BOB),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.BOB,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.linear": {
            "title": later.translate("Deinterlace Mode", "Linear"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.LINEAR,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.LINEAR),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.LINEAR,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.x": {
            "title": later.translate("Deinterlace Mode", "X"),
            "icon": "empty",
            "func": ("active_block.do", "set_deinterlace_mode", VideoDeinterlaceMode.X),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.X),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.X,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.yadif": {
            "title": later.translate("Deinterlace Mode", "Yadif"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.YADIF,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.YADIF),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.YADIF,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.yadif_2x": {
            "title": later.translate("Deinterlace Mode", "Yadif (2x)"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.YADIF2X,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.YADIF2X),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.YADIF2X,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.phosphor": {
            "title": later.translate("Deinterlace Mode", "Phosphor"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.PHOSPHOR,
            ),
            "enable_if": (
                "active_block.can_deinterlace",
                VideoDeinterlaceMode.PHOSPHOR,
            ),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.PHOSPHOR,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.deinterlace_mode.ivtc": {
            "title": later.translate("Deinterlace Mode", "Film NTSC (IVTC)"),
            "icon": "empty",
            "func": (
                "active_block.do",
                "set_deinterlace_mode",
                VideoDeinterlaceMode.IVTC,
            ),
            "enable_if": ("active_block.can_deinterlace", VideoDeinterlaceMode.IVTC),
            "check_if": (
                "active_block.has_param",
                "deinterlace_mode",
                VideoDeinterlaceMode.IVTC,
            ),
            "is_choice": True,
            "show_if": "active_block.has_video",
        },
        "picture.parameters": {
            #: menu item: opens the window with the video's settings
            "title": later.translate("Actions", "Parameters"),
            "icon": "video-parameters",
            "func": "video_parameters.open",
        },
        "picture.parameters.all": {
            #: menu item: opens the window with the video's settings
            "title": later.translate("Actions", "Parameters"),
            "icon": "video-parameters",
            "func": "video_parameters.open_all",
            "show_if": "video_blocks.any_has_video",
        },
        "picture.brightness.up": {
            #: menu item: the video's picture made a step brighter
            "title": later.translate("Actions", "Brighter"),
            "keymap_title": later.translate("Actions", "Brightness Up"),
            "icon": "empty",
            "func": ("active_block.do", "picture.step", "brightness", 1),
            "show_if": "active_block.has_video",
        },
        "picture.brightness.down": {
            #: menu item: the video's picture made a step darker
            "title": later.translate("Actions", "Darker"),
            "keymap_title": later.translate("Actions", "Brightness Down"),
            "icon": "empty",
            "func": ("active_block.do", "picture.step", "brightness", -1),
            "show_if": "active_block.has_video",
        },
        "picture.contrast.up": {
            "title": later.translate("Actions", "More Contrast"),
            "keymap_title": later.translate("Actions", "Contrast Up"),
            "icon": "empty",
            "func": ("active_block.do", "picture.step", "contrast", 1),
            "show_if": "active_block.has_video",
        },
        "picture.contrast.down": {
            "title": later.translate("Actions", "Less Contrast"),
            "keymap_title": later.translate("Actions", "Contrast Down"),
            "icon": "empty",
            "func": ("active_block.do", "picture.step", "contrast", -1),
            "show_if": "active_block.has_video",
        },
        "picture.effect.invert": {
            #: an effect: the picture's colours turned to their opposites
            "title": later.translate("Video Parameters", "Invert"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "invert"),
            "check_if": ("video_parameters.active_has_effect", "invert"),
            "enable_if": ("video_parameters.can_active_have_effect", "invert"),
            "show_if": "active_block.has_video",
        },
        "picture.effect.grayscale": {
            "title": later.translate("Video Parameters", "Grayscale"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "grayscale"),
            "check_if": ("video_parameters.active_has_effect", "grayscale"),
            "enable_if": ("video_parameters.can_active_have_effect", "grayscale"),
            "show_if": "active_block.has_video",
        },
        "picture.effect.sepia": {
            "title": later.translate("Video Parameters", "Sepia"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "sepia"),
            "check_if": ("video_parameters.active_has_effect", "sepia"),
            "enable_if": ("video_parameters.can_active_have_effect", "sepia"),
            "show_if": "active_block.has_video",
        },
        "picture.effect.posterize": {
            #: an effect: the picture in a few flat colours
            "title": later.translate("Video Parameters", "Posterize"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "posterize"),
            "check_if": ("video_parameters.active_has_effect", "posterize"),
            "enable_if": ("video_parameters.can_active_have_effect", "posterize"),
            "show_if": "active_block.has_video",
        },
        "picture.effect.sharpen": {
            #: an effect: the picture's edges made crisper
            "title": later.translate("Video Parameters", "Sharpen"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "sharpen"),
            "check_if": ("video_parameters.active_has_effect", "sharpen"),
            "enable_if": ("video_parameters.can_active_have_effect", "sharpen"),
            "show_if": "active_block.has_video",
        },
        "picture.effect.grain": {
            #: an effect: fine noise over the picture, as film has
            "title": later.translate("Video Parameters", "Grain"),
            "icon": "empty",
            "func": ("active_block.do", "picture.toggle", "grain"),
            "check_if": ("video_parameters.active_has_effect", "grain"),
            "enable_if": ("video_parameters.can_active_have_effect", "grain"),
            "show_if": "active_block.has_video",
        },
        "picture.reset": {
            "title": later.translate("Actions", "Reset Picture"),
            "icon": "reset",
            "func": ("active_block.do", "picture.reset"),
            "show_if": "active_block.has_video",
            "enable_if": "video_parameters.active_has_changed_picture",
        },
        "picture.reset.all": {
            "title": later.translate("Actions", "Reset Picture"),
            "icon": "reset",
            "func": "video_parameters.reset_all_pictures",
            "show_if": "video_blocks.any_has_video",
            "enable_if": "video_parameters.any_has_changed_picture",
        },
    }
)
