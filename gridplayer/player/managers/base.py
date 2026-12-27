import inspect
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING, Any, ClassVar

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt
from PyQt6.QtGui import QWindow
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.player.app import App
from gridplayer.player.wiring import PLATFORMS
from gridplayer.widgets.video_overlay import OverlayBlock

if TYPE_CHECKING:
    from gridplayer.player.manager import PlayerContext


# how many arguments each handler of an event_map takes, by its function:
# asked of inspect once, not at every event (a move of the mouse is a dozen)
_param_counts: dict[object, int] = {}


def _param_count(handler: Callable[..., object]) -> int:
    key = getattr(handler, "__func__", handler)
    count = _param_counts.get(key)
    if count is None:
        count = _param_counts[key] = len(inspect.signature(handler).parameters)
    return count


class FilterScope(Enum):
    # every event of the application, asked in place order
    APP = "app"
    # the player window's, asked in place order: what is sent to the window,
    # and a drag or a drop a video's overlay passes on (filter_event)
    PLAYER = "player"


@dataclass(frozen=True)
class EventFilter:
    """Where a manager filters events: its place among the scope's filters,
    lowest first, a tie going to the manager made first."""

    scope: FilterScope
    place: int


class ManagerBase(QObject):
    # what connections and the other managers call it by
    name: ClassVar[str] = ""
    # those it is made, started and connected after (see player.made_order)
    after: ClassVar[tuple[str, ...]] = ()
    # the systems it is made on
    platforms: ClassVar[frozenset[str]] = frozenset(PLATFORMS)
    # ("signal", "slot") pairs, each "name" of this manager or
    # "manager.name" of another, "s.name" the player's: made by
    # ManagersManager, shown in docs/wiring/MANAGERS.md
    connections: ClassVar[tuple[tuple[str, str], ...]] = ()
    # the same between this manager and each video block, "block.name" the
    # block's, made as the block is (see wiring.connect_block). "slot(block)"
    # is told which block first, then what the signal says
    block_connections: ClassVar[tuple[tuple[str, str], ...]] = ()
    # (setting, "slot") pairs, or (settings, "slot"): the slot, of this manager,
    # called with nothing once the value in effect of any of them has
    # changed, whatever changed it (see PlaylistSettings); shown in
    # docs/wiring/MANAGERS.md
    on_settings: ClassVar[tuple[tuple[str | tuple[str, ...], str], ...]] = ()
    # see EventFilter; shown in docs/wiring/MANAGERS.md
    event_filters: ClassVar[tuple[EventFilter, ...]] = ()

    if TYPE_CHECKING:
        # always the player's window, which makes them
        def parent(self) -> QWidget: ...

    # What the actions and the menus may name, as "manager.name" (see
    # `Commands`): what it does, what it answers (a tick, whether an item is
    # shown, a value beside it) and the menus it fills as they open.

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {}

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {}

    @property
    def menus(self) -> Mapping[str, Callable[..., object]]:
        return {}

    @property
    def commands(self) -> Mapping[str, Callable[..., object]]:
        """What the video blocks and their parts call, by its bare name:
        `ctx.commands.name()`. Another manager calls the method, through
        `_app`."""

        return {}

    def __init__(
        self, context: "PlayerContext", app: App | None = None, **kwargs: Any
    ) -> None:
        super().__init__(**kwargs)

        self._log = logging.getLogger(self.__class__.__name__)

        self._ctx = context
        # the other managers; none for one made on its own, in a test
        self._app = App() if app is None else app

    def start(self) -> None:
        """Once every manager is made and connected, in the order made."""

    def stop(self) -> None:
        """As the player closes, the window gone: in the reverse order made,
        before the process ends with os._exit (see force_terminate)."""

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        """What it does of an event it filters (`event_filters`), by kind."""

        return {}

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        try:
            event_function = self.event_map.get(event.type())
        except AttributeError:
            return False

        if event_function is not None:
            nparams = _param_count(event_function)
            if nparams == 0:
                result = event_function()
            elif nparams == 1:
                result = event_function(event)
            else:
                result = event_function(event, event_object)
            return result is True

        return False

    def is_elsewhere(self, event_object: QObject | None) -> bool:
        """Whether an event is for a window over the player rather than the
        player's own, or a video's overlay of its own: the List window, say.
        Whatever videos are under it, its mouse and its drops are its own.

        Filtering the whole application, an event is seen at the window it
        came to before the widget it is for, see PanManager.
        """

        widget = event_object

        if isinstance(widget, QWindow):
            widget = QWidget.find(widget.winId())

        # the application's own, or a window that is no widget's
        if not isinstance(widget, QWidget):
            return False

        window = widget.window()

        # one never taking the mouse, a line or a word shown over the player
        if window.windowFlags() & Qt.WindowType.WindowTransparentForInput:
            return False

        return window is not self.parent() and not isinstance(window, OverlayBlock)

    def is_elsewhere_at(self, global_pos: QPoint) -> bool:
        """Whether a window over the player is where the pointer is."""

        window = QApplication.topLevelAt(global_pos)

        return window is not None and self.is_elsewhere(window)
