"""Sound: track, device, delay, channels, volume and effects."""

from types import MappingProxyType

from gridplayer.models.audio_effects import (
    EQ_CUSTOM,
    EQ_OFF,
    EQ_PRESETS,
    Levelling,
    eq_presets,
)
from gridplayer.params.settings_fields import choices
from gridplayer.params.static import VOLUME_MAXIMUMS, AudioChannelMode
from gridplayer.utils import later

# the Maximum Volume menu's items, by their names in the keymap
_VOLUME_MAX_ITEMS = tuple(
    (f"Maximum Volume {percent}%", percent) for percent in VOLUME_MAXIMUMS
)

# the Even Out Volume and Equalizer menus' items, by their names in the keymap
LEVELLING_ITEMS = tuple(
    (f"Even Out Volume - {levelling.name.title()}", levelling)
    for levelling in Levelling
)

EQUALIZER_ITEMS = tuple(
    (f"Equalizer - {preset.replace('_', ' ').title()}", preset)
    for preset in (EQ_OFF, *EQ_PRESETS)
)

AUDIO_ACTIONS = MappingProxyType(
    {
        "Audio Track": {
            "title": later.translate("Actions", "Audio Track"),
            "icon": "track",
            "show_if": "is_active_initialized",
            "menu_generator": "menu_generator_audio_track",
        },
        "Audio Device": {
            "title": later.translate("Actions", "Audio Device"),
            "icon": "audio-device",
            "show_if": "is_active_has_audio",
            "menu_generator": "menu_generator_audio_device",
        },
        "Audio Delay: %v": {
            #: menu item, followed by its value, as "Delay: 120 ms"
            "title": later.fill("{}: %v", later.translate("Actions", "Delay")),
            "keymap_title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": ("active", "audio.delay_dialog"),
            "value_getter": ("active", "audio.get_delay"),
            "show_if": "is_active_has_audio",
        },
        "Audio Delay Set [ALL]": {
            "title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": "all_set_audio_delay",
            "show_if": "is_any_videos_have_audio",
        },
        "Audio Delay Later": {
            "title": later.translate("Actions", "Later"),
            "key": "K",
            "icon": "empty",
            "func": ("active", "audio.delay_increase"),
            "show_if": "is_active_has_audio",
        },
        "Audio Delay Later [ALL]": {
            "title": later.translate("Actions", "Later"),
            "key": "Shift+K",
            "icon": "empty",
            "func": ("all", "audio.delay_increase"),
            "show_if": "is_any_videos_have_audio",
        },
        "Audio Delay Earlier": {
            "title": later.translate("Actions", "Earlier"),
            "key": "J",
            "icon": "empty",
            "func": ("active", "audio.delay_decrease"),
            "show_if": "is_active_has_audio",
        },
        "Audio Delay Earlier [ALL]": {
            "title": later.translate("Actions", "Earlier"),
            "key": "Shift+J",
            "icon": "empty",
            "func": ("all", "audio.delay_decrease"),
            "show_if": "is_any_videos_have_audio",
        },
        "Audio Delay Reset": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("active", "audio.delay_reset"),
            "show_if": "is_active_has_audio",
        },
        "Audio Delay Reset [ALL]": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("all", "audio.delay_reset"),
            "show_if": "is_any_videos_have_audio",
        },
        "Audio Mode - Original": {
            "title": later.translate("Audio Mode", "Original"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.UNSET),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.UNSET,
            ),
            "is_choice": True,
        },
        "Audio Mode - Original [ALL]": {
            "title": later.translate("Audio Mode", "Original"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.UNSET),
        },
        "Audio Mode - Stereo": {
            "title": later.translate("Audio Mode", "Stereo"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.STEREO),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.STEREO,
            ),
            "is_choice": True,
        },
        "Audio Mode - Stereo [ALL]": {
            "title": later.translate("Audio Mode", "Stereo"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.STEREO),
        },
        "Audio Mode - Reverse Stereo": {
            "title": later.translate("Audio Mode", "Reverse Stereo"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.RSTEREO),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.RSTEREO,
            ),
            "is_choice": True,
        },
        "Audio Mode - Reverse Stereo [ALL]": {
            "title": later.translate("Audio Mode", "Reverse Stereo"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.RSTEREO),
        },
        "Audio Mode - Left": {
            "title": later.translate("Audio Mode", "Left"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.LEFT),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.LEFT,
            ),
            "is_choice": True,
        },
        "Audio Mode - Left [ALL]": {
            "title": later.translate("Audio Mode", "Left"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.LEFT),
        },
        "Audio Mode - Right": {
            "title": later.translate("Audio Mode", "Right"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.RIGHT),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.RIGHT,
            ),
            "is_choice": True,
        },
        "Audio Mode - Right [ALL]": {
            "title": later.translate("Audio Mode", "Right"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.RIGHT),
        },
        "Audio Mode - Dolby Surround": {
            "title": later.translate("Audio Mode", "Dolby Surround"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.DOLBYS),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.DOLBYS,
            ),
            "is_choice": True,
        },
        "Audio Mode - Dolby Surround [ALL]": {
            "title": later.translate("Audio Mode", "Dolby Surround"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.DOLBYS),
        },
        "Audio Mode - Headphones": {
            "title": later.translate("Audio Mode", "Headphones"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.HEADPHONES),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.HEADPHONES,
            ),
            "is_choice": True,
        },
        "Audio Mode - Headphones [ALL]": {
            "title": later.translate("Audio Mode", "Headphones"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.HEADPHONES),
        },
        "Audio Mode - Mono": {
            "title": later.translate("Audio Mode", "Mono"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.set_channel_mode", AudioChannelMode.MONO),
            "check_if": (
                "is_active_param_set_to",
                "audio_channel_mode",
                AudioChannelMode.MONO,
            ),
            "is_choice": True,
        },
        "Audio Mode - Mono [ALL]": {
            "title": later.translate("Audio Mode", "Mono"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.MONO),
        },
        "Audio Volume - Increase": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.volume_increase"),
        },
        "Audio Volume - Increase [ALL]": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.volume_increase"),
        },
        "Audio Volume - Decrease": {
            "title": later.translate("Audio Volume", "Decrease Volume"),
            "icon": "volume-decrease",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.volume_decrease"),
        },
        "Audio Volume - Decrease [ALL]": {
            "title": later.translate("Audio Volume", "Decrease Volume"),
            "icon": "volume-decrease",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.volume_decrease"),
        },
        **{
            name: {
                "title": later.choice(choices.volume_maximums, percent),
                "icon": "empty",
                "show_if": "is_active_has_audio",
                "func": ("active", "audio.set_volume_max", percent),
                "check_if": ("is_active_param_set_to", "volume_max", percent),
                "is_choice": True,
            }
            for name, percent in _VOLUME_MAX_ITEMS
        },
        **{
            f"{name} [ALL]": {
                "title": later.choice(choices.volume_maximums, percent),
                "icon": "empty",
                "show_if": "is_any_videos_have_audio",
                "func": ("all", "audio.set_volume_max", percent),
                "check_if": ("is_all_videos_param_set_to", "volume_max", percent),
                "is_choice": True,
            }
            for name, percent in _VOLUME_MAX_ITEMS
        },
        **{
            name: {
                "title": later.choice(choices.levellings, levelling),
                "icon": "empty",
                "show_if": "is_active_has_audio",
                "enable_if": ("is_audio_effect_possible", "levelling"),
                "func": ("active", "audio.set_levelling", levelling),
                "check_if": (
                    "is_active_param_set_to",
                    "audio_effects.levelling",
                    levelling,
                ),
                "is_choice": True,
            }
            for name, levelling in LEVELLING_ITEMS
        },
        **{
            f"{name} [ALL]": {
                "title": later.choice(choices.levellings, levelling),
                "icon": "empty",
                "show_if": "is_any_videos_have_audio",
                "enable_if": ("is_all_audio_effect_possible", "levelling"),
                "func": ("all", "audio.set_levelling", levelling),
                "check_if": (
                    "is_all_videos_param_set_to",
                    "audio_effects.levelling",
                    levelling,
                ),
                "is_choice": True,
            }
            for name, levelling in LEVELLING_ITEMS
        },
        "Night Mode": {
            "title": later.translate("Actions", "Night Mode"),
            "icon": "night-mode",
            "show_if": "is_active_has_audio",
            "enable_if": ("is_audio_effect_possible", "is_night_mode"),
            "func": ("active", "audio.toggle_night_mode"),
            "check_if": ("is_active_param_set_to", "audio_effects.is_night_mode", True),
        },
        "Night Mode On [ALL]": {
            #: a switch turned on
            "title": later.translate("Video Parameters", "On", "switch"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "enable_if": ("is_all_audio_effect_possible", "is_night_mode"),
            "func": ("all", "audio.set_night_mode", True),
            "check_if": (
                "is_all_videos_param_set_to",
                "audio_effects.is_night_mode",
                True,
            ),
            "is_choice": True,
        },
        "Night Mode Off [ALL]": {
            #: a switch turned off
            "title": later.translate("Video Parameters", "Off", "switch"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "enable_if": ("is_all_audio_effect_possible", "is_night_mode"),
            "func": ("all", "audio.set_night_mode", False),
            "check_if": (
                "is_all_videos_param_set_to",
                "audio_effects.is_night_mode",
                False,
            ),
            "is_choice": True,
        },
        **{
            name: {
                "title": later.choice(eq_presets, preset),
                "icon": "empty",
                "show_if": "is_active_has_audio",
                "enable_if": ("is_audio_effect_possible", "eq_preset"),
                "func": ("active", "audio.set_eq_preset", preset),
                "check_if": (
                    "is_active_param_set_to",
                    "audio_effects.eq_preset",
                    preset,
                ),
                "is_choice": True,
            }
            for name, preset in EQUALIZER_ITEMS
        },
        **{
            f"{name} [ALL]": {
                "title": later.choice(eq_presets, preset),
                "icon": "empty",
                "show_if": "is_any_videos_have_audio",
                "enable_if": ("is_all_audio_effect_possible", "eq_preset"),
                "func": ("all", "audio.set_eq_preset", preset),
                "check_if": (
                    "is_all_videos_param_set_to",
                    "audio_effects.eq_preset",
                    preset,
                ),
                "is_choice": True,
            }
            for name, preset in EQUALIZER_ITEMS
        },
        "Equalizer - Custom": {
            "title": later.translate("Equalizer", "Custom…"),
            "keymap_title": later.translate("Actions", "Custom Equalizer"),
            "icon": "empty",
            "show_if": "is_active_has_audio",
            "enable_if": ("is_audio_effect_possible", "eq_preset"),
            "func": "open_equalizer",
            "check_if": (
                "is_active_param_set_to",
                "audio_effects.eq_preset",
                EQ_CUSTOM,
            ),
            "is_choice": True,
        },
        "Equalizer - Custom [ALL]": {
            "title": later.translate("Equalizer", "Custom…"),
            "keymap_title": later.translate("Actions", "Custom Equalizer"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "enable_if": ("is_all_audio_effect_possible", "eq_preset"),
            "func": "open_equalizer_all",
            "check_if": (
                "is_all_videos_param_set_to",
                "audio_effects.eq_preset",
                EQ_CUSTOM,
            ),
            "is_choice": True,
        },
        "Audio Volume - Mute / Unmute": {
            "title": (
                later.translate("Audio Volume", "Mute"),
                later.translate("Audio Volume", "Unmute"),
            ),
            "icon": ("volume-mute", "volume-unmute"),
            "toggle": ("is_active_param_set_to", "is_muted", True),
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.mute_unmute"),
        },
        "Audio Volume - Mute [ALL]": {
            "title": later.translate("Audio Volume", "Mute"),
            "icon": "volume-mute",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_muted", True),
        },
        "Audio Volume - Unmute [ALL]": {
            "title": later.translate("Audio Volume", "Unmute"),
            "icon": "volume-unmute",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_muted", False),
        },
    }
)
