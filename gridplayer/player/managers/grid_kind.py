"""What is each kind of grid's own way: a Fixed Grid, the Auto modes, and the
tiles of Free Tiles and Mosaic."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from PyQt6.QtWidgets import QWidget

from gridplayer.models.grid_state import GridState
from gridplayer.params.static import GridMode
from gridplayer.utils.drop_zone import DropZone
from gridplayer.utils.layout import Box, Layout
from gridplayer.utils.layout.lines import FitCell

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.widgets.video_block_context import BlockContext


LayoutT = TypeVar("LayoutT", bound=Layout)


class GridKind(Generic[LayoutT]):
    """A part of the grid's manager, which it reaches by its public names
    only (`self._grid`). The manager asks the kind of the mode it is in, and
    so needs no look at which one that is; what a kind has no way of its own
    for is as here."""

    layout: LayoutT

    def __init__(self, grid: GridManager, context: BlockContext) -> None:
        self._grid = grid
        self._ctx = context

    # --- its state ---

    def state(self) -> dict[str, Any]:
        """Its own part of the grid's state, by GridState's names."""

        raise NotImplementedError

    def load(self, state: GridState) -> None:
        raise NotImplementedError

    def leave(self) -> bool:
        """Its videos let go of, for a mode that keeps them in their order.
        False if that was cancelled."""

        self.let_go()
        return True

    def let_go(self) -> None:
        """As leave, with nothing asked."""

    # --- what is shown ---

    def boxes_in(self, width: int, height: int) -> Sequence[tuple[str, Box]]:
        """Where each video goes in an area of this size."""

        raise NotImplementedError

    def widgets(self) -> list[QWidget]:
        """What is to be shown, made anew where it is not a video."""

        raise NotImplementedError

    def cells_in(self, width: int, height: int) -> Sequence[tuple[QWidget, Box]]:
        """What is shown, each with where it goes, as an area of this size is
        laid out."""

        raise NotImplementedError

    def shows_empty_cells(self) -> bool:
        """Whether there are cells to show with no videos open."""

        return False

    def stacked(self) -> list[str]:
        """The videos one over another, the one in front last."""

        return []

    def keep_shown(self) -> None:
        """The others kept where they are shown, before some go or change."""

    def fit_to_shapes(self) -> None:
        """Laid out again for a video's shape, if it goes by them."""

    # --- the lines between the cells ---

    def has_lines(self) -> bool:
        """Whether there are lines to move by hand."""

        return False

    def own_lines(self) -> Mapping[int, int]:
        """See FlowLayout.own_lines."""

        return {}

    def is_columns(self) -> bool:
        """Whether the videos are laid out a column at a time."""

        return False

    def fit_cells(self) -> list[FitCell]:
        """The cells for fit_weights, where they are in the grid."""

        return []

    # --- videos made bigger and smaller ---

    def can_size_cells(self) -> bool:
        return False

    def can_shape_cells(self) -> bool:
        """Whether they can be made wider, taller and so on, and their size
        picked."""

        return False

    def is_any_sized(self) -> bool:
        return False

    def is_sized(self, video_id: str) -> bool:
        return False

    def reset_sizes(self) -> None:
        """Every video back to its size."""

    def reset_size(self, video_id: str) -> None:
        """A video back to its size."""

    def can_step(self, step: str, video_id: str) -> bool:
        """Whether a video can be made a step bigger or smaller."""

        return False

    def step(self, step: str, video_id: str) -> None:
        """A video made a step bigger or smaller."""

    # --- videos that come, go and move ---

    def drop_mode(self) -> GridMode:
        """The mode drops go by (see GridManager.grid_drop_mode)."""

        raise NotImplementedError

    def is_room_for(self, count: int) -> bool:
        """Whether so many videos more can be added; asked, where that has
        a price."""

        return True

    def add(self, video_ids: list[str], is_any_gone: bool) -> list[str]:
        """New videos put where there is room, some others maybe gone. Those
        there is none for are given back."""

        return self.layout.add(video_ids)

    def add_at(
        self,
        video_ids: list[str],
        row: int | None,
        col: int | None,
        zone: DropZone | None,
        dst_id: str | None,
    ) -> list[str]:
        """New videos put where they were dropped. Those that can't be are
        given back."""

        return self.layout.drop(video_ids, row, col, zone, dst_id=dst_id)

    def moved(self) -> None:
        """Videos traded places, or one was moved, by hand."""

    def replaced(self, video_id: str) -> None:
        """A video is new in the place of another."""

    def keep_order_shown(self) -> bool:
        """The order the videos are shown in taken for their own, for
        Reorder to Fit to be turned off. False where it does nothing."""

        return False

    def place_of(self, video_id: str) -> Any:
        """Where a video is, to be put back there; None if it is not in it."""

        raise NotImplementedError

    def put_back(self, video_id: str, place: object) -> None:
        """A video opened again, where it was (see place_of) if it can be,
        else where a new one goes."""

        raise NotImplementedError
