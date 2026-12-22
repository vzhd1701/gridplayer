"""Looping a part of a video."""

from types import MappingProxyType

from gridplayer.utils import later

LOOP_ACTIONS = MappingProxyType(
    {
        "loop.random": {
            "title": later.translate("Actions", "Random Loop"),
            "icon": "loop-random",
            "func": ("active", "loop.toggle_random"),
            "check_if": ("is_active_param_set_to", "is_start_random", True),
            "show_if": "is_active_seekable",
        },
        "loop.random.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("all", "loop.set_random", True),
            "check_if": ("is_all_videos_param_set_to", "is_start_random", True),
            "is_choice": True,
            "show_if": "is_any_videos_seekable",
        },
        "loop.random.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("all", "loop.set_random", False),
            "check_if": ("is_all_videos_param_set_to", "is_start_random", False),
            "is_choice": True,
            "show_if": "is_any_videos_seekable",
        },
        "loop.set_start": {
            "title": later.translate("Actions", "Set Loop Start"),
            "key": ",",
            "icon": "loop-start",
            "func": ("active", "loop.set_start"),
            "show_if": "is_active_seekable",
        },
        "loop.set_start.all": {
            "title": later.translate("Actions", "Set Loop Start"),
            "key": "Shift+,",
            "icon": "loop-start",
            "func": ("all", "loop.set_start"),
            "show_if": "is_any_videos_seekable",
        },
        "loop.set_end": {
            "title": later.translate("Actions", "Set Loop End"),
            "key": ".",
            "icon": "loop-end",
            "func": ("active", "loop.set_end"),
            "show_if": "is_active_seekable",
        },
        "loop.set_end.all": {
            "title": later.translate("Actions", "Set Loop End"),
            "key": "Shift+.",
            "icon": "loop-end",
            "func": ("all", "loop.set_end"),
            "show_if": "is_any_videos_seekable",
        },
        "loop.reset": {
            "title": later.translate("Actions", "Loop Reset"),
            "key": "/",
            "icon": "loop-reset",
            "func": ("active", "loop.reset"),
            "show_if": "is_active_seekable",
        },
        "loop.reset.all": {
            "title": later.translate("Actions", "Loop Reset"),
            "key": "Shift+/",
            "icon": "loop-reset",
            "func": ("all", "loop.reset"),
            "show_if": "is_any_videos_seekable",
        },
        "loop.chapter": {
            "title": later.translate("Actions", "Loop Chapter"),
            "icon": "loop-chapter",
            "func": ("active", "chapters.loop"),
            "show_if": "is_active_has_chapters",
        },
        "loop.chapter.all": {
            "title": later.translate("Actions", "Loop Chapter"),
            "icon": "loop-chapter",
            "func": ("all", "chapters.loop"),
            "show_if": "is_any_videos_have_chapters",
        },
    }
)
