from collections.abc import Callable, Sequence
from functools import partial
from typing import Any

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget

from gridplayer.player.manager import ManagersManager
from gridplayer.player.managers.actions import ActionsManager
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.add_videos import AddVideosManager
from gridplayer.player.managers.background import BackgroundManager
from gridplayer.player.managers.base import FilterScope, ManagerBase
from gridplayer.player.managers.bookmarks import BookmarksManager
from gridplayer.player.managers.closed_videos import ClosedVideosManager
from gridplayer.player.managers.delete_file import DeleteFileManager
from gridplayer.player.managers.dialogs import DialogsManager
from gridplayer.player.managers.drag_n_drop import DragNDropManager
from gridplayer.player.managers.duplicate import DuplicateManager
from gridplayer.player.managers.free_tiles import FreeTilesManager
from gridplayer.player.managers.gpu_reset import GpuResetManager
from gridplayer.player.managers.grid import GridManager
from gridplayer.player.managers.grid_edit import GridEditManager
from gridplayer.player.managers.grid_lines import GridLinesManager
from gridplayer.player.managers.grid_templates import GridTemplatesManager
from gridplayer.player.managers.instance_listener import InstanceListenerManager
from gridplayer.player.managers.lists import ListsManager
from gridplayer.player.managers.locations import LocationsManager
from gridplayer.player.managers.log import LogManager
from gridplayer.player.managers.macos_fileopen import MacOSFileOpenManager
from gridplayer.player.managers.media_session import MediaSessionManager
from gridplayer.player.managers.menu import MenuManager
from gridplayer.player.managers.mouse_hide import MouseHideManager
from gridplayer.player.managers.pan import PanManager
from gridplayer.player.managers.playlist import PlaylistManager
from gridplayer.player.managers.recent_list import RecentListManager
from gridplayer.player.managers.screensaver import ScreensaverManager
from gridplayer.player.managers.settings import SettingsManager
from gridplayer.player.managers.single_mode import SingleModeManager
from gridplayer.player.managers.snapshots import SnapshotsManager
from gridplayer.player.managers.stream_proxy import StreamProxyManager
from gridplayer.player.managers.tile_edit import TileEditManager
from gridplayer.player.managers.tiles import TilesManager
from gridplayer.player.managers.tray import TrayManager
from gridplayer.player.managers.update_check import UpdateCheckManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.player.managers.video_driver import VideoDriverManager
from gridplayer.player.managers.video_parameters import VideoParametersManager
from gridplayer.player.managers.window_state import WindowStateManager
from gridplayer.player.managers.ytdlp_update import YtdlpUpdateManager
from gridplayer.player.managers.zoom_select import ZoomSelectManager
from gridplayer.player.wiring import PLATFORMS, Declarations, current_platform
from gridplayer.settings import Settings
from gridplayer.utils.qt import CAPTION_AS_BACKGROUND
from gridplayer.widgets.video_block_parts import part_classes

# What a player is made of. The order a manager's `after` doesn't settle:
# managers are made, started and connected in it, which is the order a
# signal's slots are called in (see docs/wiring/MANAGERS.md).
MANAGERS: tuple[type[ManagerBase], ...] = (
    VideoDriverManager,
    WindowStateManager,
    VideoBlocksManager,
    GridManager,
    TilesManager,
    GridTemplatesManager,
    GridLinesManager,
    FreeTilesManager,
    GridEditManager,
    BackgroundManager,
    TileEditManager,
    PlaylistManager,
    SnapshotsManager,
    ClosedVideosManager,
    BookmarksManager,
    ListsManager,
    ScreensaverManager,
    ActiveBlockManager,
    LocationsManager,
    DeleteFileManager,
    DuplicateManager,
    VideoParametersManager,
    MouseHideManager,
    DragNDropManager,
    PanManager,
    ZoomSelectManager,
    SingleModeManager,
    LogManager,
    StreamProxyManager,
    AddVideosManager,
    RecentListManager,
    DialogsManager,
    SettingsManager,
    ActionsManager,
    MenuManager,
    MediaSessionManager,
    TrayManager,
    UpdateCheckManager,
    YtdlpUpdateManager,
    GpuResetManager,
    MacOSFileOpenManager,
    InstanceListenerManager,
)


