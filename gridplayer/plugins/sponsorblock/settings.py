from functools import partial
from types import MappingProxyType

from gridplayer.params.settings_fields.kinds import (
    CheckboxField,
    ComboField,
    Page,
    Section,
    SettingField,
    When,
)
from gridplayer.plugins.sponsorblock.categories import (
    CATEGORY_COLORS,
    ENABLED_SETTING,
    SponsorBlockMode,
    allowed_modes,
    category_name,
    category_setting,
)
from gridplayer.utils.qt import translate

SPONSORBLOCK_URL = "https://sponsor.ajay.app/"

# Off until asked for: every YouTube video played would otherwise be
# looked up on a server that is neither YouTube nor ours. Only sponsors
# are skipped out of the box, as in the extension; the plugs and the
# reminders are only marked.
DEFAULTS = MappingProxyType(
    {
        "sponsorblock/enabled": False,
        "sponsorblock/sponsor": SponsorBlockMode.SKIP,
        "sponsorblock/selfpromo": SponsorBlockMode.SHOW,
        "sponsorblock/interaction": SponsorBlockMode.SHOW,
        "sponsorblock/intro": SponsorBlockMode.OFF,
        "sponsorblock/outro": SponsorBlockMode.OFF,
        "sponsorblock/preview": SponsorBlockMode.OFF,
        "sponsorblock/hook": SponsorBlockMode.OFF,
        "sponsorblock/filler": SponsorBlockMode.OFF,
        "sponsorblock/music_offtopic": SponsorBlockMode.OFF,
        "sponsorblock/poi_highlight": SponsorBlockMode.SHOW,
    }
)


def _mode_names(allowed: tuple[SponsorBlockMode, ...]) -> dict:
    names = {
        SponsorBlockMode.SKIP: translate("SettingsDialog", "Skip"),
        SponsorBlockMode.SHOW: translate("SettingsDialog", "Show in seek bar"),
        SponsorBlockMode.OFF: translate("SettingsDialog", "Disabled"),
    }

    return {mode: names[mode] for mode in allowed}


# a row for each category there is, from the one list the seek bar goes by
# too, so that a category is added in one place
FIELDS: tuple[SettingField, ...] = (
    CheckboxField(
        settings_key=ENABLED_SETTING,
        label=translate("SettingsDialog", "Use SponsorBlock on YouTube videos"),
    ),
    *(
        ComboField(
            settings_key=category_setting(category),
            label=category_name(category),
            swatch=color,
            choices=partial(_mode_names, allowed_modes(category)),
            enabled_when=When(ENABLED_SETTING),
        )
        for category, color in CATEGORY_COLORS.items()
    ),
)

PAGE = Page(
    "sponsorblock",
    "SponsorBlock",
    "sponsorblock/enabled",
    Section(
        translate("SettingsDialog", "Categories"),
        *(category_setting(category) for category in CATEGORY_COLORS),
    ),
    note=translate(
        "SettingsDialog",
        '<p>Every YouTube video you play is checked on SponsorBlock, where viewers mark sponsors, self-promotion and similar segments. Only a short prefix of a hash of the video\'s ID is sent.</p><p>Segments from <a href="{URL}">SponsorBlock</a>, under CC BY-NC-SA 4.0.</p>',
    ).format(URL=SPONSORBLOCK_URL),
    icon="page-sponsorblock",
)
