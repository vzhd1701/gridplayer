"""Free Tiles and Mosaic: each video in a tile of its own, put where it is by hand,
or by the app (see TileArranger)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from PyQt6.QtWidgets import QWidget

from gridplayer.models.grid_state import GridState, GridTile, LockedHome
from gridplayer.params.static import GridMode, TileOverlap, TileResize
from gridplayer.player.managers.grid_kind import GridKind
from gridplayer.player.managers.tile_arranger import TileArranger
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.drop_zone import DropZone
from gridplayer.utils.layout import Box
from gridplayer.utils.layout.free_tiles import FreeTiles, TilePlace
from gridplayer.utils.qt import translate

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.widgets.video_block_context import BlockContext


class TiledGrid(GridKind[FreeTiles]):
    """Free Tiles and Mosaic (see GridKind). What is done to the tiles is
    TilesManager's."""

    def __init__(self, grid: GridManager, context: BlockContext) -> None:
        super().__init__(grid, context)

        self.layout = FreeTiles(resize=Settings().get("playlist/tile_resize"))
        self.layout.shape_of = grid.shape_of
        # how much of each picture Arrange Tiles may cut to fill the room,
        # in percent
        self.crop: int = Settings().get("playlist/tile_crop")
        self.arranger = TileArranger(grid, self.layout, context)

    @property
    def _is_mosaic(self) -> bool:
        # the tiles arranged after each change, and as it goes
        return self._grid.is_mode(GridMode.MOSAIC)

    # --- its state ---

    def state(self) -> dict[str, Any]:
        layout = self.layout
        return {
            "tiles": [
                GridTile(video_id=video_id, box=list(box))
                for video_id, box in layout.tiles.items()
            ],
            "page_shape": layout.page_shape if layout.tiles else None,
            "page_height": layout.page_height if layout.tiles else None,
            "locked_tiles": [i for i in layout.tiles if i in layout.locked],
            "locked_homes": [
                LockedHome(video_id=i, box=list(box), page=[width, height])
                for i, (box, width, height) in layout.homes.items()
                if i in layout.tiles and i in layout.locked
            ],
            "tile_resize": layout.resize,
            "tile_crop": self.crop,
            "is_tiles_as_placed": layout.is_as_placed,
        }

    def load(self, state: GridState) -> None:
        self.layout.tiles = {
            tile.video_id: Box(*tile.box) for tile in state.tiles if len(tile.box) == 4
        }
        self.layout.locked = set(state.locked_tiles) & set(self.layout.tiles)
        if state.page_shape:
            self.layout.page_shape = state.page_shape
        # none in a playlist saved before sizes were kept
        self.layout.page_height = state.page_height
        self.layout.homes = {
            home.video_id: (Box(*home.box), home.page[0], home.page[1])
            for home in state.locked_homes
            if home.video_id in self.layout.locked
            and len(home.box) == 4
            and len(home.page) == 2
            and min(home.page) > 0
        }
        for video_id in self.layout.locked - self.layout.homes.keys():
            # where it is on the page
            self.layout.set_home_here(video_id)
        self.layout.resize = state.tile_resize
        self.layout.is_as_placed = state.is_tiles_as_placed
        self.crop = state.tile_crop
        self.arranger.reset()

    def make(self, cells: Iterable[tuple[str, Box]]) -> None:
        """Each video's tile where its cell was, on a page the size of the
        area: nothing moves, until it is moved by hand."""

        self.layout.tiles = dict(cells)
        self.layout.set_page(*self._grid.area_size())
        self.arranger.is_arranged = False

    def let_go(self) -> None:
        """The tiles let go of, the videos in the order they are read in."""

        self._grid.keep_order(self.layout.order())
        self.layout.clear()

    def set_resize(self, resize: TileResize) -> None:
        if resize == self.layout.resize:
            return

        self.layout.set_resize(resize, *self._grid.area_size())
        self._grid.lay_out_again()

    # --- what is shown ---

    def boxes_in(self, width: int, height: int) -> list[tuple[str, Box]]:
        return self.layout.boxes(width, height)

    def widgets(self) -> list[QWidget]:
        by_video_id = self._ctx.video_blocks.by_video_id
        blocks = (by_video_id(video_id) for video_id in self.layout.tiles)
        return [vb for vb in blocks if vb is not None]

    def cells_in(self, width: int, height: int) -> list[tuple[QWidget, Box]]:
        # the area laid out at this size: the tiles no longer as placed, if
        # it was resized (see FreeTiles.boxes)
        self.layout.resized_to(width, height)
        self.arranger.window_resized()
        cells = []
        for video_id, box in self.layout.boxes(width, height):
            vb = self._ctx.video_blocks.by_video_id(video_id)
            if vb is not None:
                cells.append((vb, box))
        return cells

    def stacked(self) -> list[str]:
        return list(self.layout.tiles)

    def keep_shown(self) -> None:
        # else the others would be fit anew (see FreeTiles.boxes)
        self.layout.fill(*self._grid.area_size())

    def fit_to_shapes(self) -> None:
        self.arranger.fit_to_shapes()

    # --- videos that come, go and move ---

    def drop_mode(self) -> GridMode:
        # a tile dropped on, anywhere
        return GridMode.FREE

    def is_room_for(self, count: int) -> bool:
        """Whether there is room for so many videos more, or all of them are
        to be arranged anew to make some. Asked only where that loses tiles
        placed by hand, as the playlist says: in Mosaic, or as Arrange left
        them, it loses nothing but locked tiles with no room left around
        them."""

        if not self.layout.tiles or not PlaylistSettings().get(
            "playlist/tile_ask_arrange"
        ):
            return True

        new = [f"new {index}" for index in range(count)]
        if self.arranger.is_kept_arranged:
            if self.arranger.keeps_locked(new):
                return True
        elif not self.layout.filled(*self._grid.area_size()).add(new):
            return True

        return self._grid.ask_to_arrange(
            translate("Dialog - Free Tiles", "No room for the new videos.")
        )

    def add(self, video_ids: list[str], is_any_gone: bool) -> list[str]:
        self.arranger.add(video_ids, is_any_gone=is_any_gone)
        return []

    def add_at(
        self,
        video_ids: list[str],
        row: int | None,
        col: int | None,
        zone: DropZone | None,
        dst_id: str | None,
    ) -> list[str]:
        # where there is room, as any new video's
        self.arranger.add(video_ids)
        return []

    def moved(self) -> None:
        # in Mosaic, arranged in the order they now are in
        if self._is_mosaic:
            self._grid.stop_reordering()
            self.arranger.arrange()
            self._grid.lay_out_again()

    def replaced(self, video_id: str) -> None:
        if self._is_mosaic:
            self.arranger.await_shape(video_id)

    def keep_order_shown(self) -> bool:
        # in Mosaic, the tiles' order is where they are
        return self._is_mosaic

    def place_of(self, video_id: str) -> TilePlace | None:
        if not self.layout.contains(video_id):
            return None
        return self.layout.place_of(video_id, *self._grid.area_size())

    def put_back(self, video_id: str, place: object) -> None:
        if isinstance(place, TilePlace):
            # beside the others, where they are shown; in Mosaic, only
            # locked, the others arranged around it
            self.layout.fill(*self._grid.area_size())
            if not self._is_mosaic:
                is_put = self.layout.put_back(
                    video_id,
                    place,
                    PlaylistSettings().get("playlist/tile_overlap") == TileOverlap.ON,
                )
            else:
                is_put = place.is_locked and self.layout.put_back(video_id, place, True)
                if is_put:
                    self.arranger.arrange()
            if is_put:
                return
        self.arranger.add([video_id])
        # elsewhere, still locked
        if isinstance(place, TilePlace) and place.is_locked:
            self.layout.set_locked(video_id, True)
