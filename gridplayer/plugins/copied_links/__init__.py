"""Opens a video link as soon as it is copied, in a browser say, or the path of
a video file. The idea is
Owlz71's, from their fork."""

from gridplayer.plugin_api import Plugin, PluginAPI, SettingsAPI
from gridplayer.utils import later


def settings(api: SettingsAPI) -> None:
    from gridplayer.plugins.copied_links.settings import DEFAULTS, FIELDS, PAGE

    api.settings(DEFAULTS, FIELDS)
    api.page(*PAGE)


def register(api: PluginAPI) -> None:
    from gridplayer.plugins.copied_links.manager import ACTIONS, CopiedLinksManager

    api.actions(ACTIONS)
    api.menu(["---", *ACTIONS], after="playlist.add.recent")
    api.manager(CopiedLinksManager)


PLUGIN = Plugin(
    id="copied_links",
    title=later.translate("Copied Links", "Copied Links"),
    about=later.translate("Copied Links", "Opens a video link as soon as you copy it."),
    author="Owlz71",
    author_url="https://github.com/Owlz71",
    settings=settings,
    register=register,
    icon="page-copied-links",
)
