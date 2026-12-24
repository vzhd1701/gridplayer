"""The plugins that come with the app, each a package here with a `PLUGIN`
(see `plugin_api.py`). Nothing in the app imports one: they are loaded by
`main/init_plugins.py`."""

from types import ModuleType

from gridplayer.plugins import copied_links, sponsorblock

# imported by name above, for PyInstaller to find them
BUNDLED: tuple[ModuleType, ...] = (sponsorblock, copied_links)
