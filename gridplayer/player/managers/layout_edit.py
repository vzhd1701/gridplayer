from collections.abc import Callable, Mapping
from typing import Any, Generic, TypeVar

from PyQt6.QtCore import QCoreApplication, QEvent, QTimer
from PyQt6.QtGui import QKeyEvent, QKeySequence, QShortcutEvent

from gridplayer.params.static import (
    TILE_CROPS,
    GridMode,
    TileOverlap,
    TilePull,
    TileResize,
    TileSnap,
)
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.utils.keymap import key_sequence_from_event, normalize_key_sequence
from gridplayer.widgets.layout_editor import LayoutEditor, keys_text

# the player's actions its keys still do while the layout is edited, by
# what the editor's buttons for them do
EDITOR_ACTIONS = {
    "undo": "grid.undo",
    "redo": "grid.redo",
    "reopen": "video.reopen_closed",
}
# and those of what the editors' bars set, shown there as their keys set
# it, or of what the tiles are, changed with no button of its own there
SETTING_ACTIONS = (
    "grid.lines.snap",
    *(f"tiles.snap.{snap.value}" for snap in TileSnap),
    *(f"tiles.overlap.{overlap.value}" for overlap in TileOverlap),
    *(f"tiles.window_resize.{resize.value}" for resize in TileResize),
    *(f"tiles.crop.{crop}" for crop in TILE_CROPS),
    *(f"tiles.pull.{pull.value}" for pull in TilePull),
    "tiles.animate",
    "tiles.lock_when_moved",
    "tiles.unlock_all",
    "grid.reorder_to_fit",
)


EditorT = TypeVar("EditorT", bound=LayoutEditor)


