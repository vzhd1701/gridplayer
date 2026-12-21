"""Wiring: every public signal of the managers, and of the player, holds
the slots docs/WIRING.md shows and no other. A manager connecting another's
signal in its own code would be missed by the map."""

from gridplayer.player import wiring
from gridplayer.player.player import declared


def scenario(d):
    owners = {**d.player._managers_inst, wiring.PLAYER: d.player}
    found = wiring.undeclared_slots(owners, declared(wiring.current_platform()))

    d.check("every connection to a manager's signal is declared", not found, found)
