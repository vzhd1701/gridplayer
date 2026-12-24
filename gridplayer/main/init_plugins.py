from collections.abc import Iterable
from types import ModuleType

from gridplayer import settings
from gridplayer.params import settings_pages
from gridplayer.params.settings_fields import registry
from gridplayer.params.settings_fields.kinds import Applies, CheckboxField, Note
from gridplayer.player.wiring import current_platform
from gridplayer.plugin_api import Plugin, load
from gridplayer.plugins import BUNDLED
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.qt import translate


def init_plugins(
    is_with_plugins: bool = True, plugins: Iterable[ModuleType] = BUNDLED
) -> None:
    """The plugins that are on, loaded: once the translator is there, for
    their texts, and before the player is made."""

    modules = [m for m in plugins if current_platform() in m.PLUGIN.platforms]

    offer_plugins(modules, is_with_plugins)

    for module in modules:
        if is_with_plugins and Settings().get(module.PLUGIN.switch):
            load(module)


def offer_plugins(modules: Iterable[ModuleType], is_with_plugins: bool = True) -> None:
    """A switch for each, on the Plugins page."""

    plugins = [module.PLUGIN for module in modules]

    settings.register({plugin.switch: False for plugin in plugins})

    registry.register(
        CheckboxField(
            settings_key=plugin.switch,
            label=later.shown(plugin.title),
            icon=plugin.icon,
            note=_about(plugin),
            applies=Applies.RESTART,
        )
        for plugin in plugins
    )

    items: list[str | Note] = [plugin.switch for plugin in plugins]
    if not is_with_plugins:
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


def _about(plugin: Plugin) -> str:
    about = later.shown(plugin.about)
    if not plugin.author:
        return about

    #: under a plugin's name; AUTHOR is who made it, as "Owlz71"
    author = translate("SettingsDialog", "By {AUTHOR}").format(AUTHOR=plugin.author)
    return f"{about}\n{author}"
