from gridplayer.params.keymap import drop_switch_modifier
from gridplayer.params.static import GridMode
from gridplayer.player.managers.layout_edit import LayoutEditManager
from gridplayer.widgets.layout_editor import LayoutEditor
from gridplayer.widgets.tile_editor import TileEditor, TileSettings


class TileEditManager(LayoutEditManager[TileEditor]):
    """Edit Grid in Free Tiles: its tiles moved and sized by hand in a
    TileEditor over them, until Done, as they are outside it (see
    FreeTilesManager), with the keys too, and swapped. Each drag is one change to undo,
    and so are the arrow keys pressed one after another.

    Another grid is made Free Tiles first, its cells the tiles, which Undo
    takes back.
    """

    name = "tile_edit"

    is_tiles = True

    def cmd_edit_free_tiles(
        self, switched_from: LayoutEditor | None = None, mode: GridMode = GridMode.FREE
    ) -> None:
        """The tiles edited, made Free Tiles first, or Mosaic, from
        another grid."""

        if self.is_editing():
            self.stop()
            return

        if not self._app.single_mode.is_on and not self._app.grid.is_free():
            # the cells made tiles where they are, which Undo takes back
            self._app.grid.cmd_set_grid_mode(mode)
        if self._app.grid.free_page() is None:
            return

        editor = TileEditor(
            drag_of=self._app.free_tiles.tile_drag_of,
            settings=TileSettings(
                overlap=self._app.tiles.overlap,
                set_overlap=self._app.tiles.set_overlap,
                resize=self._app.grid.tile_resize,
                set_resize=self._app.grid.cmd_set_tile_resize,
                crop=self._app.grid.tile_crop,
                set_crop=self._app.grid.cmd_set_tile_crop,
                is_reordered=self._app.grid.is_reordered,
                set_reordered=self._set_reordered,
                is_mosaic=lambda: self._app.grid.is_mode(GridMode.MOSAIC),
                is_snapping=self._app.grid_lines.is_snapping,
                set_snapping=self._set_snapping,
                snaps=self._app.free_tiles.tile_snaps,
                set_snaps=self._app.free_tiles.set_tile_snaps,
                pull=self._app.tiles.pull,
                set_pull=self._app.tiles.set_pull,
                is_animated=self._app.tiles.is_animated,
                set_animated=self._set_animated,
                is_auto_lock=self._app.tiles.is_auto_lock,
                set_auto_lock=self._set_auto_lock,
            ),
            swap_key=drop_switch_modifier,
            can_undo=self._app.grid.can_undo,
            can_redo=self._app.grid.can_redo,
            can_reopen=self._app.closed_videos.has_any,
            parent=self.parent(),
        )
        editor.tiles_changed.connect(self._refreshing(self._app.grid.set_free_tiles))
        editor.front_requested.connect(self._refreshing(self._app.tiles.bring_to_front))
        editor.change_started.connect(self._app.grid.begin_grid_change)
        editor.change_finished.connect(self._refreshing(self._app.grid.end_grid_change))
        # the tiles as they were: nothing to undo
        editor.change_cancelled.connect(
            self._refreshing(self._app.grid.cancel_grid_change)
        )
        editor.stack_requested.connect(self._refreshing(self._app.tiles.stack))
        editor.lock_requested.connect(self._refreshing(self._app.tiles.set_locked))
        editor.close_requested.connect(self._close_video)
        editor.swap_requested.connect(self._swap)
        editor.arrange_requested.connect(self._app.tiles.arrange)
        editor.fit_requested.connect(self._app.tiles.fit_to_window)
        self._open(editor, switched_from)

    def refresh(self) -> None:
        """The editor where the tiles' page is, with the tiles as they are
        now: the cells' instead once the grid is a Fixed Grid, done with
        once it is neither, or in Single Mode."""

        if self._editor is None:
            return

        page = self._app.grid.free_page()
        if page is None:
            self._leave()
            return

        names = {}
        for video_id in page.tiles.tiles:
            name = self._name_of(video_id)
            if name is not None:
                names[video_id] = name

        self._editor.setGeometry(page.rect)
        # in Mosaic, where the tile held would land, on the same page
        landing = self._app.grid.free_tile_landing()
        self._editor.set_tiles(page.tiles, names, landing)

    def _set_animated(self, is_animated: bool) -> None:
        if self._app.tiles.is_animated() != is_animated:
            self._app.tiles.toggle_animated()

    def _set_auto_lock(self, is_auto_lock: bool) -> None:
        if self._app.tiles.is_auto_lock() != is_auto_lock:
            self._app.tiles.toggle_auto_lock()

    def _set_snapping(self, is_snapping: bool) -> None:
        if self._app.grid_lines.is_snapping() != is_snapping:
            self._app.grid_lines.toggle_snapping()

    def _set_reordered(self, is_reordered: bool) -> None:
        if self._app.grid.is_reordered() != is_reordered:
            self._app.grid.cmd_switch_is_grid_reorder()

    def _swap(self, video_id: str, other_id: str) -> None:
        # as a video dropped on another: they trade tiles, one change
        blocks = self._ctx.video_blocks
        block, other = blocks.by_video_id(video_id), blocks.by_video_id(other_id)
        if block is not None and other is not None:
            # the editor refreshed with the grid laid out again
            self._app.grid.cmd_layout_drop(
                [], block, other, zone=None, is_replace=False
            )
