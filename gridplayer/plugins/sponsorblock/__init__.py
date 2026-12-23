"""Skips, or marks on the seek bar, the parts of YouTube videos that
SponsorBlock's users have marked. In the app before there were plugins: always
loaded, with a switch of its own on its page."""

from gridplayer.plugin_api import Plugin, PluginAPI


def register(api: PluginAPI) -> None:
    from gridplayer.plugins.sponsorblock.part import SponsorBlockControl
    from gridplayer.plugins.sponsorblock.settings import DEFAULTS, FIELDS, PAGE

    api.settings(DEFAULTS, FIELDS)
    api.page(PAGE, after="ytdlp")
    api.block_part(SponsorBlockControl)


PLUGIN = Plugin(
    id="sponsorblock",
    title="SponsorBlock",
    about="",
    author="",
    register=register,
    is_always_on=True,
)
