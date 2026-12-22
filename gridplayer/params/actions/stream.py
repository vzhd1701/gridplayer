"""What a stream has: its quality, reloading, and what it does when the network fails."""

from types import MappingProxyType

from gridplayer.params.static import NetworkRetryMode
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

STREAM_ACTIONS = MappingProxyType(
    {
        "stream.quality": {
            "title": later.translate("Actions", "Stream Quality"),
            "icon": "stream-quality",
            "show_if": "active_block.is_multistream",
            "menu_generator": "active_block.stream_quality_menu",
        },
        "stream.auto_reload": {
            "title": later.fill("{}: %v", later.translate("Actions", "Auto Reload")),
            "keymap_title": later.translate("Actions", "Set Auto Reload"),
            "icon": "reload",
            "func": ("active_block.do", "stream.reload_timer_dialog"),
            "value_getter": ("active_block.ask", "stream.get_reload_timer"),
            "show_if": "active_block.is_live",
        },
        "stream.auto_reload.all": {
            "title": later.translate("Actions", "Auto Reload"),
            "icon": "reload",
            "func": "video_blocks.ask_auto_reload_timer",
            "show_if": "video_blocks.any_is_live",
        },
        "stream.on_network_error.show_error": {
            "title": later.translate("On Network Error", "Show Error"),
            "icon": "error",
            "func": (
                "active_block.do",
                "recovery.set_retry_mode",
                NetworkRetryMode.OFF,
            ),
            "check_if": (
                "active_block.has_param",
                "network_retry_mode",
                NetworkRetryMode.OFF,
            ),
            "is_choice": True,
            "show_if": NOT("active_block.is_playing_file"),
        },
        "stream.on_network_error.retry_times": {
            "title": later.translate("On Network Error", "Reload a Few Times"),
            "icon": "reload",
            "func": (
                "active_block.do",
                "recovery.set_retry_mode",
                NetworkRetryMode.TIMES,
            ),
            "check_if": (
                "active_block.has_param",
                "network_retry_mode",
                NetworkRetryMode.TIMES,
            ),
            "is_choice": True,
            "show_if": NOT("active_block.is_playing_file"),
        },
        "stream.on_network_error.retry_forever": {
            "title": later.translate("On Network Error", "Keep Reloading"),
            "icon": "reload",
            "func": (
                "active_block.do",
                "recovery.set_retry_mode",
                NetworkRetryMode.INFINITE,
            ),
            "check_if": (
                "active_block.has_param",
                "network_retry_mode",
                NetworkRetryMode.INFINITE,
            ),
            "is_choice": True,
            "show_if": NOT("active_block.is_playing_file"),
        },
        "stream.on_network_error.attempts": {
            "title": later.fill("{}: %v", later.translate("Actions", "Attempts")),
            "keymap_title": later.translate("Actions", "Set Attempts"),
            "icon": "empty",
            "func": ("active_block.do", "recovery.retry_times_dialog"),
            "value_getter": ("active_block.ask", "recovery.get_retry_times"),
            "show_if": AND(
                NOT("active_block.is_playing_file"),
                (
                    "active_block.has_param",
                    "network_retry_mode",
                    NetworkRetryMode.TIMES,
                ),
            ),
        },
    }
)
