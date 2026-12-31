"""Why the app keeps a video cell paused for a while, whatever the viewer wants of
it: see VideoBlock.hold(). What the viewer wants is apart, and kept meanwhile: the
video's `playback_state`, which is what is saved."""

from enum import Enum, auto


class CellHold(Enum):
    # the window minimized or in the tray
    AWAY = auto()
    # out of sight in Single Mode
    SINGLE_MODE = auto()
