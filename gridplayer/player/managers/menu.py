from collections.abc import Callable, Mapping, Sequence
from typing import Any

from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QContextMenuEvent, QIcon
from PyQt6.QtWidgets import QMenu

from gridplayer.params.menu import SECTIONS, SUBMENUS
from gridplayer.player.managers.actions import QDynamicAction
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.utils import later
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon


class MenuManager(ManagerBase):
    name = "menu"

    event_filters = (EventFilter(FilterScope.PLAYER, 20),)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        # where the open menu was asked for, which is what an action picked
        # from it is about: the pointer has gone on to the item by then
        self._ctx.context_menu_pos = None
        # and the video it was opened on, while it is: see is_video_gone
        self._is_same_video: Callable[[], bool] | None = None

    @property
    def event_map(self) -> Mapping[QEvent.Type, Callable[..., object]]:
        return {
            QEvent.Type.ContextMenu: self.contextMenuEvent,
        }

    def contextMenuEvent(self, event: QContextMenuEvent) -> bool:
        event.accept()

        cell = self._app.grid.get_cell_at(event.globalPos())
        if getattr(cell, "is_empty_cell", False):
            self._app.grid.set_add_anchor(cell)
        else:
            self._app.grid.set_add_anchor(None)

        menu = self.make_menu()

        block = self._app.active_block.block
        self._is_same_video = None if block is None else block.same_video()

        self._ctx.context_menu_pos = event.globalPos()
        try:
            menu.exec(event.globalPos())
        finally:
            self._ctx.context_menu_pos = None
            self._is_same_video = None

        self._app.grid.set_add_anchor(None)

        # Parent is the player window; without this, each open leaks a QMenu
        # and keeps shared QActions associated with dead menus.
        menu.deleteLater()

        return True

    def is_video_gone(self) -> bool:
        """The menu is open on a video that has closed since, or gone on to
        another: what is picked in it now goes to that one, or to the only one
        left."""

        return self._is_same_video is not None and not self._is_same_video()

    def fill_menu(self, menu: QMenu, items: Sequence[str | tuple[Any, ...]]) -> None:
        """Some of the menu's items, as it has them, put in a menu shown
        elsewhere: the Parameters window's Sync switches."""

        self._add_menu_items(menu, items)

    def make_menu(self) -> CustomMenu:
        menu = CustomMenu(parent=self.parent())

        menu_sections = self._menu_sections()

        self._add_menu_items(menu, menu_sections)

        return menu

    def _menu_sections(self) -> list[str | tuple[Any, ...]]:
        sections_added: list[Sequence[str | tuple[Any, ...]]] = []

        if self._app.active_block.block is not None:
            sections_added.append(SECTIONS["video_active"])

        if self._ctx.video_blocks:
            sections_added.append(SECTIONS["video_all"])

        sections_added.append(SECTIONS["playlist"])
        sections_added.append(SECTIONS["program"])

        return _join_menu_sections(sections_added)

    def _add_menu_items(
        self, menu: QMenu, menu_items: Sequence[str | tuple[Any, ...]]
    ) -> None:
        self._add_items(menu, menu_items)
        _strip_trailing_separator(menu)

    def _add_items(
        self, menu: QMenu, menu_items: Sequence[str | tuple[Any, ...]]
    ) -> None:
        for m_idx, m_item in enumerate(menu_items):
            if isinstance(m_item, tuple) and self._is_inline(m_item):
                # its items in this menu, with no dividers of their own
                self._add_items(menu, [i for i in m_item[1:] if i != "---"])
            elif isinstance(m_item, tuple):
                sub_menu = self._add_submenu(m_item, menu)

                if not sub_menu.actions():
                    menu.removeAction(sub_menu.menuAction())
            elif m_item == "---":
                is_last_element = m_idx == len(menu_items) - 1
                _add_separator(menu, is_last_element)
            else:
                action = self._app.actions.by_id[m_item]

                if action.is_menu_inline:
                    _add_inline_actions(action, menu)
                else:
                    _add_action(action, menu)

    def _is_inline(self, submenu: tuple[Any, ...]) -> bool:
        """Whether a submenu's items go in the menu it is in, instead."""

        inline_if = SUBMENUS[submenu[0]].get("inline_if")
        return inline_if is not None and self._ctx.commands.resolve(inline_if)()

    def _add_submenu(self, submenu: tuple[Any, ...], menu: QMenu) -> QMenu:
        sub = SUBMENUS[submenu[0]]
        sub_items = submenu[1:]

        sub_menu = CustomMenu(parent=menu)
        sub_menu.setTitle(later.shown(sub["title"]))
        icon = QIcon.fromTheme(sub["icon"]) if sub.get("icon") else QIcon()
        menu.addMenu(sub_menu)

        if sub.get("enable_if"):
            is_enabled = self._ctx.commands.resolve(sub["enable_if"])()
            sub_menu.menuAction().setEnabled(is_enabled)

        if sub.get("check_if"):
            # one of several to pick from that holds more choices of its
            # own: marked as the items beside it are
            sub_action = sub_menu.menuAction()
            sub_action.setCheckable(True)
            sub_action.setChecked(self._ctx.commands.resolve(sub["check_if"])())
            icon = checked_icon(icon, is_choice=sub.get("is_choice", False))

        if not icon.isNull():
            sub_menu.setIcon(icon)

        self._add_menu_items(sub_menu, sub_items)

        return sub_menu


def _join_menu_sections(
    menu_sections: Sequence[Sequence[str | tuple[Any, ...]]],
) -> list[str | tuple[Any, ...]]:
    menu: list[str | tuple[Any, ...]] = []
    for m_block in menu_sections:
        menu.extend(m_block)
        if m_block != menu_sections[-1]:
            menu.append("---")
    return menu


def _add_separator(menu: QMenu, is_last_element: bool) -> None:
    is_empty_menu = not menu.actions()
    is_trailing = not is_empty_menu and menu.actions()[-1].isSeparator()

    if any([is_empty_menu, is_trailing, is_last_element]):
        return

    menu.addSeparator()


def _strip_trailing_separator(menu: QMenu) -> None:
    """A divider is only earning its place while something follows it.

    Whether anything does is not known until the items after it have had
    their say, and any of them may have decided not to show up.
    """

    actions = menu.actions()

    if actions and actions[-1].isSeparator():
        menu.removeAction(actions[-1])


def _add_action(action: QDynamicAction, menu: QMenu) -> None:
    if action.is_skipped:
        return

    menu.addAction(action.to_menu_action(menu))


def _add_inline_actions(action: QDynamicAction, menu: QMenu) -> None:
    """Put a generated list into this menu, in place of a submenu of its own.

    For a list that belongs next to fixed actions, which a generated
    submenu cannot hold: those need shortcuts, and a place in the keymap.
    """

    if action.show_if and not action.show_if():
        return

    for generated in action.generated(menu):
        if isinstance(generated, str):  # "---"
            _add_separator(menu, is_last_element=False)
            continue

        if generated.is_skipped:
            continue

        menu.addAction(generated.to_menu_action(menu))
