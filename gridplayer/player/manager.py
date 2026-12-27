from collections.abc import Callable, Iterator, Mapping
from functools import partial
from typing import TYPE_CHECKING, Any, Protocol

from PyQt6.QtCore import QEvent, QObject, Qt

from gridplayer.dialogs.block_dialogs import BlockDialogs
from gridplayer.player import wiring
from gridplayer.player.app import App
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils import plugin_guard
from gridplayer.utils.command_helpers import AND, NOT, OR

if TYPE_CHECKING:
    from gridplayer.player.managers.base import ManagerBase
    from gridplayer.widgets.video_block_context import BlockCommands, BlockContext


class Commands:
    """The managers' commands. The actions and the menus name one with its
    manager, `resolve("grid.undo")`; a video block or a part of it calls one by
    its bare name, `commands.lock_tile()`."""

    def __init__(self) -> None:
        self._commands: dict[str, Callable[..., Any]] = {}

    def __setattr__(self, command_name: str, command_func: Callable[..., Any]) -> None:
        if command_name == "_commands":
            super().__setattr__(command_name, command_func)
            return
        self._commands[command_name] = command_func

    def __getattr__(self, command_name: str) -> Callable[..., Any]:
        return self._commands[command_name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._commands)

    def update(self, commands: Mapping[str, Callable[..., Any]]) -> None:
        self._commands.update(commands)

    def resolve(self, command: object) -> Callable[..., Any]:
        if isinstance(command, NOT):
            return lambda: not self.resolve(command.arg)()

        if isinstance(command, AND):
            return lambda: all(self.resolve(c)() for c in command.args)

        if isinstance(command, OR):
            return lambda: any(self.resolve(c)() for c in command.args)

        if isinstance(command, tuple):
            command_name = command[0]
            command_args = command[1:]

            command_func = self._commands[command_name]

            return lambda: command_func(*command_args)

        if not isinstance(command, str):
            raise TypeError(f"Not a command: {command!r}")

        return self._commands[command]


class Context:
    def __init__(self) -> None:
        self._context: dict[str, object] = {}

    def __setattr__(self, var_name: str, var_value: object) -> None:
        if var_name == "_context":
            super().__setattr__(var_name, var_value)
            return
        self._context[var_name] = var_value

    def __getattr__(self, var_name: str) -> Any:
        try:
            value = self._context[var_name]
        except KeyError:
            raise AttributeError(var_name) from None

        if callable(value):
            return value()
        return value


if TYPE_CHECKING:

    class PlayerCommands(Commands, BlockCommands):
        """The table, with what the video blocks call of it."""

    class PlayerContext(BlockContext, Protocol):
        """What the managers have of `Context`: what the video blocks do, with
        the whole table of commands."""

        @property
        def commands(self) -> PlayerCommands: ...


