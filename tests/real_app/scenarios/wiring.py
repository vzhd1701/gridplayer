"""Wiring: every public signal of the managers, and of the player, holds
the slots docs/wiring/MANAGERS.md shows and no other. A manager connecting another's
signal in its own code would be missed by the map. And the commands table
holds what docs/wiring/COMMANDS.md shows, read there from the managers' classes."""

from gridplayer.player import commands_map, wiring
from gridplayer.player.player import declared


def scenario(d):
    declarations = declared(wiring.current_platform())

    owners = {**d.player._managers_inst, wiring.PLAYER: d.player}
    found = wiring.undeclared_slots(owners, declarations)

    d.check("every connection to a manager's signal is declared", not found, found)

    held = set(d.player._context.commands)
    read = {
        name
        for manager in declarations.managers.values()
        for name in commands_map.commands_of(manager)
    }

    d.check(
        "the commands table holds the commands the map reads",
        held == read,
        {"not read": sorted(held - read), "not held": sorted(read - held)},
    )
