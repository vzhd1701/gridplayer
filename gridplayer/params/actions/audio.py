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

# the Maximum Volume menu's items, by their ids
_VOLUME_MAX_ITEMS = tuple(
    (f"audio.max_volume.{percent}", percent) for percent in VOLUME_MAXIMUMS
)

# the Even Out Volume and Equalizer menus' items, by their ids
LEVELLING_ITEMS = tuple(
    (f"audio.even_out_volume.{levelling.value}", levelling) for levelling in Levelling
)

EQUALIZER_ITEMS = tuple(
    (f"audio.equalizer.{preset}", preset) for preset in (EQ_OFF, *EQ_PRESETS)
)

AUDIO_ACTIONS = MappingProxyType(
    {
        "audio.track": {
            "title": later.translate("Actions", "Audio Track"),
            "icon": "track",
            "show_if": "is_active_initialized",
            "menu_generator": "menu_generator_audio_track",
        },
        "audio.device": {
            "title": later.translate("Actions", "Audio Device"),
            "icon": "audio-device",
            "show_if": "is_active_has_audio",
            "menu_generator": "menu_generator_audio_device",
        },
        "audio.delay.set": {
            #: menu item, followed by its value, as "Delay: 120 ms"
            "title": later.fill("{}: %v", later.translate("Actions", "Delay")),
            "keymap_title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": ("active", "audio.delay_dialog"),
            "value_getter": ("active", "audio.get_delay"),
            "show_if": "is_active_has_audio",
        },
        "audio.delay.set.all": {
            "title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": "all_set_audio_delay",
            "show_if": "is_any_videos_have_audio",
        },
        "audio.delay.later": {
            "title": later.translate("Actions", "Later"),
            "key": "K",
            "icon": "empty",
            "func": ("active", "audio.delay_increase"),
            "show_if": "is_active_has_audio",
        },
        "audio.delay.later.all": {
            "title": later.translate("Actions", "Later"),
            "key": "Shift+K",
            "icon": "empty",
            "func": ("all", "audio.delay_increase"),
            "show_if": "is_any_videos_have_audio",
        },
        "audio.delay.earlier": {
            "title": later.translate("Actions", "Earlier"),
            "key": "J",
            "icon": "empty",
            "func": ("active", "audio.delay_decrease"),
            "show_if": "is_active_has_audio",
        },
        "audio.delay.earlier.all": {
            "title": later.translate("Actions", "Earlier"),
            "key": "Shift+J",
            "icon": "empty",
            "func": ("all", "audio.delay_decrease"),
            "show_if": "is_any_videos_have_audio",
        },
        "audio.delay.reset": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("active", "audio.delay_reset"),
            "show_if": "is_active_has_audio",
        },
        "audio.delay.reset.all": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("all", "audio.delay_reset"),
            "show_if": "is_any_videos_have_audio",
        },
        "audio.mode.original": {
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
        "audio.mode.original.all": {
            "title": later.translate("Audio Mode", "Original"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.UNSET),
        },
        "audio.mode.stereo": {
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
        "audio.mode.stereo.all": {
            "title": later.translate("Audio Mode", "Stereo"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.STEREO),
        },
        "audio.mode.reverse_stereo": {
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
        "audio.mode.reverse_stereo.all": {
            "title": later.translate("Audio Mode", "Reverse Stereo"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.RSTEREO),
        },
        "audio.mode.left": {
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
        "audio.mode.left.all": {
            "title": later.translate("Audio Mode", "Left"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.LEFT),
        },
        "audio.mode.right": {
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
        "audio.mode.right.all": {
            "title": later.translate("Audio Mode", "Right"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.RIGHT),
        },
        "audio.mode.dolby_surround": {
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
        "audio.mode.dolby_surround.all": {
            "title": later.translate("Audio Mode", "Dolby Surround"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.DOLBYS),
        },
        "audio.mode.headphones": {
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
        "audio.mode.headphones.all": {
            "title": later.translate("Audio Mode", "Headphones"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.HEADPHONES),
        },
        "audio.mode.mono": {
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
        "audio.mode.mono.all": {
            "title": later.translate("Audio Mode", "Mono"),
            "icon": "empty",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_channel_mode", AudioChannelMode.MONO),
        },
        "audio.volume.up": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.volume_increase"),
        },
        "audio.volume.up.all": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.volume_increase"),
        },
        "audio.volume.down": {
            "title": later.translate("Audio Volume", "Decrease Volume"),
            "icon": "volume-decrease",
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.volume_decrease"),
        },
        "audio.volume.down.all": {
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
            f"{name}.all": {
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
            f"{name}.all": {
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
        "audio.night_mode": {
            "title": later.translate("Actions", "Night Mode"),
            "icon": "night-mode",
            "show_if": "is_active_has_audio",
            "enable_if": ("is_audio_effect_possible", "is_night_mode"),
            "func": ("active", "audio.toggle_night_mode"),
            "check_if": ("is_active_param_set_to", "audio_effects.is_night_mode", True),
        },
        "audio.night_mode.on.all": {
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
        "audio.night_mode.off.all": {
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
            f"{name}.all": {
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
        "audio.equalizer.custom": {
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
        "audio.equalizer.custom.all": {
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
        "audio.mute_unmute": {
            "title": (
                later.translate("Audio Volume", "Mute"),
                later.translate("Audio Volume", "Unmute"),
            ),
            "icon": ("volume-mute", "volume-unmute"),
            "toggle": ("is_active_param_set_to", "is_muted", True),
            "show_if": "is_active_has_audio",
            "func": ("active", "audio.mute_unmute"),
        },
        "audio.mute.all": {
            "title": later.translate("Audio Volume", "Mute"),
            "icon": "volume-mute",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_muted", True),
        },
        "audio.unmute.all": {
            "title": later.translate("Audio Volume", "Unmute"),
            "icon": "volume-unmute",
            "show_if": "is_any_videos_have_audio",
            "func": ("all", "audio.set_muted", False),
        },
    }
)
