from collections.abc import Callable, Mapping
from typing import Any

from PyQt6.QtCore import pyqtSignal

from gridplayer.models.grid_state import GridState
from gridplayer.models.playlist import Snapshot
from gridplayer.player.managers.base import ManagerBase
from gridplayer.utils.qt import translate


class SnapshotsManager(ManagerBase):
    name = "snapshots"

    warning = pyqtSignal(str)
    grid_state_loaded = pyqtSignal(GridState)

    connections = (
        ("grid_state_loaded", "grid.set_grid_state"),
        ("video_blocks.video_count_changed", "clear_snapshots"),
        ("warning", "dialogs.warning"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._snapshots: dict[int, Snapshot] = {}

    def snapshots(self) -> dict[int, Snapshot]:
        return self._snapshots

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "save": self.cmd_save_snapshot,
            "delete": self.cmd_delete_snapshot,
            "load": self.cmd_load_snapshot,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "has": self.is_snapshot_exists,
        }

    def cmd_save_snapshot(self, _id: int) -> None:
        if not self._ctx.video_blocks.is_all_initialized:
            self.warning.emit(
                translate(
                    "Warning", "Cannot save snapshot unless all videos are initialized"
                )
            )
            return

        blocks = self._ctx.video_blocks.blocks_for_ids(self._app.grid.layout_order())
        self._snapshots[_id] = Snapshot(
            grid_state=self._app.grid.grid_state().model_copy(),
            videos=[v.video_to_keep.model_copy() for v in blocks],
        )

    def cmd_delete_snapshot(self, _id: int) -> None:
        self._snapshots.pop(_id, None)

    def cmd_load_snapshot(self, _id: int) -> None:
        if _id not in self._snapshots:
            return

        if not self._ctx.video_blocks.is_all_initialized:
            self.warning.emit(
                translate(
                    "Warning", "Cannot load snapshot unless all videos are initialized"
                )
            )
            return

        snapshot = self._snapshots[_id]

        # each video's own view, not the one they were synced to, also for
        # those that are loaded again for it
        self._app.video_blocks.forget_synced_view()

        if len(snapshot.videos) != len(self._ctx.video_blocks):
            raise RuntimeError(
                "Snapshot has different number of videos than current playlist"
            )

        for vs in snapshot.videos:
            cur_video = self._ctx.video_blocks.by_video_id(vs.id)
            if cur_video is None:
                raise RuntimeError(f"Snapshot video with id {vs.id} not found")
            cur_video.apply_snapshot(vs)

        self.grid_state_loaded.emit(snapshot.grid_state)

    def is_snapshot_exists(self, _id: int) -> bool:
        return _id in self._snapshots

    def set_snapshots(self, snapshots: dict[int, Snapshot]) -> None:
        self._snapshots = snapshots

    def clear_snapshots(self) -> None:
        self._snapshots.clear()
