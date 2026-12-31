"""Where a video cell has got to with its video, said in one place: see
VideoBlock.enter(), the only one to change it.

What the viewer wants of it, to play or be paused, is apart: the video's
`playback_state`, kept through a load and a failure, and saved.
"""

from enum import Enum, auto


class CellPhase(Enum):
    # made, and given no video yet
    EMPTY = auto()
    # by the viewer, or opened so: nothing under way
    STOPPED = auto()
    # nothing to load till something else is done: its list read, or its file,
    # let go of to be deleted, gone or not
    WAITING = auto()
    # its link looked up, or its player opening it
    LOADING = auto()
    # failed, and counting down to a load of it again
    RECONNECTING = auto()
    # up in its player, played or paused
    READY = auto()
    # and says why, maybe about to go on to the next item of its list
    FAILED = auto()
    # for good
    CLOSING = auto()


# on its way to playing, or to be paused at its start
UNDER_WAY = frozenset(
    {
        CellPhase.EMPTY,
        CellPhase.WAITING,
        CellPhase.LOADING,
        CellPhase.RECONNECTING,
    }
)

# from anywhere but CLOSING, with a video: played, stopped, failed, closed
_ALWAYS = frozenset(
    {
        CellPhase.STOPPED,
        CellPhase.WAITING,
        CellPhase.LOADING,
        CellPhase.FAILED,
        CellPhase.CLOSING,
    }
)

# only a video being opened comes up, and only one that was, or was up, is
# tried again by itself
_NEXT = {
    **dict.fromkeys(CellPhase, _ALWAYS),
    CellPhase.LOADING: _ALWAYS | {CellPhase.READY, CellPhase.RECONNECTING},
    CellPhase.READY: _ALWAYS | {CellPhase.READY, CellPhase.RECONNECTING},
    CellPhase.CLOSING: frozenset(),
}


def may_follow(phase: CellPhase, following: CellPhase) -> bool:
    return following in _NEXT[phase]