class LayoutEditManager(ManagerBase, Generic[EditorT]):
    """An editor of the layout over the grid (see LayoutEditor), until
    Done: Edit Grid's (GridEditManager) or Edit Tiles' (TileEditManager).

    While it lasts, the videos' overlays are hidden: the editor draws their
    names instead. Each change is one to undo, with the player's own keys
    for it or the editor's buttons. A video closed from it is not: Reopen
    Closed Video, beside them, opens it again.
    """

    # which it edits, of the two: Free Tiles, or a Fixed Grid
    is_tiles = False

    # the editors of the cells and the tiles: each changed with the grid,
    # and gone with it
    connections = (
        ("grid.layout_changed", "refresh"),
        ("grid.tiles_settled", "refresh"),
        ("grid.undo_changed", "update_undo"),
        ("grid_lines.snapping_changed", "update_settings"),
        ("closed_videos.changed", "update_undo"),
        ("video_blocks.video_count_changed", "refresh"),
        ("video_blocks.videos_reloaded", "refresh"),
        ("single_mode.mode_changed", "refresh"),
        ("playlist.grid_state_loaded", "stop"),
        ("snapshots.grid_state_loaded", "stop"),
    )

    event_filters = (
        # the editors of the cells and tiles follow the player as it moves
        EventFilter(FilterScope.PLAYER, 50),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._editor: EditorT | None = None

        # the player moved or resized: once its grid has been laid out
        self._follow_timer = QTimer(self)
        self._follow_timer.setSingleShot(True)
        self._follow_timer.setInterval(0)
        self._follow_timer.timeout.connect(self.refresh)

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.Move: self._follow,
            QEvent.Type.Resize: self._follow,
        }

    def _follow(self) -> None:
        if self._editor is not None:
            self._follow_timer.start()

    def is_editing(self) -> bool:
        return self._editor is not None

    def _open(self, editor: EditorT, switched_from: LayoutEditor | None = None) -> None:
        """The editor shown over the grid, the overlays hidden; going on
        from the other kind of editor, if switched from it (see
        LayoutEditor.continue_from)."""

        self._app.video_blocks.set_overlays_suppressed(True)

        actions = self._app.actions.by_id
        for button, name in EDITOR_ACTIONS.items():
            getattr(editor, f"{button}_requested").connect(actions[name].trigger)
        editor.done.connect(self.stop)
        editor.kind_requested.connect(self._switch)
        editor.key_pressed.connect(self._key_pressed)
        editor.set_action_keys(
            {
                # the first key, if any
                button: keys_text(*actions[name].shortcuts()[:1])
                for button, name in EDITOR_ACTIONS.items()
            }
        )
        self._editor = editor

        self.refresh()
        if switched_from is not None:
            editor.continue_from(switched_from)
        editor.show()
        editor.raise_()
        editor.activateWindow()
        editor.setFocus()

    def stop(self, is_switching: bool = False) -> None:
        """The editor gone; for the other kind of editor (is_switching), the
        overlays left hidden, for it."""

        if self._editor is None:
            return

        editor, self._editor = self._editor, None
        editor.finish()
        self._closing(editor)
        editor.hide()
        editor.deleteLater()

        if is_switching:
            return

        self._restore_overlay()
        self.parent().activateWindow()

    def _restore_overlay(self) -> None:
        self._app.video_blocks.set_overlays_suppressed(False)

    def _switch(self, mode: GridMode) -> None:
        """The layout made that mode, from the switch on the bar: a Fixed
        Grid, its cells edited, or Free Tiles or Mosaic, their tiles. From
        one of those to the other, the same editor; else the other kind,
        the bar where it was."""

        is_tiles = mode != GridMode.FIXED
        if is_tiles and self.is_tiles:
            self._app.grid.cmd_set_grid_mode(mode)
            self.refresh()
            return

        editor = self._editor
        self.stop(is_switching=True)
        if is_tiles:
            self._app.tile_edit.cmd_edit_free_tiles(editor, mode)
        else:
            self._app.grid_edit.cmd_edit_grid_cells(editor)

        if not self._app.grid_edit.is_editing_grid():
            # it could not be made that kind: nothing to edit, the overlays
            # back
            self._restore_overlay()

    def _leave(self) -> None:
        """The layout no longer the kind edited, undone or redone, say: the
        other kind's editor, if it is that, else done."""

        if self._app.single_mode.is_on:
            self.stop()
        elif self._app.grid.is_free() and not self.is_tiles:
            self._switch(GridMode.FREE)
        elif self._app.grid.is_fixed() and self.is_tiles:
            self._switch(GridMode.FIXED)
        else:
            # an Auto grid again, or the kind edited with nothing of it to
            # edit now, no room for the tiles: done
            self.stop()

    def _closing(self, editor: LayoutEditor) -> None:
        """The editor going, before the overlays come back."""

    def refresh(self) -> None:
        """The editor where the grid is, with what it edits as it is now;
        done with, once there is nothing of it to edit."""

        raise NotImplementedError

    def _refreshing(self, command: Callable[..., object]) -> Callable[..., None]:
        """A command of the editor's, the editor shown the grid as it leaves
        it: those changing it by hand only lay it out again, with nothing
        said (see layout_changed)."""

        def run(*args: object) -> None:
            command(*args)
            self.refresh()

        return run

    def update_undo(self) -> None:
        # what there is to undo, known once a change has been made
        if self._editor is not None:
            self._editor.update_undo()

    def update_settings(self) -> None:
        # what the bar sets, turned by a key, say
        if self._editor is not None:
            self._editor.update_settings()

    def _close_video(self, video_id: str) -> None:
        block = self._ctx.video_blocks.by_video_id(video_id)
        if block is not None:
            block.close()

    def _name_of(self, video_id: str) -> str | None:
        block = self._ctx.video_blocks.by_video_id(video_id)
        if block is None:
            return None
        return block.title or block.video_params.uri_name

    def _key_pressed(self, event: QKeyEvent) -> None:
        sequence = key_sequence_from_event(event)
        if sequence is None:
            return
        for name in (*EDITOR_ACTIONS.values(), *SETTING_ACTIONS):
            action = self._app.actions.by_id[name]
            if sequence in map(normalize_key_sequence, action.shortcuts()):
                action.trigger()
                self.update_settings()
                return

        # Any other key of the player's. The editor being a tool window of
        # the player's, Qt gives those keys to the player's actions itself,
        # and they never reach it; but not always (macOS, CI's offscreen
        # runs). One that did, Qt didn't take: given as Qt would have, to
        # the action, which may give a key it shares to another
        for action in self._app.actions.by_id.values():
            if sequence in map(normalize_key_sequence, action.shortcuts()):
                QCoreApplication.sendEvent(
                    action, QShortcutEvent(QKeySequence(sequence), None, False)
                )
                return
