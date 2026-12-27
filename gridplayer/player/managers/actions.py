from collections.abc import Callable, Iterable, Mapping
from typing import Any, cast

from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QShortcutEvent, QWheelEvent
from PyQt6.QtWidgets import QApplication, QMenu

from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.params.actions import ACTIONS
from gridplayer.params.keymap import (
    default_keymap,
    find_duplicate_shortcuts,
    merge_keymap,
    shares_keys,
)
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils import later
from gridplayer.utils.keymap import (
    MouseButtonSequence,
    WheelNotches,
    normalize_key_sequence,
    qkeysequences_for_shortcut,
    split_shortcuts,
)
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon


def acts_on_active(func: object) -> bool:
    """Whether an action's `func` is the active video's own command:
    ("active_block.do", "reload")."""

    return isinstance(func, tuple) and func[0] == "active_block.do"


def _yes_or_no(asked: Callable[[], object]) -> Callable[[], bool]:
    """A command that isn't there to answer (no active video, a plugin that is
    off) gives None, which Qt refuses for a tick."""

    return lambda: bool(asked())


class QDynamicAction(QAction):
    def __init__(
        self,
        title: later.Text | tuple[later.Text, later.Text],
        icon_id: QIcon | str | tuple[str, str] | None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self._title = title
        self._icon_id = icon_id

        self.enable_if: Callable[[], bool] | None = None
        self.check_if: Callable[[], bool] | None = None
        self.show_if: Callable[[], bool] | None = None
        self.value_getter: Callable[[], object] | None = None
        # which of its two titles and icons is shown, where it has two
        self.toggled_if: Callable[[], bool] | None = None

        # checked, it is the one picked out of several, rather than a
        # setting that is on; the menu marks the two differently
        self.is_choice = False

        self.menu_generator: Callable[..., list[QDynamicAction | str]] | None = None
        # what the generator makes its items of, to tell whether there are
        # any without making them
        self.menu_templates: Callable[[], object] | None = None

        # what the generator makes goes straight into the menu this action
        # is put in, rather than into a submenu of its own
        self.is_menu_inline = False

        # given a key of it, whether an action that shares it took it
        self.is_key_taken: Callable[[QKeySequence], bool] | None = None

    def event(self, event: QEvent) -> bool:
        if (
            event.type() == QEvent.Type.Shortcut
            and self.is_key_taken is not None
            # by its type: PyQt may give it as the object of another (#349)
            and self.is_key_taken(cast("QShortcutEvent", event).key())
        ):
            return True

        return super().event(event)

    @property
    def is_skipped(self) -> bool:
        if self.show_if and not self.show_if():
            return True

        if self.enable_if and self.menu_generator:
            return False

        # skip empty submenus
        if self.menu_generator is None:
            return False

        if self.menu_templates is not None:
            return not self.menu_templates()

        # made only to be counted, in a menu of their own to go with it
        counted = CustomMenu()
        is_empty = not self.generated(counted)
        counted.deleteLater()

        return is_empty

    @property
    def is_enabled(self) -> bool:
        if self.enable_if is not None:
            return self.enable_if()
        return True

    @property
    def title(self) -> str:
        if self.toggled_if and isinstance(self._title, tuple):
            return later.shown(self._title[self.toggled_if()])

        if isinstance(self._title, tuple):
            raise TypeError("Title is tuple with no toggle function")

        return later.shown(self._title)

    @property
    def icon_id(self) -> QIcon | str | None:
        if self.toggled_if and isinstance(self._icon_id, tuple):
            return self._icon_id[self.toggled_if()]

        if isinstance(self._icon_id, tuple):
            raise TypeError("Icon ID is tuple with no toggle function")

        return self._icon_id

    def adapt(self, menu: QMenu | None = None) -> None:
        # Keep this QAction enabled so shortcuts still fire. enable_if is
        # applied to a menu proxy (grayed out) and checked again on invoke.
        # A generated item may bring an icon of its own, drawn for it, rather
        # than one of the theme's.
        if isinstance(self.icon_id, QIcon):
            self.setIcon(self.icon_id)
        elif self.icon_id:
            self.setIcon(QIcon.fromTheme(self.icon_id))

        if self.value_getter is None:
            self.setText(self.title)
        else:
            self.setText(self.title.replace("%v", str(self.value_getter() or "")))

        if self.is_enabled and self.menu_generator:
            self._generate_submenu(menu)

        elif self.check_if is not None:
            self.setCheckable(True)
            self.setChecked(self.check_if())

    def to_menu_action(self, parent: QMenu) -> QAction:
        """Menu-only stand-in: grayed out when enable_if is false."""
        self.adapt(parent)

        proxy = QAction(self.icon(), self.text(), parent)
        proxy.setShortcuts(self.shortcuts())
        # Display the chord in the menu without registering a second window shortcut.
        proxy.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        proxy.setShortcutVisibleInContextMenu(True)
        proxy.setEnabled(self.is_enabled)

        if self.isCheckable():
            proxy.setCheckable(True)
            proxy.setChecked(self.isChecked())
            proxy.setIcon(checked_icon(self.icon(), is_choice=self.is_choice))

        submenu = self.menu()
        if submenu is not None:
            self.setMenu(None)
            proxy.setMenu(submenu)
        else:
            proxy.triggered.connect(self.trigger)

        return proxy

    def generated(self, menu: QMenu) -> "list[QDynamicAction | str]":
        """What its generator makes to go in a menu, "---" for a divider."""

        return [] if self.menu_generator is None else self.menu_generator(menu)

    def _generate_submenu(self, menu: QMenu | None = None) -> None:
        # owned by the menu it is shown in, and gone with it; the action's
        # own parent, the window, would keep one for every time it is shown
        generated_menu = CustomMenu(parent=menu if menu is not None else self.parent())

        for a in self.generated(generated_menu):
            if isinstance(a, str):  # "---"
                generated_menu.addSeparator()
                continue

            if a.is_skipped:
                continue

            if a.parent() is not generated_menu:
                a.setParent(generated_menu)

            generated_menu.addAction(a.to_menu_action(generated_menu))

        self.setMenu(generated_menu)


class ActionsManager(ManagerBase):
    name = "actions"

    on_settings = (("player/keymap", "apply_bindings"),)

    event_filters = (
        # first: takes only a mouse chord that matches, after asking
        # drag_n_drop's fake drag (handle_fake_drag_click)
        EventFilter(FilterScope.PLAYER, 10),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._mouse_index: dict[str, str] = {}
        # the keys and clicks of the actions that share them (see shares_keys);
        # the keys another has too are that one's QAction's, not theirs
        self._shared_mouse_index: dict[str, str] = {}
        self._shared_keys: dict[str, str] = {}
        self._bindings: dict[str, list[str]] = {}
        self._invoking = False
        self._wheel_notches = WheelNotches()

        self._actions = self._make_actions()
        self._ctx.actions_manager = self

        self.apply_bindings()

    @property
    def by_id(self) -> dict[str, QDynamicAction]:
        """Every action there is."""

        return self._actions

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        """Mouse chords on the player window itself (empty grid / chrome).

        Events on ``VideoBlock`` children are handled there instead — Qt only
        delivers these filter events for the player widget, not its children,
        so video-area binds are not double-fired.
        """
        return {
            QEvent.Type.MouseButtonRelease: self.handle_mouse_event,
            QEvent.Type.MouseButtonDblClick: self.handle_mouse_event,
            QEvent.Type.Wheel: self.handle_mouse_event,
        }

    def apply_bindings(self, overrides: KeymapOverrides | None = None) -> None:
        """Apply effective keymap to QActions and rebuild mouse reverse index.

        ``overrides`` is as the sparse ``player/keymap`` setting, which is
        read when omitted.
        """
        if overrides is None:
            overrides = Settings().get("player/keymap")

        bindings = merge_keymap(default_keymap(), overrides)

        duplicates = find_duplicate_shortcuts(bindings)
        if duplicates:
            # Corrupt / hand-edited settings should not crash the player
            self._log.error(
                "Duplicate shortcuts in keymap, falling back to defaults: %s",
                duplicates,
            )
            bindings = default_keymap()

        self._bindings = {k: list(v) for k, v in bindings.items()}
        self._mouse_index = {}
        self._shared_mouse_index = {}
        self._shared_keys = {}

        # the keys an action that shares them has with another
        others_keys = {
            key
            for cmd_name, shortcuts in self._bindings.items()
            if not shares_keys(cmd_name)
            for key in split_shortcuts(shortcuts)[0]
        }

        parent = self.parent()

        # Phase 1: detach and clear every action so no stale chords remain
        for action in self._actions.values():
            if action in parent.actions():
                parent.removeAction(action)
            action.setShortcuts([])

        # Phase 2: apply normalized keyboard / mouse bindings
        for cmd_name, action in self._actions.items():
            if action.menu_generator:
                continue

            shortcuts = self._bindings.get(cmd_name, [])
            keyboard_keys, mouse_keys = split_shortcuts(shortcuts)

            if shares_keys(cmd_name):
                for mouse_key in mouse_keys:
                    self._shared_mouse_index[mouse_key] = cmd_name
                for key in keyboard_keys:
                    if key in others_keys:
                        # as the other's QAction has it: Enter as both keys
                        for sequence in qkeysequences_for_shortcut(key):
                            self._shared_keys[normalize_key_sequence(sequence)] = (
                                cmd_name
                            )
                keyboard_keys = [k for k in keyboard_keys if k not in others_keys]
            else:
                action.is_key_taken = self._take_shared_key
                for mouse_key in mouse_keys:
                    self._mouse_index[mouse_key] = cmd_name

            if not keyboard_keys:
                continue

            # Expand logical Enter → main Return + keypad Enter (both physical keys)
            sequences: list[QKeySequence] = []
            for key in keyboard_keys:
                sequences.extend(qkeysequences_for_shortcut(key))
            if not sequences:
                continue

            action.setEnabled(True)
            action.setShortcuts(sequences)
            parent.addAction(action)

    def trigger(self, action_id: str) -> bool:
        """Invoke an action the same way a menu/shortcut would."""
        action = self._actions.get(action_id)
        if action is None or action.menu_generator:
            return False

        if not action.is_enabled:
            return False

        action.trigger()
        return True

    def action_for_key(self, key: str) -> str | None:
        """The action a keyboard shortcut is bound to, as the keymap writes
        it: a media key the system sends while the player is in the
        background, say."""

        return next(
            (
                action_id
                for action_id, keys in self._bindings.items()
                if key in keys and not shares_keys(action_id)
            ),
            None,
        )

    def is_action_available(self, action_id: str) -> bool:
        """Whether an action would do anything, as its menu item shows."""

        action = self._actions.get(action_id)
        if action is None or action.menu_generator:
            return False

        return not action.is_skipped and action.is_enabled

    def action_for_mouse_sequence(
        self, sequence: str | MouseButtonSequence
    ) -> str | None:
        return self._mouse_index.get(str(sequence))

    def handle_mouse_event(self, event: QEvent) -> bool:
        """Resolve mouse event via keymap and trigger. Returns True if handled."""

        if self._app.drag_n_drop.handle_fake_drag_click(event):
            return True

        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            return False

        if seq.is_click and self._app.video_blocks.is_mouse_click_off():
            return False

        if seq.is_wheel and self._app.video_blocks.is_mouse_wheel_off():
            return False

        action_id = self._mouse_action(seq.sequence)
        if not action_id:
            return False

        if seq.is_wheel:
            # Once for each whole notch, a turn short of one included: let
            # go, it would reach the player window and be counted again.
            wheel_event = cast("QWheelEvent", event)
            for _ in range(self._wheel_notches.notches(wheel_event)):
                self.trigger(action_id)
            return True

        return self.trigger(action_id)

    def is_mouse_event_bound(self, event: QEvent) -> bool:
        try:
            seq = MouseButtonSequence.from_event(event)
        except ValueError:
            return False
        return self._mouse_action(seq.sequence) is not None

    def _mouse_action(self, sequence: str) -> str | None:
        shared = self._shared_mouse_index.get(sequence)
        if shared is not None and self.is_action_available(shared):
            return shared
        return self._mouse_index.get(sequence)

    def _take_shared_key(self, sequence: QKeySequence) -> bool:
        action_id = self._shared_keys.get(normalize_key_sequence(sequence))
        if action_id is None or not self.is_action_available(action_id):
            return False

        self._actions[action_id].trigger()
        return True

    def _make_actions(self) -> dict[str, QDynamicAction]:
        actions: dict[str, QDynamicAction] = {}

        for cmd_name, cmd in ACTIONS.items():
            action = self._make_action(cmd)
            actions[cmd_name] = action

        return actions

    def _make_action(
        self, cmd: Mapping[str, Any], parent: QMenu | None = None
    ) -> QDynamicAction:
        action = QDynamicAction(
            title=cmd["title"],
            icon_id=cmd.get("icon"),
            parent=parent if parent is not None else self.parent(),
        )

        # menus can't have shortcuts
        if cmd.get("menu_generator"):
            action.menu_generator = self._resolve_menu_generator(cmd["menu_generator"])
            action.menu_templates = self._ctx.commands.resolve(cmd["menu_generator"])
            action.is_menu_inline = cmd.get("is_menu_inline", False)
        else:
            command = self._ctx.commands.resolve(cmd["func"])
            is_on_active = acts_on_active(cmd["func"])
            action.triggered.connect(
                lambda _checked=False, a=action, c=command, o=is_on_active: (
                    self._run_action(a, c, is_on_active=o)
                )
            )

        action.is_choice = cmd.get("is_choice", False)

        self._map_dynamic_functions(action, cmd)

        return action

    def _run_action(
        self,
        action: QDynamicAction,
        command: Callable[[], object],
        is_on_active: bool = False,
    ) -> None:
        if self._invoking or not action.is_enabled:
            return

        acted_on = self._app.active_block.block if is_on_active else None

        self._invoking = True
        try:
            command()
        finally:
            self._invoking = False

        # a key that acts on the active video brings its overlay up, or keeps
        # it up a while longer, as the pointer moved over it does; not for a
        # media key pressed while another app is in front, or the window is
        # minimized or in the tray
        # and only the one it acted on: a video closed by its key leaves
        # another in sight, which it never touched
        if (
            acted_on is not None
            and acted_on is self._app.active_block.block
            and PlaylistSettings().get("playlist/overlay_on_keys")
            and QApplication.activeWindow() is not None
        ):
            self._app.active_block.cmd_active("overlay_control.show")

    def _map_dynamic_functions(
        self, action: QDynamicAction, cmd: Mapping[str, Any]
    ) -> None:
        dynamic_functions = [
            "check_if",
            "enable_if",
            "show_if",
            "value_getter",
            "toggle",
        ]

        for dynamic_func_name in dynamic_functions:
            if cmd.get(dynamic_func_name):
                check_func = self._ctx.commands.resolve(cmd[dynamic_func_name])
                # a QAction has a toggle() of its own
                is_toggle = dynamic_func_name == "toggle"
                setattr(
                    action,
                    "toggled_if" if is_toggle else dynamic_func_name,
                    check_func
                    if dynamic_func_name == "value_getter"
                    else _yes_or_no(check_func),
                )

    def _resolve_menu_generator(
        self, menu_generator: object
    ) -> Callable[..., list[QDynamicAction | str]]:
        menu_generator_func = self._ctx.commands.resolve(menu_generator)
        return lambda parent=None: self._generate_actions(menu_generator_func(), parent)

    def _generate_actions(
        self, templates: Iterable[Mapping[str, Any] | str], parent: QMenu | None = None
    ) -> list[QDynamicAction | str]:
        return [
            cmd if isinstance(cmd, str) else self._make_action(cmd, parent=parent)
            for cmd in templates
        ]
