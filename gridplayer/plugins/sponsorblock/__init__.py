"""Skips, or marks on the seek bar, the parts of YouTube videos that
SponsorBlock's users have marked. Once it's on, every YouTube video played is
looked up on SponsorBlock's server: its row on the Plugins page says so."""

from gridplayer.plugin_api import Plugin, PluginAPI, SettingsAPI
from gridplayer.utils import later


def settings(api: SettingsAPI) -> None:
    from gridplayer.plugins.sponsorblock.settings import (
        CATEGORIES,
        DEFAULTS,
        FIELDS,
        NOTE,
    )

    api.settings(DEFAULTS, FIELDS)
    api.page(CATEGORIES, note=NOTE)


def register(api: PluginAPI) -> None:
    from gridplayer.plugins.sponsorblock.part import SponsorBlockControl

    api.block_part(SponsorBlockControl)


PLUGIN = Plugin(
    id="sponsorblock",
    title="SponsorBlock",
    about=later.translate(
        "SponsorBlock",
        "Skips sponsors and other marked parts of YouTube videos. Each one you play"
        " is looked up on SponsorBlock's server.",
    ),
    author="",
    settings=settings,
    register=register,
    icon="page-sponsorblock",
)
