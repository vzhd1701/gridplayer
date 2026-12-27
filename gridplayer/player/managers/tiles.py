"""What is done to the tiles of Free Tiles and Mosaic, but for dragging them, and
how they are to behave."""

from collections.abc import Callable, Iterable, Mapping

from gridplayer.params.static import GridMode, TileOverlap, TilePull
from gridplayer.player.managers.base import ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.layout.free_tiles import FreeTiles, Rect
from gridplayer.utils.qt import translate


class TilesManager(ManagerBase):
    """The tiles arranged, locked, put one over another, made to fill the room
    around them and so on, each a change of the grid's to undo. Where they are
    is the grid's (GridManager.tiles); dragged, it is by FreeTilesManager, or
    in Edit Grid."""

    name = "tiles"

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "arrange": self.arrange,
            "fit_to_window": self.fit_to_window,
            "set_overlap": self.set_overlap,
            "set_pull": self.set_pull,
            "toggle_animated": self.toggle_animated,
            "toggle_auto_lock": self.toggle_auto_lock,
            "toggle_ask_arrange": self.toggle_ask_arrange,
            "stack": self.stack_active,
            "toggle_lock": self.toggle_lock,
            "unlock_all": self.unlock_all,
            "fill_space": self.fill_space,
            "fit_to_video": self.fit_to_video,
            "make_room": self.make_room,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_overlap": lambda overlap: self.overlap() == overlap,
            "is_pull": lambda pull: self.pull() == pull,
            "is_animated": self.is_animated,
            "is_auto_lock": self.is_auto_lock,
            "is_ask_arrange": self.is_ask_arrange,
            "are_stacked": self.are_stacked,
            "can_stack": self.can_stack,
            "can_lock": self.can_lock,
            "is_locked": self.is_locked,
            "has_locked": self.has_locked,
            "can_fill_space": self.can_fill_space,
            "can_fit_to_video": self.can_fit_to_video,
            "can_make_room": self.can_make_room,
        }

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_tile_locked": self.is_locked,
            "lock_tile": self.toggle_lock,
            "fill_tile_space": self.fill_space,
            "is_tile_space_fillable": self.can_fill_space,
            "fit_tile_to_video": self.fit_to_video,
            "is_tile_fittable": self.can_fit_to_video,
        }

    @property
    def _tiles(self) -> FreeTiles:
        return self._app.grid.tiles

    def _active_id(self) -> str | None:
        block = self._app.active_block.block
        return block.video_id if block is not None else None

    def arrange(self) -> None:
        """The tiles not locked laid out anew around those that are, on a
        page the shape of the area (see arrange_around): the videos in the
        order they are read in, row by row for rows and column by column
        for columns, or with Reorder to Fit in the order that shows them
        best; each picture cut by up to the Crop Limit to fill the room,
        and by no more than that does."""

        if not self._app.grid.is_free():
            return

        with self._app.grid.undoable():
            self._app.grid.arrange_tiles()
            self._app.grid.layout_changed.emit()

    def fit_to_window(self) -> None:
        """The tiles made as big as the window lets them, all together, as
        they are placed among themselves: no room left around them. Those
        locked too, as a window made bigger makes them."""

        if not self._app.grid.is_mode(GridMode.FREE):
            return

        with self._app.grid.undoable():
            self._tiles.fill(*self._app.grid.area_size())
            self._tiles.fit_to_page()
            self._app.grid.tiles_placed()
            self._app.grid.lay_out_again()
            self._app.grid.layout_changed.emit()

    # --- the settings ---

    def overlap(self) -> TileOverlap:
        return PlaylistSettings().get("playlist/tile_overlap")

    def set_overlap(self, overlap: TileOverlap) -> None:
        PlaylistSettings().set("playlist/tile_overlap", overlap)

    def _is_overlap_on(self) -> bool:
        return self.overlap() == TileOverlap.ON

    def pull(self) -> TilePull:
        return PlaylistSettings().get("playlist/tile_pull")

    def set_pull(self, pull: TilePull) -> None:
        PlaylistSettings().set("playlist/tile_pull", pull)

    def is_animated(self) -> bool:
        return PlaylistSettings().get("playlist/tile_animate")

    def toggle_animated(self) -> None:
        PlaylistSettings().set("playlist/tile_animate", not self.is_animated())

    def is_auto_lock(self) -> bool:
        return PlaylistSettings().get("playlist/tile_auto_lock")

    def toggle_auto_lock(self) -> None:
        PlaylistSettings().set("playlist/tile_auto_lock", not self.is_auto_lock())

    def is_ask_arrange(self) -> bool:
        return PlaylistSettings().get("playlist/tile_ask_arrange")

    def toggle_ask_arrange(self) -> None:
        PlaylistSettings().set("playlist/tile_ask_arrange", not self.is_ask_arrange())

    # --- one over another ---

    def _tile(self, video_id: str | None = None) -> str | None:
        """A video, the active one by default, with a tile to move or size
        by hand now."""

        video_id = video_id or self._active_id()
        if not self._app.grid.is_free() or self._app.single_mode.is_on:
            return None
        return video_id if video_id in self._tiles.tiles else None

    def are_stacked(self) -> bool:
        """In Free Tiles, whether one tile can go over another, or is: to
        be put in front of the others, or behind them."""

        # in Mosaic, never: they are arranged apart
        return self._app.grid.is_mode(GridMode.FREE) and (
            self._is_overlap_on() or self._tiles.is_stacked()
        )

    def can_stack(self, where: str) -> bool:
        """Whether the active video's tile is under another, to be put in
        front ("front"), or over another, to be put behind ("back")."""

        video_id = self._tile()
        if video_id is None:
            return False
        if where == "front":
            return self._tiles.is_under(video_id)
        return self._tiles.is_over(video_id)

    def can_stack_any(self, where: str, video_ids: Iterable[str]) -> bool:
        """Whether one of these videos' tiles is under a tile not of theirs,
        to be put in front ("front"), or over one, to be put behind
        ("back"): one over the other alone, they stay as they are."""

        return self._stackable(video_ids, where == "front") != []

    def _stackable(self, video_ids: Iterable[str], is_front: bool) -> list[str]:
        """These videos' tiles, back to front, where one of them is under a
        tile not of theirs (is_front), or over one; else none."""

        wanted = {self._tile(video_id) for video_id in video_ids} - {None}
        order = [video_id for video_id in self._tiles.tiles if video_id in wanted]

        tiles = self._tiles
        test = tiles.is_under if is_front else tiles.is_over
        if any(test(video_id, wanted) for video_id in order):
            return order
        return []

    def stack_active(self, where: str) -> None:
        video_id = self._tile()
        if video_id is not None:
            self.stack(video_id, where == "front")

    def stack(self, video_id: str, is_front: bool) -> None:
        """A tile put in front of the others it is under, or behind those it
        is over (see FreeTiles.stack)."""

        tiles = self._tiles
        if video_id not in tiles.tiles:
            return
        if not (tiles.is_under(video_id) if is_front else tiles.is_over(video_id)):
            return

        with self._app.grid.undoable():
            tiles.stack(video_id, is_front)
        self._app.grid.lay_out_again()

    def stack_all(self, video_ids: Iterable[str], is_front: bool) -> None:
        """Tiles put in front of the others, or behind them, as one change,
        kept in their own order: raised from the back one on, or lowered
        from the front one on. Only where one of them is under a tile not
        of theirs, or over one (see can_stack_any)."""

        order = self._stackable(video_ids, is_front)
        if not order:
            return

        with self._app.grid.undoable():
            for video_id in order if is_front else reversed(order):
                self._tiles.stack(video_id, is_front)
        self._app.grid.lay_out_again()

    def bring_to_front(self, video_id: str) -> None:
        """A tile in front of the others, as one being moved or sized over
        them is: part of that change (see begin_grid_change)."""

        if video_id in self._tiles.tiles and self._tiles.is_under(video_id):
            self._tiles.stack(video_id, True)
            self._app.grid.lay_out_again()

    # --- locked ---

    def can_lock(self) -> bool:
        return self._tile() is not None

    def is_locked(self, video_id: str | None = None) -> bool:
        return (video_id or self._active_id()) in self._tiles.locked

    def toggle_lock(self, video_id: str | None = None) -> None:
        """A video's tile, the active one's by default, locked, in front of
        the others, or let go of (see FreeTiles)."""

        video_id = self._tile(video_id)
        if video_id is not None:
            self.set_locked(video_id, video_id not in self._tiles.locked)

    def set_locked(self, video_id: str, is_locked: bool) -> None:
        if video_id not in self._tiles.tiles:
            return

        # in Mosaic too, nothing moves for it: the others are
        # arranged around it, or it with them, at the next change
        with self._app.grid.undoable():
            self._tiles.set_locked(video_id, is_locked)
        self._app.grid.lay_out_again()

    def has_locked(self) -> bool:
        return self._app.grid.is_free() and bool(
            self._tiles.locked & self._tiles.tiles.keys()
        )

    def unlock_all(self) -> None:
        """Every tile let go of, as one change: in Mosaic, arranged with
        the others again at the next change."""

        if not self.has_locked():
            return
        with self._app.grid.undoable():
            self._tiles.unlock_all()
        self._app.grid.lay_out_again()
        self._app.grid.layout_changed.emit()

    # --- the room around one ---

    def _sizable(self, video_id: str | None) -> str | None:
        # a video's tile, the active one's by default, to size: not locked,
        # nor arranged after each change, which would undo it
        video_id = self._tile(video_id)
        if (
            video_id is None
            or video_id in self._tiles.locked
            or self._app.grid.is_mode(GridMode.MOSAIC)
        ):
            return None
        return video_id

    def _room_around(self, video_id: str) -> Rect | None:
        # the most room the tile has, the tiles as they are shown
        return self._tiles.filled(*self._app.grid.area_size()).room_around(video_id)

    def can_fill_space(self, video_id: str | None = None) -> bool:
        """Whether a video's tile, the active one's by default, has room
        around it to fill."""

        video_id = self._sizable(video_id)
        return video_id is not None and self._room_around(video_id) is not None

    def fill_space(self, video_id: str | None = None) -> None:
        """A video's tile, the active one's by default, made as big as the
        room around it lets it (see FreeTiles.room_around)."""

        video_id = self._sizable(video_id)
        if video_id is None:
            return
        room = self._room_around(video_id)
        if room is None:
            return

        with self._app.grid.undoable():
            self._tiles.fill(*self._app.grid.area_size())
            self._tiles.set_rect(video_id, room, self._tiles.page_shape, 1)
            self._app.grid.tiles_placed()
        self._app.grid.lay_out_again()

    def can_fit_to_video(self, video_id: str | None = None) -> bool:
        """Whether a video's tile, the active one's by default, is not its
        video's shape, the shape known."""

        video_id = self._sizable(video_id)
        return (
            video_id is not None
            and self._app.grid.is_shape_known(video_id)
            and not self._tiles.is_shaped(video_id, self._app.grid.shape_of(video_id))
        )

    def fit_to_video(self, video_id: str | None = None) -> None:
        """A video's tile, the active one's by default, made its video's
        shape, as big as it can be inside the tile it had, in the middle of
        it: the bars beside the picture cut off."""

        video_id = self._sizable(video_id)
        if video_id is None or not self.can_fit_to_video(video_id):
            return

        with self._app.grid.undoable():
            self._tiles.fill(*self._app.grid.area_size())
            self._tiles.fit_shape(video_id, self._app.grid.shape_of(video_id))
            self._app.grid.tiles_placed()
        self._app.grid.lay_out_again()

    def can_make_room(self) -> bool:
        """Whether the active video's tile is over another not locked, or
        under, for room to be made for it (see make_room)."""

        video_id = self._tile()
        return (
            video_id is not None
            and not self._app.grid.is_mode(GridMode.MOSAIC)
            and self._tiles.is_crowded(video_id)
        )

    def make_room(self) -> None:
        """The tiles the active video's is over, or under, set aside: each
        made smaller in its own place, or put where there is room (see
        FreeTiles.make_room). With too little room, all of them arranged,
        asked first as the playlist says."""

        video_id = self._tile()
        if video_id is None or not self.can_make_room():
            return

        width, height = self._app.grid.area_size()
        tiles = self._tiles.filled(width, height)
        if tiles.make_room(video_id):
            with self._app.grid.undoable():
                self._tiles.tiles = tiles.tiles
                self._tiles.set_page(width, height)
                self._app.grid.tiles_placed()
            self._app.grid.lay_out_again()
            return

        if not self.is_ask_arrange() or self._app.grid.ask_to_arrange(
            translate("Dialog - Free Tiles", "No room for the tiles it covers.")
        ):
            self.arrange()
