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
            "show_if": "active_block.is_initialized",
            "menu_generator": "active_block.audio_track_menu",
        },
        "audio.device": {
            "title": later.translate("Actions", "Audio Device"),
            "icon": "audio-device",
            "show_if": "active_block.has_audio",
            "menu_generator": "active_block.audio_device_menu",
        },
        "audio.delay.set": {
            #: menu item, followed by its value, as "Delay: 120 ms"
            "title": later.fill("{}: %v", later.translate("Actions", "Delay")),
            "keymap_title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": ("active_block.do", "audio.delay_dialog"),
            "value_getter": ("active_block.ask", "audio.get_delay"),
            "show_if": "active_block.has_audio",
        },
        "audio.delay.set.all": {
            "title": later.translate("Actions", "Set Delay"),
            "icon": "empty",
            "func": "video_blocks.ask_audio_delay",
            "show_if": "video_blocks.any_has_audio",
        },
        "audio.delay.later": {
            "title": later.translate("Actions", "Later"),
            "key": "K",
            "icon": "empty",
            "func": ("active_block.do", "audio.delay_increase"),
            "show_if": "active_block.has_audio",
        },
        "audio.delay.later.all": {
            "title": later.translate("Actions", "Later"),
            "key": "Shift+K",
            "icon": "empty",
            "func": ("video_blocks.do", "audio.delay_increase"),
            "show_if": "video_blocks.any_has_audio",
        },
        "audio.delay.earlier": {
            "title": later.translate("Actions", "Earlier"),
            "key": "J",
            "icon": "empty",
            "func": ("active_block.do", "audio.delay_decrease"),
            "show_if": "active_block.has_audio",
        },
        "audio.delay.earlier.all": {
            "title": later.translate("Actions", "Earlier"),
            "key": "Shift+J",
            "icon": "empty",
            "func": ("video_blocks.do", "audio.delay_decrease"),
            "show_if": "video_blocks.any_has_audio",
        },
        "audio.delay.reset": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("active_block.do", "audio.delay_reset"),
            "show_if": "active_block.has_audio",
        },
        "audio.delay.reset.all": {
            "title": later.translate("Actions", "Reset"),
            "icon": "empty",
            "func": ("video_blocks.do", "audio.delay_reset"),
            "show_if": "video_blocks.any_has_audio",
        },
        "audio.mode.original": {
            "title": later.translate("Audio Mode", "Original"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.UNSET,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.UNSET,
            ),
            "is_choice": True,
        },
        "audio.mode.original.all": {
            "title": later.translate("Audio Mode", "Original"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.UNSET,
            ),
        },
        "audio.mode.stereo": {
            "title": later.translate("Audio Mode", "Stereo"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.STEREO,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.STEREO,
            ),
            "is_choice": True,
        },
        "audio.mode.stereo.all": {
            "title": later.translate("Audio Mode", "Stereo"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.STEREO,
            ),
        },
        "audio.mode.reverse_stereo": {
            "title": later.translate("Audio Mode", "Reverse Stereo"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.RSTEREO,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.RSTEREO,
            ),
            "is_choice": True,
        },
        "audio.mode.reverse_stereo.all": {
            "title": later.translate("Audio Mode", "Reverse Stereo"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.RSTEREO,
            ),
        },
        "audio.mode.left": {
            "title": later.translate("Audio Mode", "Left"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.LEFT,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.LEFT,
            ),
            "is_choice": True,
        },
        "audio.mode.left.all": {
            "title": later.translate("Audio Mode", "Left"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.LEFT,
            ),
        },
        "audio.mode.right": {
            "title": later.translate("Audio Mode", "Right"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.RIGHT,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.RIGHT,
            ),
            "is_choice": True,
        },
        "audio.mode.right.all": {
            "title": later.translate("Audio Mode", "Right"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.RIGHT,
            ),
        },
        "audio.mode.dolby_surround": {
            "title": later.translate("Audio Mode", "Dolby Surround"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.DOLBYS,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.DOLBYS,
            ),
            "is_choice": True,
        },
        "audio.mode.dolby_surround.all": {
            "title": later.translate("Audio Mode", "Dolby Surround"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.DOLBYS,
            ),
        },
        "audio.mode.headphones": {
            "title": later.translate("Audio Mode", "Headphones"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.HEADPHONES,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.HEADPHONES,
            ),
            "is_choice": True,
        },
        "audio.mode.headphones.all": {
            "title": later.translate("Audio Mode", "Headphones"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.HEADPHONES,
            ),
        },
        "audio.mode.mono": {
            "title": later.translate("Audio Mode", "Mono"),
            "icon": "empty",
            "show_if": "active_block.has_audio",
            "func": (
                "active_block.do",
                "audio.set_channel_mode",
                AudioChannelMode.MONO,
            ),
            "check_if": (
                "active_block.has_param",
                "audio_channel_mode",
                AudioChannelMode.MONO,
            ),
            "is_choice": True,
        },
        "audio.mode.mono.all": {
            "title": later.translate("Audio Mode", "Mono"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "func": (
                "video_blocks.do",
                "audio.set_channel_mode",
                AudioChannelMode.MONO,
            ),
        },
        "audio.volume.up": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "active_block.has_audio",
            "func": ("active_block.do", "audio.volume_increase"),
        },
        "audio.volume.up.all": {
            "title": later.translate("Audio Volume", "Increase Volume"),
            "icon": "volume-increase",
            "show_if": "video_blocks.any_has_audio",
            "func": ("video_blocks.do", "audio.volume_increase"),
        },
        "audio.volume.down": {
            "title": later.translate("Audio Volume", "Decrease Volume"),
            "icon": "volume-decrease",
            "show_if": "active_block.has_audio",
            "func": ("active_block.do", "audio.volume_decrease"),
        },
        "audio.volume.down.all": {
            "title": later.translate("Audio Volume", "Decrease Volume"),
            "icon": "volume-decrease",
            "show_if": "video_blocks.any_has_audio",
            "func": ("video_blocks.do", "audio.volume_decrease"),
        },
        **{
            name: {
                "title": later.choice(choices.volume_maximums, percent),
                "icon": "empty",
                "show_if": "active_block.has_audio",
                "func": ("active_block.do", "audio.set_volume_max", percent),
                "check_if": ("active_block.has_param", "volume_max", percent),
                "is_choice": True,
            }
            for name, percent in _VOLUME_MAX_ITEMS
        },
        **{
            f"{name}.all": {
                "title": later.choice(choices.volume_maximums, percent),
                "icon": "empty",
                "show_if": "video_blocks.any_has_audio",
                "func": ("video_blocks.do", "audio.set_volume_max", percent),
                "check_if": ("video_blocks.all_have_param", "volume_max", percent),
                "is_choice": True,
            }
            for name, percent in _VOLUME_MAX_ITEMS
        },
        **{
            name: {
                "title": later.choice(choices.levellings, levelling),
                "icon": "empty",
                "show_if": "active_block.has_audio",
                "enable_if": ("active_block.can_have_audio_effect", "levelling"),
                "func": ("active_block.do", "audio.set_levelling", levelling),
                "check_if": (
                    "active_block.has_param",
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
                "show_if": "video_blocks.any_has_audio",
                "enable_if": ("video_blocks.can_all_have_audio_effect", "levelling"),
                "func": ("video_blocks.do", "audio.set_levelling", levelling),
                "check_if": (
                    "video_blocks.all_have_param",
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
            "show_if": "active_block.has_audio",
            "enable_if": ("active_block.can_have_audio_effect", "is_night_mode"),
            "func": ("active_block.do", "audio.toggle_night_mode"),
            "check_if": ("active_block.has_param", "audio_effects.is_night_mode", True),
        },
        "audio.night_mode.on.all": {
            #: a switch turned on
            "title": later.translate("Video Parameters", "On", "switch"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "enable_if": ("video_blocks.can_all_have_audio_effect", "is_night_mode"),
            "func": ("video_blocks.do", "audio.set_night_mode", True),
            "check_if": (
                "video_blocks.all_have_param",
                "audio_effects.is_night_mode",
                True,
            ),
            "is_choice": True,
        },
        "audio.night_mode.off.all": {
            #: a switch turned off
            "title": later.translate("Video Parameters", "Off", "switch"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "enable_if": ("video_blocks.can_all_have_audio_effect", "is_night_mode"),
            "func": ("video_blocks.do", "audio.set_night_mode", False),
            "check_if": (
                "video_blocks.all_have_param",
                "audio_effects.is_night_mode",
                False,
            ),
            "is_choice": True,
        },
        **{
            name: {
                "title": later.choice(eq_presets, preset),
                "icon": "empty",
                "show_if": "active_block.has_audio",
                "enable_if": ("active_block.can_have_audio_effect", "eq_preset"),
                "func": ("active_block.do", "audio.set_eq_preset", preset),
                "check_if": (
                    "active_block.has_param",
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
                "show_if": "video_blocks.any_has_audio",
                "enable_if": ("video_blocks.can_all_have_audio_effect", "eq_preset"),
                "func": ("video_blocks.do", "audio.set_eq_preset", preset),
                "check_if": (
                    "video_blocks.all_have_param",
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
            "show_if": "active_block.has_audio",
            "enable_if": ("active_block.can_have_audio_effect", "eq_preset"),
            "func": "video_parameters.open_equalizer",
            "check_if": (
                "active_block.has_param",
                "audio_effects.eq_preset",
                EQ_CUSTOM,
            ),
            "is_choice": True,
        },
        "audio.equalizer.custom.all": {
            "title": later.translate("Equalizer", "Custom…"),
            "keymap_title": later.translate("Actions", "Custom Equalizer"),
            "icon": "empty",
            "show_if": "video_blocks.any_has_audio",
            "enable_if": ("video_blocks.can_all_have_audio_effect", "eq_preset"),
            "func": "video_parameters.open_equalizer_all",
            "check_if": (
                "video_blocks.all_have_param",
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
            "toggle": ("active_block.has_param", "is_muted", True),
            "show_if": "active_block.has_audio",
            "func": ("active_block.do", "audio.mute_unmute"),
        },
        "audio.mute.all": {
            "title": later.translate("Audio Volume", "Mute"),
            "icon": "volume-mute",
            "show_if": "video_blocks.any_has_audio",
            "func": ("video_blocks.do", "audio.set_muted", True),
        },
        "audio.unmute.all": {
            "title": later.translate("Audio Volume", "Unmute"),
            "icon": "volume-unmute",
            "show_if": "video_blocks.any_has_audio",
            "func": ("video_blocks.do", "audio.set_muted", False),
        },
    }
)
