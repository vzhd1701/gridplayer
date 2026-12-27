"""How the grid lays out the tiles of Free Tiles and Mosaic by itself: Arrange
Tiles, and in Mosaic, the others making room for the one held."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QObject, QTimer

from gridplayer.params.static import GridMode, TilePull
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.layout import Box
from gridplayer.utils.layout.arrange import (
    ArrangeCache,
    arrange_around,
    arrange_giving,
    given_rect,
)
from gridplayer.utils.layout.free_tiles import FreeTiles, Rect
from gridplayer.utils.layout.lines import MIN_CELL

if TYPE_CHECKING:
    from gridplayer.player.managers.grid import GridManager
    from gridplayer.widgets.video_block_context import BlockContext

# in ms: shapes that come in, or the window resized, within this of each
# other, arranged for once (Mosaic, or the tiles as Arrange left them)
ARRANGE_DELAY = 200

# in Mosaic, the others are arranged around where a held tile would land
# once that is this share of a tile's side from where they were last
# arranged around, or has stayed put for this long, in ms: not as it goes,
# pixel by pixel
LIVE_STEP = 0.35
LIVE_REST = 110

# in pixels, how much bigger or smaller a tile held must be put down to be
# sized by hand, not only moved: in Mosaic, then locked at that size
SIZED_BY = 0.5

# how near an edge of the window a tile moved must be let go of to land
# against it, as a share of a tile's side (see TilePull)
TILE_PULL_REACH = {TilePull.OFF: 0.0, TilePull.NEAR: 0.5, TilePull.FAR: 0.75}

# a rect in an area of a size: its width and height
_Placed = tuple[Rect, float, float]


@dataclasses.dataclass
class _Holding:
    """A tile held in Mosaic, in the change going on: it goes where the
    hand has it, the others arranged around where it would land, a step at
    a time (see TileArranger.arrange_live)."""

    video_id: str
    # the others where they were at its start, read there (see _read_at)
    start: dict[str, Box]
    # the landing the others were last arranged around, and where that
    # leaves the tile: over room none of them took (see _stretched_to_edges)
    arranged: tuple[_Placed, Rect]
    # where it was at the start: the same size, it was moved; not, sized
    start_rect: Rect
    # in Mosaic, locked, how much bigger or smaller it was shown than its
    # home at the start (see TileArranger._gives)
    give: float = 1.0
    cache: ArrangeCache = dataclasses.field(default_factory=ArrangeCache)
    # whether the others had room around it, the last time they were
    # arranged
    has_room: bool = True
    # where it would land, let go of now (see TileArranger._landing_of)
    landing: _Placed | None = None


def _as_boxes(rects: Mapping[str, Rect], width: float, height: float) -> dict[str, Box]:
    return {i: rect.as_box(width, height) for i, rect in rects.items()}


def _setting(name: str) -> Any:
    return PlaylistSettings().get(f"playlist/{name}")


class TileArranger(QObject):
    """A part of the grid's manager, which it reaches by its public names
    only (`self._grid`)."""

    def __init__(
        self, grid: GridManager, tiles: FreeTiles, context: BlockContext
    ) -> None:
        super().__init__(grid)

        self._grid = grid
        self._tiles = tiles
        self._ctx = context

        # whether the tiles are still as Arrange left them, and the videos
        # given tiles before their shapes were known (see fit_to_shapes)
        self.is_arranged = False
        self._unshaped: set[str] = set()
        # in Mosaic, the tile moved or sized by hand in the change going on
        # (see GridManager.set_free_tiles)
        self._holding: _Holding | None = None
        # the size of the area the tiles were last arranged in
        self._arranged_at: tuple[int, int] | None = None
        # how they were arranged as the window is resized (see window_resized)
        self._resize_cache: ArrangeCache | None = None
        # in Mosaic, how much bigger or smaller each locked tile was made
        # the last time, and where it was put then (see _arranged_giving)
        self._gives: dict[str, tuple[tuple[Box, float, float] | None, float]] = {}

        self._arrange_timer = QTimer(self)
        self._arrange_timer.setSingleShot(True)
        self._arrange_timer.setInterval(ARRANGE_DELAY)
        self._arrange_timer.timeout.connect(self._arrange_due)
        self._rest_timer = QTimer(self)
        self._rest_timer.setSingleShot(True)
        self._rest_timer.setInterval(LIVE_REST)
        self._rest_timer.timeout.connect(self._settle_rested)

    @property
    def _is_mosaic(self) -> bool:
        return self._grid.is_mode(GridMode.MOSAIC)

    @property
    def is_kept_arranged(self) -> bool:
        # arranged again as shapes come in, the window is resized, or how
        # they are arranged changes: in Mosaic, or as Arrange left them
        return self._is_mosaic or (self._grid.is_free() and self.is_arranged)

    def reset(self) -> None:
        """The tiles there now are others, or put elsewhere: what was worked
        out for them as they were is let go of."""

        self._resize_cache = None
        self._gives = {}
        self.is_arranged = False
        # as arranged on their page: in Mosaic, arranged anew for another
        # size (see window_resized)
        area = self._grid.area_size()
        self._arranged_at = area if self._tiles.is_page_size(*area) else None

    def arrange(
        self,
        is_reordered: bool | None = None,
        cache: ArrangeCache | None = None,
        is_resizing: bool = False,
    ) -> None:
        boxes = self._arranged(is_reordered, cache, is_resizing)
        if boxes is None:
            return

        self._tiles.arrange(boxes.items())
        self._arranged_now()

    def _arranged_now(self) -> None:
        # the tiles as Arrange left them, or Mosaic
        self._unshaped = {
            i for i in self._tiles.tiles if not self._grid.is_shape_known(i)
        }
        self.is_arranged = True
        self._arranged_at = self._grid.area_size()

    def _arranged(
        self,
        is_reordered: bool | None = None,
        cache: ArrangeCache | None = None,
        is_resizing: bool = False,
    ) -> dict[str, Box] | None:
        """Where Arrange Tiles puts the tiles now, as shares of the area
        (see TilesManager.arrange); None if there is no room for
        them. While a tile is held, the others read as if where they were at
        the start (see _Holding). Reordered as Reorder to Fit is, unless told. In
        Mosaic, the locked tiles give a little where that closes a gap
        (see _arranged_giving); as the window is being resized, as much as
        they gave, looked at again once it is done."""

        width, height = self._grid.area_size()
        self._tiles.fill(width, height)
        if is_reordered is None:
            is_reordered = self._grid.is_reordered()
        rects = self._tiles.rects(width, height)
        if self._is_mosaic:
            # the locked tiles where they were put, made bigger or smaller
            # from there: not from where the last size had them, each
            # resize back and forth leaving them smaller
            rects.update(self._tiles.home_rects(self._locked(), width, height))

        # around the locked tiles; with no room left by them, all of them
        for walls in (self._locked_rects(rects), {}):
            if self._is_mosaic and walls:
                boxes = self._arranged_giving(
                    walls, rects, width, height, is_reordered, cache, is_resizing
                )
            else:
                boxes = self._arranged_around(
                    walls, rects, width, height, is_reordered, cache
                )
                if boxes is not None:
                    boxes.update(_as_boxes(walls, width, height))
            if boxes is not None:
                return boxes
        return None

    def _arranged_giving(
        self,
        walls: Mapping[str, Rect],
        rects: Mapping[str, Rect],
        width: float,
        height: float,
        is_reordered: bool,
        cache: ArrangeCache | None,
        is_kept: bool,
    ) -> dict[str, Box] | None:
        """Mosaic: the others arranged around the locked tiles, each made
        a little bigger or smaller where that closes a gap (see
        arrange_giving): from where it was put, not from where the last size
        had it, so that it is back as it was put once that closes as much.
        How much it gave is kept while it is where it was put. The locked
        tiles' boxes too, as given."""

        found = arrange_giving(
            width,
            height,
            walls,
            *self._to_arrange(walls, rects, width, height),
            is_reordered,
            cache,
            self._gives_of(walls),
            is_kept,
        )
        if found is None:
            return None
        boxes, given, scales = found
        self._gives = {
            i: (self._tiles.homes.get(i), scale) for i, scale in scales.items()
        }
        return {**boxes, **_as_boxes(given, width, height)}

    def _gives_of(self, walls: Mapping[str, Rect]) -> dict[str, float]:
        # how much each locked tile gave the last time, while it is where
        # it was put then
        return {
            i: scale
            for i, (home, scale) in self._gives.items()
            if i in walls and home == self._tiles.homes.get(i)
        }

    def _locked_rects(self, rects: Mapping[str, Rect]) -> dict[str, Rect]:
        # in Mosaic, a locked tile held is moved by hand, not in the way
        locked = self._locked()
        return {i: rect for i, rect in rects.items() if i in locked}

    def _locked(self) -> set[str]:
        held = self._holding.video_id if self._holding is not None else None
        return self._tiles.locked - {held}

    def _arranged_around(
        self,
        walls: Mapping[str, Rect],
        rects: Mapping[str, Rect],
        width: float,
        height: float,
        is_reordered: bool,
        cache: ArrangeCache | None = None,
    ) -> dict[str, Box] | None:
        # the tiles but the walls, arranged around those (see arrange_around)
        return arrange_around(
            width,
            height,
            list(walls.values()),
            *self._to_arrange(walls, rects, width, height),
            is_reordered,
            cache,
        )

    def _to_arrange(
        self,
        walls: Mapping[str, Rect],
        rects: Mapping[str, Rect],
        width: float,
        height: float,
    ) -> tuple[list[str], dict[str, Rect], dict[str, float], int]:
        # what arranging the tiles but the walls takes: their videos, where
        # they are read in their order, their shapes and the crop limit
        ids = [i for i in self._ctx.video_blocks.video_ids if i not in walls]
        return (
            ids,
            self._read_at(rects, width, height),
            {i: self._grid.shape_of(i) for i in ids},
            self._grid.tile_crop(),
        )

    def _read_at(
        self, rects: Mapping[str, Rect], width: float, height: float
    ) -> dict[str, Rect]:
        # where the tiles are read in their order: while one is held, the
        # others where they were at the start
        at = dict(rects)
        if self._holding is not None:
            area = Rect(0, 0, width, height)
            at.update(
                (i, Rect.of_box(box, area))
                for i, box in self._holding.start.items()
                if i in at
            )
        return at

    def keeps_locked(self, new: list[str]) -> bool:
        """Whether all tiles arranged anew with these new videos, of the
        usual shape as theirs is not known yet, leave the locked tiles
        where they are: there is room left around them, in Mosaic once
        they give a little as they would (see _arranged)."""

        locked = self._locked()
        if not locked:
            return True

        width, height = self._grid.area_size()
        rects = self._tiles.filled(width, height).rects(width, height)
        if self._is_mosaic:
            rects.update(self._tiles.home_rects(locked, width, height))
        walls = {i: rect for i, rect in rects.items() if i in locked}
        ids, at, shapes, crop = self._to_arrange(walls, rects, width, height)
        is_reordered = self._grid.is_reordered()

        if self._is_mosaic:
            arranged = arrange_giving(
                width,
                height,
                walls,
                ids + new,
                at,
                shapes,
                crop,
                is_reordered,
                gives=self._gives_of(walls),
            )
        else:
            arranged = arrange_around(
                width,
                height,
                list(walls.values()),
                ids + new,
                at,
                shapes,
                crop,
                is_reordered,
            )
        return arranged is not None

    # --- as videos come and go, and the window is resized ---

    def add(self, video_ids: list[str], is_any_gone: bool = False) -> None:
        """New videos' tiles put where there is room on the window, made
        their videos' shapes once those are known (see fit_to_shapes).
        In Mosaic, all of them arranged again, some new or gone."""

        self._unshaped |= {i for i in video_ids if not self._grid.is_shape_known(i)}
        if video_ids:
            # the room beside the tiles' page too
            self._tiles.fill(*self._grid.area_size())
        # none placed yet, or no room for some: all of them arranged anew
        is_no_room = self._tiles.add(video_ids)
        if is_no_room or (self._is_mosaic and (video_ids or is_any_gone)):
            self.arrange()

    def await_shape(self, video_id: str) -> None:
        """Arranged anew for a video's shape, once known (see fit_to_shapes)."""

        self._unshaped.add(video_id)

    def fit_to_shapes(self) -> None:
        """Tiles made for videos whose shapes were not known then, now that
        they are: arranged anew if none was moved since, else each made its
        video's shape inside it."""

        shaped = {i for i in self._unshaped if self._grid.is_shape_known(i)}
        if not shaped:
            return

        if self.is_kept_arranged:
            # once for those coming in together; fitted then, if no longer
            # arranged (see _arrange_due)
            self._arrange_timer.start()
            return

        self._unshaped -= shaped
        self._tiles.fill(*self._grid.area_size())
        for video_id in shaped:
            self._tiles.fit_shape(video_id, self._grid.shape_of(video_id))
        self._grid.lay_out_again()

    def window_resized(self) -> None:
        """Mosaic, laid out in an area of another size than it was arranged
        in: arranged for the window's new shape as it is resized, in the
        order the tiles are in, Reorder to Fit, which may take long, once it
        is done (see _arrange_due)."""

        if not self._is_mosaic or self._arranged_at == self._grid.area_size():
            return

        if not self._grid.is_changing():
            # kept arranged the same way while no other is much better: not
            # flipped to and fro at each step (see ArrangeCache)
            if self._resize_cache is None:
                self._resize_cache = ArrangeCache()
            self.arrange(is_reordered=False, cache=self._resize_cache, is_resizing=True)
        self._arrange_timer.start()

    def _arrange_due(self) -> None:
        """Arranged again for the shapes that came in, or the window
        resized: not while a tile is held. No longer arranged, the tiles of
        those shapes made them (see fit_to_shapes)."""

        if not self.is_kept_arranged:
            # nothing to stay as it was at the steps of a resize
            self._resize_cache = None
            if self._grid.is_free():
                self.fit_to_shapes()
            return
        if self._grid.is_changing():
            self._arrange_timer.start()
            return

        # as the window was resized, once it is done: arranged as it was
        # at each step, not to be moved once more
        cache, self._resize_cache = self._resize_cache, None
        self.arrange(cache=cache)
        self._grid.lay_out_again()
        self._grid.layout_changed.emit()

    # --- in Mosaic, a tile held ---

    def hold(self, video_id: str) -> None:
        """The tile held in the change going on, the others where they were
        at its start (see _read_at)."""

        holding = self._holding
        if holding is not None and holding.video_id == video_id:
            return
        if video_id in self._tiles.tiles:
            start = {i: b for i, b in self._tiles.tiles.items() if i != video_id}
            # as they are, around it where it starts
            width, height = self._grid.area_size()
            at = Rect.of_box(self._tiles.tiles[video_id], Rect(0, 0, width, height))
            _home, give = self._gives.get(video_id, (None, 1.0))
            self._holding = _Holding(
                video_id, start, ((at, width, height), at), at, give=give
            )

    def arrange_live(self, is_pulled: bool) -> None:
        """Mosaic: the tile held goes where it is moved or sized to. The
        others are arranged around where it would land (see _landing_of), as
        around a locked one: not as it goes, but once that is a step from
        where they were last arranged around, or has stayed put a moment
        (see _settle). In between they stay as they are."""

        holding = self._holding
        if holding is None:
            return

        width, height = self._grid.area_size()
        self._tiles.fill(width, height)
        rects = self._tiles.rects(width, height)

        put = rects[holding.video_id]
        landing = (
            self._landing_of(put, rects, width, height, is_pulled),
            width,
            height,
        )
        holding.landing = landing
        if landing == holding.arranged[0]:
            self._rest_timer.stop()
        elif self._is_step(landing, holding.arranged[0]):
            if self._settle(holding):
                self._grid.glide(holding.video_id)
        else:
            self._rest_timer.start()

    def _landing_of(
        self,
        put: Rect,
        rects: Mapping[str, Rect],
        width: float,
        height: float,
        is_pulled: bool,
    ) -> Rect:
        """Where a tile held at put would land, let go of. One to be pulled
        (moved by the mouse, not sized) lands against each edge of the
        window it is nearer than Pull to Edge has it (see TILE_PULL_REACH):
        a strip that thin would have the others small in it, or stay empty.
        Not onto a locked tile."""

        reach = TILE_PULL_REACH[_setting("tile_pull")] if is_pulled else 0
        if not reach:
            return put

        locked = list(self._locked_rects(rects).values())
        within = max(MIN_CELL, reach * self._others_side(put, width, height))

        def pulled(rect: Rect, dx: float, dy: float) -> Rect:
            to = rect.moved(dx, dy)
            if any(to.overlaps(lock) and not rect.overlaps(lock) for lock in locked):
                return rect
            return to

        left, right = put.left, width - put.right
        if 0 < min(left, right) < within:
            put = pulled(put, -left if left <= right else right, 0)
        top, bottom = put.top, height - put.bottom
        if 0 < min(top, bottom) < within:
            put = pulled(put, 0, -top if top <= bottom else bottom)
        return put

    def _others_side(self, held: Rect, width: float, height: float) -> float:
        """About the side of a tile, the room a held one leaves shared out
        evenly among the others."""

        others = len(self._tiles.tiles) - len(self._locked()) - 1
        room = max(width * height - held.width * held.height, 0)
        return math.sqrt(room / max(others, 1))

    def _is_step(self, landing: _Placed, arranged: _Placed) -> bool:
        # far enough from where the others were last arranged around
        if landing[1:] != arranged[1:]:
            return True
        far = max(abs(a - b) for a, b in zip(landing[0], arranged[0], strict=True))
        return far >= LIVE_STEP * self._others_side(*landing)

    def _settle(self, holding: _Holding) -> bool:
        """The others arranged around where the held tile would land, if
        they are not yet; it stretched to the window's edge over room too
        thin for another, or that none of them took (see
        _stretched_to_edges), or slid there, locked (see _is_slid): then
        they are arranged again around where it went. With no room left
        for them, they are left as they were. Whether they were
        arranged."""

        self._rest_timer.stop()
        if holding.landing is None or holding.landing == holding.arranged[0]:
            return False
        landing, width, height = holding.landing
        if (width, height) != self._grid.area_size():
            return False

        held = holding.video_id
        is_slid = self._is_slid(holding)
        self._tiles.fill(width, height)
        rects = self._tiles.rects(width, height)
        wall = self._stretched_to_edges(held, landing, width, height, None, is_slid)
        locked = self._locked_rects(rects)

        def around(wall: Rect) -> dict[str, Box] | None:
            return self._arranged_around(
                {**locked, held: wall},
                rects,
                width,
                height,
                # the order where they are (see put_down)
                False,
                holding.cache,
            )

        boxes = around(wall)
        holding.has_room = boxes is not None
        if boxes is not None:
            # over room none of the others took
            area = Rect(0, 0, width, height)
            others = [Rect.of_box(box, area) for box in boxes.values()]
            others += locked.values()
            went = self._stretched_to_edges(held, wall, width, height, others, is_slid)
            if is_slid and went != wall:
                # the room it left on the other side theirs
                boxes = around(went) or boxes
            wall = went
            self._tiles.arrange(boxes.items())
        holding.arranged = (holding.landing, wall)
        return boxes is not None

    def _settle_rested(self) -> None:
        # the held tile has stayed put a moment
        holding = self._holding
        if holding is None:
            return
        if self._settle(holding):
            self._grid.glide(holding.video_id)
            self._grid.lay_out_again()
        self._grid.tiles_settled.emit()

    def landing(self) -> Rect | None:
        """Mosaic: where the tile held would land, let go of now, in the
        area's pixels; None with no tile held, or none known: with no room
        for the others around it there, all are arranged anew."""

        holding = self._holding
        if holding is None or holding.landing is None:
            return None
        if holding.landing == holding.arranged[0]:
            return holding.arranged[1] if holding.has_room else None
        landing, width, height = holding.landing
        return self._stretched_to_edges(
            holding.video_id, landing, width, height, None, self._is_slid(holding)
        )

    def _is_slid(self, holding: _Holding) -> bool:
        """Whether the held tile goes to the window's edge as big as it is,
        not stretched there: locked, or to be once let go (Lock Tiles You
        Move), and only moved. Stretched, it would keep that size and
        shape, a little bigger and more cut with each move near an edge."""

        return (
            holding.video_id in self._tiles.locked or _setting("tile_auto_lock")
        ) and not self._is_sized_by_hand(holding)

    def _stretched_to_edges(
        self,
        video_id: str,
        rect: Rect,
        width: float,
        height: float,
        others: Sequence[Rect] | None = None,
        is_slid: bool = False,
    ) -> Rect:
        """A tile held stretched to each edge of the window it is nearer
        than MIN_CELL, or, others given, with none of them between, across
        then down: where that cuts its picture no more than the crop limit,
        or than it is cut already; not to all four, which would leave no
        room for the others. Slid, it is moved to the edge instead, as big
        as it is: to the nearer of the two across, and of the two down."""

        def gap_to(r: Rect, side: str) -> float:
            # the room between it and the edge, if it may go over it
            strip = {
                "left": Rect(0, r.top, r.left, r.bottom),
                "right": Rect(r.right, r.top, width, r.bottom),
                "top": Rect(r.left, 0, r.right, r.top),
                "bottom": Rect(r.left, r.bottom, r.right, height),
            }[side]
            gap = min(strip.width, strip.height)
            is_open = gap < MIN_CELL or (
                others is not None and not any(strip.overlaps(o) for o in others)
            )
            return gap if gap > 0 and is_open else 0.0

        if is_slid:
            for sides in (("left", "right"), ("top", "bottom")):
                gaps = {side: gap_to(rect, side) for side in sides}
                side = min(
                    (s for s in sides if gaps[s]), key=gaps.__getitem__, default=None
                )
                if side is not None:
                    rect = rect.moved(
                        *{
                            "left": (-rect.left, 0),
                            "right": (width - rect.right, 0),
                            "top": (0, -rect.top),
                            "bottom": (0, height - rect.bottom),
                        }[side]
                    )
            return rect

        shape = self._grid.shape_of(video_id)

        def cut(r: Rect) -> float:
            if r.width <= 0 or r.height <= 0:
                return 1.0
            stretch = r.width / r.height / shape
            return 1 - min(stretch, 1 / stretch)

        limit = max(self._grid.tile_crop() / 100, cut(rect)) + 1e-6

        def stretched(r: Rect, side: str) -> Rect:
            if not gap_to(r, side):
                return r
            edge = {"left": 0, "right": width, "top": 0, "bottom": height}[side]
            longer = r._replace(**{side: edge})
            return longer if cut(longer) <= limit else r

        for side in ("left", "right"):
            rect = stretched(rect, side)
        across = rect
        for side in ("top", "bottom"):
            rect = stretched(rect, side)
        if rect.width >= width - 0.5 and rect.height >= height - 0.5:
            return across
        return rect

    def put_down(self) -> None:
        """Mosaic: the tile held let go of. It lands where it was shown it
        would (see landing), the others arranged around it there; with no
        room left for them, all arranged anew. Reorder to Fit is turned
        off, the others to stay in their order around it, as shown.
        Sized by hand, it is locked at that size; moved, too, with Lock
        Tiles You Move. Else, arranged again later, it is as any other."""

        holding = self._holding
        if holding is None:
            return

        self._grid.stop_reordering()
        # arranged for what came in meanwhile as it went
        self._arrange_timer.stop()
        width, height = self._grid.area_size()
        is_placed = holding.landing is not None and holding.landing[1:] == (
            width,
            height,
        )
        if is_placed:
            self._settle(holding)
            self._tiles.set_rect(holding.video_id, holding.arranged[1], width, height)
        if is_placed and holding.has_room:
            self._arranged_now()
            is_sized = self._is_sized_by_hand(holding)
            if is_sized or _setting("tile_auto_lock"):
                self._tiles.set_locked(holding.video_id, True)
            if not is_sized:
                self._keep_give(holding, width, height)
        else:
            self.arrange()
            if holding.video_id in self._tiles.locked:
                # no room for the others where it was put: its home where it
                # went instead, not back where they fit around it no more
                self._tiles.set_home_here(holding.video_id)
        self._grid.glide()
        self._grid.lay_out_again()
        self._grid.layout_changed.emit()

    def _keep_give(self, holding: _Holding, width: float, height: float) -> None:
        # a locked tile only moved: its home its own size, shown as it gave,
        # not the size it gave to, each move else leaving it smaller still
        video_id, give = holding.video_id, holding.give
        if give == 1.0 or video_id not in self._tiles.locked:
            return
        shown = Rect.of_box(self._tiles.tiles[video_id], Rect(0, 0, width, height))
        home = given_rect(shown, 1 / give, width, height)
        self._tiles.set_home(video_id, home, width, height)
        self._gives[video_id] = (self._tiles.homes[video_id], give)

    @staticmethod
    def _is_sized_by_hand(holding: _Holding) -> bool:
        # put down another size than it started: not only moved
        was, put = holding.start_rect, holding.landing and holding.landing[0]
        if put is None:
            return False
        return (
            abs(put.width - was.width) > SIZED_BY
            or abs(put.height - was.height) > SIZED_BY
        )

    def let_go(self) -> None:
        self._holding = None
        self._rest_timer.stop()