class ManagersManager(QObject):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._managers_inst: dict[str, ManagerBase] = {}
        # those started and not stopped yet, in the order started
        self._running: list[ManagerBase] = []
        # the same, as they call each other
        self.app = App()
        self._context = Context()
        self._context.commands = Commands()
        self._context.dialogs = BlockDialogs()

        self.managers: Mapping[str, type[ManagerBase]] = {}
        self.connections: dict[str, list[tuple[str, str]]] = {}
        self.event_filters: list[str] = []
        self.global_event_filters: list[str] = []
        self.block_parts: Mapping[str, type] = {}
        # what any of the global filters answers to, see _init_event_filters
        self._global_event_types: frozenset[QEvent.Type] = frozenset()

    def init(self) -> None:
        self._init_managers_instances()
        self._init_connections()
        self._listen_to_settings()
        self._init_event_filters()

        self._start_managers()

    def filter_event(self, event: QEvent, source: QObject | None = None) -> bool:
        event_object = source if source is not None else self
        return any(
            self._managers_inst[ef].eventFilter(event_object, event)
            for ef in self.event_filters
        )

    def eventFilter(self, event_object: QObject | None, event: QEvent) -> bool:
        if event.type() not in self._global_event_types:
            return False

        return any(
            self._managers_inst[ef].eventFilter(event_object, event)
            for ef in self.global_event_filters
        )

    def _init_managers_instances(self) -> None:
        for manager_name, manager_cls in self.managers.items():
            manager = manager_cls(context=self._context, app=self.app, parent=self)

            self._managers_inst[manager_name] = manager
            setattr(self.app, manager_name, manager)
            self._register_commands(manager_name, manager)

    def _start_managers(self) -> None:
        # from any thread, and never in the middle of what a plugin was called for
        plugin_guard.failures.failed.connect(
            self._stop_failed, Qt.ConnectionType.QueuedConnection
        )

        for manager in self._managers_inst.values():
            # a plugin's that couldn't be made holds nothing to let go of
            if not plugin_guard.is_failed(manager):
                self._running.append(manager)
                manager.start()

    def stop_managers(self) -> None:
        """Each manager's stop, in the reverse order made: as the player
        closes (see WindowStateManager.closeEvent)."""

        while self._running:
            self._running.pop().stop()

    # no pyqtSlot: Qt doesn't know those of a class the player has beside QWidget
    def _stop_failed(self) -> None:
        """A plugin's that failed is stopped there and then: what it holds, a
        file that other players look at say, is not to wait for the close."""

        for manager in [m for m in self._running if plugin_guard.is_failed(m)]:
            self._running.remove(manager)
            manager.stop()

    def _init_event_filters(self) -> None:
        # Qt asks the filter put in last first: put in the other way round,
        # they are asked in the list's order, as filter_event asks them
        for ef in reversed(self.event_filters):
            self.installEventFilter(self._managers_inst[ef])

        # Every event of the application comes by the global filters: a
        # dialog being made sends tens of thousands, nearly all of them of
        # no interest to any, and asking each filter in Python took half
        # the time Settings took to open.
        self._global_event_types = frozenset(
            event_type
            for ef in self.global_event_filters
            for event_type in self._managers_inst[ef].event_map
        )

    def _init_connections(self) -> None:
        # in the order docs/wiring/MANAGERS.md shows: the order Qt calls them in
        for signal, slot in wiring.in_order(self.connections):
            self._get_manager_function(signal).connect(self._get_manager_function(slot))

    def _listen_to_settings(self) -> None:
        # in the order docs/wiring/MANAGERS.md shows
        PlaylistSettings().listen(
            [
                *(
                    (frozenset(settings), self._get_manager_function(slot))
                    for settings, slot in wiring.settings_heard(self.managers)
                ),
                *(
                    (frozenset(settings), partial(self._tell_blocks, slot))
                    for settings, slot in wiring.settings_heard_in_blocks(
                        self.block_parts
                    )
                ),
            ]
        )

    def _tell_blocks(self, slot: wiring.Endpoint) -> None:
        """A slot of a part called in every video block."""

        part, name = slot[0].removeprefix(f"{wiring.BLOCK}."), slot[1]

        for block in self._context.video_blocks:
            getattr(getattr(block, part), name)()

    def _get_manager_function(self, end: wiring.Endpoint) -> Any:
        manager, function = end

        owner = self if manager == wiring.PLAYER else self._managers_inst[manager]

        return getattr(owner, function)

    def _register_commands(self, manager_name: str, manager: "ManagerBase") -> None:
        for commands in (
            *(
                {f"{manager_name}.{name}": command for name, command in named.items()}
                for named in (manager.does, manager.asks, manager.menus)
            ),
            manager.commands,
        ):
            command_collisions = set(self._context.commands) & set(commands)

            if command_collisions:
                raise ValueError(
                    f"{manager_name} has conflicting commands: {command_collisions}"
                )

            self._context.commands.update(commands)
