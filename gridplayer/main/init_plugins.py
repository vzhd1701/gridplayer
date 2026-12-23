from collections.abc import Iterable
from types import ModuleType

from gridplayer import settings
from gridplayer.player.wiring import current_platform
from gridplayer.plugin_api import load
from gridplayer.plugins import BUNDLED
from gridplayer.settings import Settings


def init_plugins(
    is_with_optional: bool = True, plugins: Iterable[ModuleType] = BUNDLED
) -> None:
    """The plugins that are on, loaded: once the translator is there, for
    their texts, and before the player is made."""

    for module in plugins:
        plugin = module.PLUGIN

        if current_platform() not in plugin.platforms:
            continue

        if not plugin.is_always_on:
            switch = f"plugins/{plugin.id}"
            settings.register({switch: False})

            if not is_with_optional or not Settings().get(switch):
                continue

        load(module)
