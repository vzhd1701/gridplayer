"""The changes made to the grid, to undo and redo."""

from __future__ import annotations

import contextlib
from collections.abc import Generator
from typing import TYPE_CHECKING

from gridplayer.models.grid_state import GridState

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager

# how many changes of the grid can be undone
UNDO_LIMIT = 50


class GridHistory:
    """A part of the grid's manager, which it reaches by its public names
    only (`self._grid`): the grid as it was before each change made to it,
    and as it was before each undone."""

    def __init__(self, grid: GridManager) -> None:
        self._grid = grid

        self._undo: list[GridState] = []
        self._redo: list[GridState] = []
        # as it was when a change made over time began (see begin), and how
        # many times the changes were forgotten: one going on then is not to
        # be undone either
        self._change_start: tuple[GridState, int] | None = None
        self._forgotten = 0

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    @contextlib.contextmanager
    def change(self) -> Generator[None]:
        """A change of the grid made in it can be undone."""

        start = self._started()
        yield
        self._remember(start)

    def begin(self) -> None:
        """A change made over time: undone as one, once it ends."""

        self._change_start = self._started()

    def is_changing(self) -> bool:
        """Whether one made over time is going on."""

        return self._change_start is not None

    def end(self) -> None:
        if self._change_start is not None:
            self._remember(self._change_start)
            self._change_start = None

    def cancel(self) -> GridState | None:
        """The change made over time is not to be undone: the grid as it was
        at its start, to put back. None if none was going on, or a video was
        closed meanwhile, which that would bring back."""

        start, self._change_start = self._change_start, None
        if start is None:
            return None

        before, forgotten = start
        return before if forgotten == self._forgotten else None

    def forget(self) -> None:
        """Nothing to undo or redo: the grid's earlier states had other
        videos in it, which undoing would bring back without their cells,
        or put the new ones where there is no room for them."""

        self._forgotten += 1
        self._undo.clear()
        self._redo.clear()
        self._grid.undo_changed.emit()

    def undo(self) -> None:
        self._go_back(self._undo, self._redo)

    def redo(self) -> None:
        self._go_back(self._redo, self._undo)

    def _started(self) -> tuple[GridState, int]:
        return self._grid.grid_state(), self._forgotten

    def _remember(self, start: tuple[GridState, int]) -> None:
        """The grid was changed from how it was at the start: that can be
        undone, and what was undone can no longer be redone. Not where the
        changes were forgotten meanwhile, a video closed by it."""

        before, forgotten = start
        if forgotten != self._forgotten or before == self._grid.grid_state():
            return

        self._undo.append(before)
        del self._undo[:-UNDO_LIMIT]
        self._redo.clear()
        self._grid.undo_changed.emit()

    def _go_back(self, states: list[GridState], others: list[GridState]) -> None:
        # to the last of the states, the grid as it is now kept in the others;
        # not while a line is held, which would come back to where it was
        if not states or self._change_start is not None:
            return

        # one that changes nothing in sight, with the one before it: the
        # strip's edge, out of Single Mode, or the grid's lines, in it
        while states:
            now = self._grid.grid_state()
            others.append(now)
            state = states.pop()
            self._grid.restore(state, now)
            if self._grid.in_sight(state) != self._grid.in_sight(now):
                break
        self._grid.undo_changed.emit()
