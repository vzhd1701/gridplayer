"""Writes docs/wiring/MANAGERS.md, the map of what the managers connect and filter,
and docs/wiring/COMMANDS.md, of their commands and what names each: `just wiring`,
after changing what one declares or gives."""

from pathlib import Path

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.player import commands_map, wiring
from gridplayer.player.player import declared
from gridplayer.plugin_api import load
from gridplayer.plugins import BUNDLED

DOCS = Path(__file__).resolve().parent.parent / "docs" / "wiring"
MAP_FILE = DOCS / "MANAGERS.md"
COMMANDS_FILE = DOCS / "COMMANDS.md"


def main() -> None:
    # those a user may have off too
    for module in BUNDLED:
        if not load(module):
            raise SystemExit(1)

    MAP_FILE.write_bytes(wiring.render(wiring.build(declared)).encode("utf-8"))

    commands = commands_map.build(declared, ACTIONS, SUBMENUS, commands_map.sources())
    COMMANDS_FILE.write_bytes(commands_map.render(commands).encode("utf-8"))


if __name__ == "__main__":
    main()
