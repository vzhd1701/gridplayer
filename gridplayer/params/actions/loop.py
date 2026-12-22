"""Looping a part of a video."""

from types import MappingProxyType

from gridplayer.utils import later

LOOP_ACTIONS = MappingProxyType(
    {
        "loop.random": {
            "title": later.translate("Actions", "Random Loop"),
            "icon": "loop-random",
            "func": ("active_block.do", "loop.toggle_random"),
            "check_if": ("active_block.has_param", "is_start_random", True),
            "show_if": "active_block.is_seekable",
        },
        "loop.random.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("video_blocks.do", "loop.set_random", True),
            "check_if": ("video_blocks.all_have_param", "is_start_random", True),
            "is_choice": True,
            "show_if": "video_blocks.any_is_seekable",
        },
        "loop.random.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("video_blocks.do", "loop.set_random", False),
            "check_if": ("video_blocks.all_have_param", "is_start_random", False),
            "is_choice": True,
            "show_if": "video_blocks.any_is_seekable",
        },
        "loop.set_start": {
            "title": later.translate("Actions", "Set Loop Start"),
            "key": ",",
            "icon": "loop-start",
            "func": ("active_block.do", "loop.set_start"),
            "show_if": "active_block.is_seekable",
        },
        "loop.set_start.all": {
            "title": later.translate("Actions", "Set Loop Start"),
            "key": "Shift+,",
            "icon": "loop-start",
            "func": ("video_blocks.do", "loop.set_start"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "loop.set_end": {
            "title": later.translate("Actions", "Set Loop End"),
            "key": ".",
            "icon": "loop-end",
            "func": ("active_block.do", "loop.set_end"),
            "show_if": "active_block.is_seekable",
        },
        "loop.set_end.all": {
            "title": later.translate("Actions", "Set Loop End"),
            "key": "Shift+.",
            "icon": "loop-end",
            "func": ("video_blocks.do", "loop.set_end"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "loop.reset": {
            "title": later.translate("Actions", "Loop Reset"),
            "key": "/",
            "icon": "loop-reset",
            "func": ("active_block.do", "loop.reset"),
            "show_if": "active_block.is_seekable",
        },
        "loop.reset.all": {
            "title": later.translate("Actions", "Loop Reset"),
            "key": "Shift+/",
            "icon": "loop-reset",
            "func": ("video_blocks.do", "loop.reset"),
            "show_if": "video_blocks.any_is_seekable",
        },
        "loop.chapter": {
            "title": later.translate("Actions", "Loop Chapter"),
            "icon": "loop-chapter",
            "func": ("active_block.do", "chapters.loop"),
            "show_if": "active_block.has_chapters",
        },
        "loop.chapter.all": {
            "title": later.translate("Actions", "Loop Chapter"),
            "icon": "loop-chapter",
            "func": ("video_blocks.do", "chapters.loop"),
            "show_if": "video_blocks.any_has_chapters",
        },
    }
)
