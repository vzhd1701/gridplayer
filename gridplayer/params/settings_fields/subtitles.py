from gridplayer.models.subtitle_style import MARGIN_MAX, MARGIN_MIN, SIZE_MAX, SIZE_MIN
from gridplayer.params.settings_fields import choices
from gridplayer.params.settings_fields.kinds import (
    Applies,
    CheckboxField,
    ColorField,
    ComboField,
    SettingField,
    SpinField,
    When,
)
from gridplayer.params.static import SubtitleOutline
from gridplayer.utils.qt import translate

# the outline colour is worth nothing without an outline to draw
_OUTLINE_DRAWN = (
    SubtitleOutline.THIN,
    SubtitleOutline.NORMAL,
    SubtitleOutline.THICK,
)


SUBTITLE_STYLE_FIELDS: tuple[SettingField, ...] = (
    ComboField(
        settings_key="video_defaults/subtitle_font",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Font"),
        choices=choices.font_families,
    ),
    SpinField(
        settings_key="video_defaults/subtitle_size",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Size"),
        minimum=SIZE_MIN,
        maximum=SIZE_MAX,
        suffix="%",
        tooltip=translate(
            "SettingsDialog",
            "Relative to the usual size, which already scales with the video.",
        ),
    ),
    ColorField(
        settings_key="video_defaults/subtitle_color",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Color"),
    ),
    CheckboxField(
        settings_key="video_defaults/subtitle_bold",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Bold"),
    ),
    ComboField(
        settings_key="video_defaults/subtitle_outline",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Outline"),
        choices=choices.subtitle_outlines,
        buttons=True,
        tooltip=translate(
            "SettingsDialog",
            "Outline around the text. Keeps white text readable on bright pictures.",
        ),
    ),
    ColorField(
        settings_key="video_defaults/subtitle_outline_color",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Color"),
        enabled_when=When("video_defaults/subtitle_outline", _OUTLINE_DRAWN),
    ),
    CheckboxField(
        settings_key="video_defaults/subtitle_shadow",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Shadow"),
    ),
    ColorField(
        settings_key="video_defaults/subtitle_shadow_color",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Color"),
        enabled_when=When("video_defaults/subtitle_shadow"),
    ),
    CheckboxField(
        settings_key="video_defaults/subtitle_background",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Background box"),
        tooltip=translate(
            "SettingsDialog",
            "Draw text on a solid box, readable over any picture.",
        ),
    ),
    ColorField(
        settings_key="video_defaults/subtitle_background_color",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Color"),
        enabled_when=When("video_defaults/subtitle_background"),
    ),
    SpinField(
        settings_key="video_defaults/subtitle_margin",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Raise from bottom"),
        minimum=MARGIN_MIN,
        maximum=MARGIN_MAX,
        special_text=translate("SettingsDialog", "Default"),
        suffix=translate("SettingsDialog", "px"),
        tooltip=translate(
            "SettingsDialog",
            "Distance from the bottom of the picture. Also applies to ASS and SSA"
            " subtitles.",
        ),
    ),
)
