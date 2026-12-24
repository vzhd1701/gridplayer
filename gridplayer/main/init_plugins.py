from collections.abc import Iterable
from functools import partial
from html import escape
from types import ModuleType

from gridplayer import settings
from gridplayer.models.video import is_http_url
from gridplayer.params import settings_pages
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.kinds import Applies, CheckboxField, Note
from gridplayer.player.wiring import current_platform
from gridplayer.plugin_api import Plugin, in_menu, load
from gridplayer.plugins import BUNDLED
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.qt import translate


def init_plugins(
    is_with_plugins: bool = True, plugins: Iterable[ModuleType] = BUNDLED
) -> None:
    """The plugins loaded, of those that are off only their settings: once the
    translator is there, for their texts, and before the player is made."""

    modules = [m for m in plugins if current_platform() in m.PLUGIN.platforms]

    offer_plugins(modules, is_with_plugins)

    if is_with_plugins:
        for module in modules:
            load(module, is_on=Settings().get(module.PLUGIN.switch))


def offer_plugins(modules: Iterable[ModuleType], is_with_plugins: bool = True) -> None:
    """A switch for each, on the Plugins page."""

    plugins = [module.PLUGIN for module in modules]

    settings.register({plugin.switch: False for plugin in plugins})

    registry.register(
        CheckboxField(
            settings_key=plugin.switch,
            label=later.shown(plugin.title),
            icon=plugin.icon,
            byline=_byline(plugin),
            note=later.shown(plugin.about),
            applies=Applies.RESTART,
        )
        for plugin in plugins
    )

    items: list[str | Note] = [plugin.switch for plugin in plugins]
    if is_with_plugins:
        settings_pages.PLUGINS.in_menu = {
            plugin.switch: partial(in_menu, plugin, is_on=Settings().get(plugin.switch))
            for plugin in plugins
        }
    else:
        items.append(
            Note(
                #: --no-plugins is an option typed as the app is started: keep as it is
                translate(
                    "SettingsDialog",
                    "Plugins are off for now: GridPlayer was started with"
                    " --no-plugins.",
                )
            )
        )

    settings_pages.PLUGINS.items = tuple(items)


def _byline(plugin: Plugin) -> str | None:
    if not plugin.author:
        return None

    author = escape(plugin.author)
    if is_http_url(plugin.author_url):
        author = f'<a href="{escape(plugin.author_url)}">{author}</a>'

    #: beside a plugin's name; AUTHOR is who made it, as "Owlz71"
    return translate("SettingsDialog", "by {AUTHOR}").format(AUTHOR=author)
