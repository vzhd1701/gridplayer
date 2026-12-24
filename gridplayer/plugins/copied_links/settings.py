from types import MappingProxyType

from gridplayer.params.settings_fields.kinds import (
    TEXTS_SEPARATOR,
    CheckboxField,
    Indented,
    SettingField,
    TextListField,
    When,
)
from gridplayer.plugins.copied_links.links import clean_site, is_site
from gridplayer.utils.qt import translate

# yt-dlp's own list of sites won't do: it takes news stories, shops and any
# Reddit post for videos
SITES = (
    "youtube.com",
    "youtu.be",
    "twitch.tv",
    "vimeo.com",
    "dailymotion.com",
    "dai.ly",
    "tiktok.com",
    "kick.com",
    "bilibili.com",
    "b23.tv",
)

DEFAULTS = MappingProxyType(
    {
        "copied_links/files": True,
        "copied_links/from_sites": True,
        "copied_links/sites": TEXTS_SEPARATOR.join(SITES),
        "copied_links/paths": False,
        "copied_links/network_paths": False,
    }
)

FIELDS: tuple[SettingField, ...] = (
    CheckboxField(
        settings_key="copied_links/files",
        label=translate("SettingsDialog", "Links to video files and streams"),
        tooltip=translate(
            "SettingsDialog",
            "Links that end in .mp4, .mkv, .m3u8 and the like, and rtsp and rtmp links.",
        ),
    ),
    CheckboxField(
        settings_key="copied_links/from_sites",
        label=translate("SettingsDialog", "Links from video sites"),
    ),
    TextListField(
        settings_key="copied_links/sites",
        #: the web sites whose links are opened, a list
        label=translate("SettingsDialog", "Sites"),
        tooltip=translate(
            "SettingsDialog",
            "Type a site or paste a link to it. Add /videos or the like after a"
            " site for only that part of it.",
        ),
        clean=clean_site,
        is_right=is_site,
        wrong=translate(
            "SettingsDialog", "This isn't a site's address, like example.com."
        ),
        enabled_when=When("copied_links/from_sites"),
    ),
    CheckboxField(
        settings_key="copied_links/paths",
        label=translate("SettingsDialog", "Paths to video files"),
        tooltip=translate(
            "SettingsDialog",
            "Full paths copied as text, as with Copy as path in Windows. Files"
            " copied to paste them elsewhere are never opened.",
        ),
    ),
    CheckboxField(
        settings_key="copied_links/network_paths",
        label=translate("SettingsDialog", "Paths on the network too"),
        tooltip=translate(
            "SettingsDialog",
            "Your system may send your login to the computer a copied path leads to.",
        ),
        enabled_when=When("copied_links/paths"),
    ),
)

PAGE = (
    "copied_links/files",
    "copied_links/paths",
    Indented("copied_links/network_paths"),
    "copied_links/from_sites",
    Indented("copied_links/sites"),
)
