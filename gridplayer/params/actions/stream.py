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
            "show_if": "is_active_multistream",
            "menu_generator": "menu_generator_stream_quality",
        },
        "stream.auto_reload": {
            "title": later.fill("{}: %v", later.translate("Actions", "Auto Reload")),
            "keymap_title": later.translate("Actions", "Set Auto Reload"),
            "icon": "reload",
            "func": ("active", "stream.reload_timer_dialog"),
            "value_getter": ("active", "stream.get_reload_timer"),
            "show_if": "is_active_live",
        },
        "stream.auto_reload.all": {
            "title": later.translate("Actions", "Auto Reload"),
            "icon": "reload",
            "func": "all_set_auto_reload_timer",
            "show_if": "is_any_videos_live",
        },
        "stream.on_network_error.show_error": {
            "title": later.translate("On Network Error", "Show Error"),
            "icon": "error",
            "func": ("active", "recovery.set_retry_mode", NetworkRetryMode.OFF),
            "check_if": (
                "is_active_param_set_to",
                "network_retry_mode",
                NetworkRetryMode.OFF,
            ),
            "is_choice": True,
            "show_if": NOT("is_active_playing_file"),
        },
        "stream.on_network_error.retry_times": {
            "title": later.translate("On Network Error", "Reload a Few Times"),
            "icon": "reload",
            "func": ("active", "recovery.set_retry_mode", NetworkRetryMode.TIMES),
            "check_if": (
                "is_active_param_set_to",
                "network_retry_mode",
                NetworkRetryMode.TIMES,
            ),
            "is_choice": True,
            "show_if": NOT("is_active_playing_file"),
        },
        "stream.on_network_error.retry_forever": {
            "title": later.translate("On Network Error", "Keep Reloading"),
            "icon": "reload",
            "func": ("active", "recovery.set_retry_mode", NetworkRetryMode.INFINITE),
            "check_if": (
                "is_active_param_set_to",
                "network_retry_mode",
                NetworkRetryMode.INFINITE,
            ),
            "is_choice": True,
            "show_if": NOT("is_active_playing_file"),
        },
        "stream.on_network_error.attempts": {
            "title": later.fill("{}: %v", later.translate("Actions", "Attempts")),
            "keymap_title": later.translate("Actions", "Set Attempts"),
            "icon": "empty",
            "func": ("active", "recovery.retry_times_dialog"),
            "value_getter": ("active", "recovery.get_retry_times"),
            "show_if": AND(
                NOT("is_active_playing_file"),
                (
                    "is_active_param_set_to",
                    "network_retry_mode",
                    NetworkRetryMode.TIMES,
                ),
            ),
        },
    }
)
