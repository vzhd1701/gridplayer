"""Every action there is, and every item of the video's own menus, chosen for
a video about to be tried again: none raises."""

from gridplayer.widgets.cell_phase import CellPhase
from tests.real_app.support.every_action import try_every_action


def scenario(d):
    try_every_action(d, CellPhase.RECONNECTING)
