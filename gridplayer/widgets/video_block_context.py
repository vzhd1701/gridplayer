"""What a video block and its parts are given of the player around them, as `ctx`:
types only, the player is a layer above them."""

from typing import TYPE_CHECKING, Protocol

from PyQt6.QtCore import QPoint, QRect

from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.stream import Stream
from gridplayer.models.video import Video
from gridplayer.utils.video.aspect_calc import SyncedView

if TYPE_CHECKING:
    from gridplayer.dialogs.block_dialogs import BlockDialogs
    from gridplayer.player.managers.actions import ActionsManager
    from gridplayer.player.managers.bookmarks import BookmarksRegistry
    from gridplayer.player.managers.lists import MediaListsRegistry
    from gridplayer.player.managers.video_blocks import VideoBlocks
    from gridplayer.widgets.grid_span_picker import GridSpanPicker
    from gridplayer.widgets.video_block import VideoBlock


class BlockCommands(Protocol):
    """The managers' commands a video block calls, by their bare names."""

    def warning(self, message: str, /) -> None: ...

    def add_stream(self, stream: Stream, /) -> str: ...
    def stream_failure(self, url: str, /) -> str | None: ...

    def read_for_cell(self, video: Video, /) -> None: ...
    def list_window_for(self, block: "VideoBlock", /) -> None: ...
    def open_video_parameters_for(self, video_id: str, /) -> None: ...

    def is_grid_cell_steppable(self, step: str, video_id: str, /) -> bool: ...
    def step_grid_cell(self, step: str, video_id: str, /) -> None: ...
    def pick_grid_cell_span(
        self, video_id: str, under: QRect, /
    ) -> "GridSpanPicker | None": ...

    def is_tile_locked(self, video_id: str, /) -> bool: ...
    def is_tile_space_fillable(self, video_id: str, /) -> bool: ...
    def is_tile_fittable(self, video_id: str, /) -> bool: ...
    def lock_tile(self, video_id: str, /) -> None: ...
    def fill_tile_space(self, video_id: str, /) -> None: ...
    def fit_tile_to_video(self, video_id: str, /) -> None: ...


class BlockContext(Protocol):
    @property
    def commands(self) -> BlockCommands: ...

    dialogs: "BlockDialogs"
    actions_manager: "ActionsManager"

    bookmarks: "BookmarksRegistry"
    lists: "MediaListsRegistry"
    video_blocks: "VideoBlocks"

    overlay: OverlayRules
    is_overlay_suppressed: bool
    is_drag_ui: bool
    is_video_decoding_stopped: bool
    synced_view: SyncedView | None
    # where the menu was opened, while it is
    context_menu_pos: QPoint | None
