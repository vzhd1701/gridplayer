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

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._snapshots: dict[int, Snapshot] = {}

        self._ctx.snapshots = self.snapshots

    def snapshots(self):
        return self._snapshots

    @property
    def does(self):
        return {
            "save": self.cmd_save_snapshot,
            "delete": self.cmd_delete_snapshot,
            "load": self.cmd_load_snapshot,
        }

    @property
    def asks(self):
        return {
            "has": self.is_snapshot_exists,
        }

    def cmd_save_snapshot(self, _id):
        if not self._ctx.video_blocks.is_all_initialized:
            self.warning.emit(
                translate(
                    "Warning", "Cannot save snapshot unless all videos are initialized"
                )
            )
            return

        blocks = self._ctx.video_blocks.blocks_for_ids(
            self._ctx.commands.layout_order()
        )
        self._snapshots[_id] = Snapshot(
            grid_state=self._ctx.grid_state.copy(),
            videos=[v.video_params.copy() for v in blocks],
        )

    def cmd_delete_snapshot(self, _id):
        self._snapshots.pop(_id, None)

    def cmd_load_snapshot(self, _id):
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

    def is_snapshot_exists(self, _id):
        return _id in self._snapshots

    def set_snapshots(self, snapshots):
        self._snapshots = snapshots

    def clear_snapshots(self):
        self._snapshots.clear()
