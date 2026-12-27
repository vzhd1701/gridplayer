"""The menus of the List window: of its rows, of the list, and of its View and
Sort buttons."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QKeySequence

from gridplayer.dialogs.list_common import with_key_txt
from gridplayer.dialogs.media_list_table import ADD_KEY, REMOVE_KEY, RENAME_KEY
from gridplayer.dialogs.media_list_txts import copy_txt, view_txts
from gridplayer.params.static import ListSort
from gridplayer.utils.media_lists.item_info import may_be_looked_up
from gridplayer.utils.media_lists.list_order import published_of, view_count_of
from gridplayer.utils.qt import translate
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QMenu

    from gridplayer.dialogs.media_list import MediaListDialog


class ListMenus:
    """A part of the List window, which it reaches by its public names only
    (`self._window`)."""

    def __init__(self, window: MediaListDialog) -> None:
        self._window = window

    def fill_view(self, menu: QMenu) -> None:
        menu.clear()

        icon = checked_icon(QIcon.fromTheme("empty"), is_choice=True)

        for view, title in view_txts(self._window.media_list.items).items():
            action = menu.addAction(
                icon, title, lambda view=view: self._window.set_view(view)
            )
            action.setCheckable(True)
            action.setChecked(view == self._window.view)

    def fill_sort(self, menu: QMenu) -> None:
        menu.clear()

        media_list = self._window.media_list
        items = media_list.items

        entries = [
            ("name", translate("Dialog - List", "By Name")),
            ("length", translate("Dialog - List", "By Length")),
        ]

        # what it is sorted by offered, whatever its items say now
        if media_list.sort == ListSort.VIEWS or any(
            view_count_of(item) is not None for item in items
        ):
            #: sort order of the list, most watched first
            entries.append(("views", translate("Dialog - List", "By Views")))

        if media_list.sort == ListSort.PUBLISHED or any(
            published_of(item) is not None for item in items
        ):
            entries.append(
                #: sort order of the list, by when each video was put up
                ("published", translate("Dialog - List", "By Date Published"))
            )

        if media_list.sort == ListSort.GROUP or any(item.group for item in items):
            #: sort order of the list, by the group each item is in
            entries.append(("group", translate("Dialog - List", "By Group")))

        # a blank icon for the rows with none: sized as though no row had
        # one, their names would run off the menu's edge
        blank = QIcon.fromTheme("empty")

        if media_list.is_linked:
            self._fill_kept_sort(menu, entries)
            return

        for how, title in entries:
            menu.addAction(blank, title, lambda how=how: self._window.sort(how))

        menu.addSeparator()

        if self._window.media_list.source is not None:
            menu.addAction(
                blank,
                translate("Dialog - List", "Source Order"),
                self._window.put_in_source_order,
            )

        menu.addAction(
            blank,
            translate("Dialog - List", "Reverse"),
            lambda: self._window.sort("reverse"),
        )
        menu.addAction(
            QIcon.fromTheme("loop-dir-shuffle"),
            translate("Dialog - List", "Shuffle"),
            lambda: self._window.sort("shuffle"),
        )

    def _fill_kept_sort(self, menu: QMenu, entries: Iterable[tuple[str, str]]) -> None:
        """A linked list's: the order it is kept in, put in again each
        time it is read, rather than one it is put in once: checked, as
        the View menu's is, its source's order among them; and turned back
        to front or not, a setting of its own."""

        media_list = self._window.media_list

        choice = checked_icon(QIcon.fromTheme("empty"), is_choice=True)

        def add_choice(
            icon: QIcon, title: str, is_checked: bool, slot: Callable[[], object]
        ) -> None:
            action = menu.addAction(icon, title, slot)
            action.setCheckable(True)
            action.setChecked(is_checked)

        add_choice(
            choice,
            translate("Dialog - List", "Source Order"),
            media_list.sort is None,
            self._window.put_in_source_order,
        )

        menu.addSeparator()

        for how, title in entries:
            add_choice(
                choice,
                title,
                media_list.sort == ListSort(how),
                lambda how=how: self._window.sort(how),
            )

        add_choice(
            checked_icon(QIcon.fromTheme("loop-dir-shuffle"), is_choice=True),
            translate("Dialog - List", "Shuffle"),
            media_list.sort == ListSort.SHUFFLE,
            lambda: self._window.sort("shuffle"),
        )

        menu.addSeparator()

        add_choice(
            checked_icon(QIcon.fromTheme("empty"), is_choice=False),
            translate("Dialog - List", "Reverse"),
            media_list.is_reversed,
            lambda: self._window.sort("reverse"),
        )

    def show_row(self, global_pos: QPoint) -> None:
        picked = self._window.picked_items()

        if not picked:
            return

        menu = CustomMenu(parent=self._window)

        if self._window.block is not None:
            menu.addAction(
                QIcon.fromTheme("play"),
                with_key_txt(
                    translate("Dialog - List", "Play in This Cell"), Qt.Key.Key_Enter
                ),
                self._window.play,
            ).setEnabled(len(picked) == 1)

        if self._window.can_open_new and len(picked) == 1:
            menu.addAction(
                QIcon.fromTheme("add"),
                translate("Dialog - List", "Open in a New Cell"),
                self._window.open_new,
            )
        elif self._window.can_open_new:
            menu.addAction(
                QIcon.fromTheme("add"),
                translate("Dialog - List", "Open in a New Cell as a New List"),
                self._window.open_as_new_list,
            )

        menu.addSeparator()

        is_free = not self._window.is_reading

        menu.addAction(
            QIcon.fromTheme("rename"),
            with_key_txt(translate("Dialog - List", "Rename"), RENAME_KEY),
            self._window.edit_name,
        ).setEnabled(len(picked) == 1 and is_free)

        if self._window.can_look_up:
            menu.addAction(
                QIcon.fromTheme("information"),
                translate("Dialog - List", "Get Info"),
                self._window.get_info,
            ).setEnabled(any(may_be_looked_up(item) for item in picked))

        menu.addAction(
            QIcon.fromTheme("copy"),
            with_key_txt(copy_txt(picked), QKeySequence.StandardKey.Copy),
            self._window.copy,
        )
        menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - List", "Copy Title"),
            self._window.copy_titles,
        )

        if len(picked) == 1 and isinstance(picked[0].uri, Path):
            menu.addAction(
                QIcon.fromTheme("show-in-folder"),
                translate("Dialog - List", "Show in Folder"),
                self._window.show_in_folder,
            )

        if self._window.can_move:
            menu.addSeparator()
            menu.addAction(
                QIcon.fromTheme("empty"),
                #: menu item: moves the items picked to the top of the list
                translate("Dialog - List", "Move to Top"),
                self._window.move_to_top,
            ).setEnabled(is_free)
            menu.addAction(
                QIcon.fromTheme("empty"),
                #: menu item: moves the items picked to the end of the list
                translate("Dialog - List", "Move to Bottom"),
                self._window.move_to_bottom,
            ).setEnabled(is_free)

        menu.addSeparator()

        menu.addAction(
            QIcon.fromTheme("close"),
            with_key_txt(translate("Dialog - List", "Remove"), REMOVE_KEY),
            self._window.remove,
        ).setEnabled(is_free)

        menu.exec(global_pos)
        menu.deleteLater()

    def show_list(self, global_pos: QPoint) -> None:
        menu = CustomMenu(parent=self._window)

        is_free = not self._window.is_reading and not self._window.media_list.is_linked

        menu.addAction(
            QIcon.fromTheme("add-files"),
            with_key_txt(translate("Dialog - List", "Add Files…"), ADD_KEY),
            self._window.add_files,
        ).setEnabled(is_free)
        menu.addAction(
            QIcon.fromTheme("add-folder"),
            translate("Dialog - List", "Add Folder…"),
            self._window.add_folder,
        ).setEnabled(is_free)
        menu.addAction(
            QIcon.fromTheme("add-url"),
            translate("Dialog - List", "Add Links…"),
            self._window.add_links,
        ).setEnabled(is_free)
        menu.addAction(
            QIcon.fromTheme("paste"),
            with_key_txt(
                translate("Dialog - List", "Paste"), QKeySequence.StandardKey.Paste
            ),
            self._window.paste,
        ).setEnabled(is_free)

        menu.addSeparator()

        menu.addAction(
            QIcon.fromTheme("copy"),
            translate("Dialog - List", "Copy All"),
            self._window.copy_all,
        ).setEnabled(bool(self._window.media_list.items))

        if self._window.can_look_up:
            menu.addSeparator()
            menu.addAction(
                QIcon.fromTheme("information"),
                translate("Dialog - List", "Get Missing Info"),
                self._window.get_missing_info,
            ).setEnabled(bool(self._window.media_list.items))

        menu.exec(global_pos)
        menu.deleteLater()