# those registered: plugins'
_registered: list[type[ManagerBase]] = []


def register(manager: type[ManagerBase]) -> Callable[[], None]:
    """One more, a plugin's. Before the player is made.

    It is made before the actions, which look up their commands as they are
    made, so it can't be `after` them or anything later; and on every
    system, or its actions would name what isn't there."""

    if manager.platforms != frozenset(PLATFORMS):
        raise ValueError(f"{manager.name} is not for every system")

    known = _with_registered(*_registered, manager)
    order = made_order(known, known)
    if order.index(manager) > order.index(ActionsManager):
        raise ValueError(f"{manager.name} is made after the actions")

    _registered.append(manager)

    return partial(_registered.remove, manager)


def _with_registered(*registered: type[ManagerBase]) -> list[type[ManagerBase]]:
    """The player's managers and these, right before the actions."""

    at = MANAGERS.index(ActionsManager)
    return [*MANAGERS[:at], *registered, *MANAGERS[at:]]


def made_order(
    managers: Sequence[type[ManagerBase]], known: Sequence[type[ManagerBase]]
) -> list[type[ManagerBase]]:
    """`managers` in the order they are made: each after those its `after`
    names, the order given where that leaves it open. A name in `after` of
    one only some platforms have is passed over where it is missing; one of
    no manager in `known` is an error, as are two waiting on each other."""

    names = [m.name for m in known]
    if "" in names or len(set(names)) != len(names):
        raise ValueError(f"managers named twice or not at all: {sorted(names)}")
    for manager in managers:
        unknown = [n for n in manager.after if n not in names]
        if unknown:
            raise ValueError(f"{manager.name} is made after no manager {unknown}")

    present = {m.name for m in managers}
    made: list[type[ManagerBase]] = []
    waiting = list(managers)
    while waiting:
        done = {m.name for m in made}
        ready = next(
            (m for m in waiting if all(n in done or n not in present for n in m.after)),
            None,
        )
        if ready is None:
            raise ValueError(
                f"managers waiting on each other: {[m.name for m in waiting]}"
            )
        waiting.remove(ready)
        made.append(ready)
    return made


def _filters(managers: dict[str, type[ManagerBase]], scope: FilterScope) -> list[str]:
    """The managers filtering `scope`'s events, by their place in it."""

    placed = [
        (event_filter.place, made, name)
        for made, (name, manager) in enumerate(managers.items())
        for event_filter in manager.event_filters
        if event_filter.scope is scope
    ]
    return [name for _, _, name in sorted(placed)]


def declared(platform: str) -> Declarations:
    """The managers a player is made of on `platform`, what they connect
    and which filter events: see docs/wiring/MANAGERS.md for all of it."""

    known = _with_registered(*_registered)
    on_platform = [m for m in known if platform in m.platforms]
    managers = {m.name: m for m in made_order(on_platform, known)}

    return Declarations(
        managers=managers,
        connections={
            n: list(m.connections) for n, m in managers.items() if m.connections
        },
        event_filters=_filters(managers, FilterScope.PLAYER),
        global_event_filters=_filters(managers, FilterScope.APP),
        block_parts=part_classes(),
        of_plugins=frozenset(m.name for m in _registered),
    )


class Player(QWidget, ManagersManager):
    arguments_received = pyqtSignal(list)
    restore_requested = pyqtSignal()
    update_check_requested = pyqtSignal()

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # before anything goes by them
        Settings().hold()

        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        # the title bar over the videos is the background, not a dialog's
        self.setProperty(CAPTION_AS_BACKGROUND, True)

        declarations = declared(current_platform())
        self.managers = declarations.managers
        self.connections = declarations.connections
        self.event_filters = declarations.event_filters
        self.global_event_filters = declarations.global_event_filters
        self.block_parts = declarations.block_parts

        self.init()

    def process_arguments(self, argv: list[str]) -> None:
        self.arguments_received.emit(argv)

    def restore_last_playlist(self) -> None:
        self.restore_requested.emit()

    def check_for_updates(self) -> None:
        self.update_check_requested.emit()
