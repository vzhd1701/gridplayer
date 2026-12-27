"""The List window: what is on a list, to play from, name, put in order, add
to and take off, and to read again from where it came from.

Edits are made as they go, the cell and any other cell playing the list
following along, and Cancel puts the list back the way it was. Opened on a
cell it stays open beside the player, to go from item to item in the cell
while doing something else.
"""

import contextlib
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from PyQt6.QtCore import (
    QEvent,
    QItemSelection,
    QSize,
    Qt,
    QTimer,
    pyqtBoundSignal,
)
from PyQt6.QtGui import QIcon, QResizeEvent
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.add_urls import QAddURLsDialog
from gridplayer.dialogs.list_common import STATUS_MS, dialog_button
from gridplayer.dialogs.media_list_export import export_m3u
from gridplayer.dialogs.media_list_lookups import LookupLine
from gridplayer.dialogs.media_list_menus import ListMenus
from gridplayer.dialogs.media_list_model import Column, ListItemsModel
from gridplayer.dialogs.media_list_reading import ListReader, ListReading, ReadLists
from gridplayer.dialogs.media_list_source import SourcePanel
from gridplayer.dialogs.media_list_table import (
    HERE_ICON_PX,
    ItemList,
)
from gridplayer.dialogs.media_list_thumbnails import ListThumbnails
from gridplayer.dialogs.media_list_txts import (
    empty_txt,
    have_thumbnails,
    unlink_to_add_txt,
)
from gridplayer.models.media_list import (
    ListItem,
    MediaList,
    new_item_key,
    uri_key,
)
from gridplayer.models.video_uri import URL_ALLOWED_SCHEMES
from gridplayer.params.static import ListSort, ListView
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.media_lists.file_checks import FileChecks
from gridplayer.utils.media_lists.files import extract_mime_uris
from gridplayer.utils.media_lists.list_order import (
    item_name,
    list_base,
    sorted_items,
)
from gridplayer.utils.media_lists.list_refresh import (
    with_removed,
)
from gridplayer.utils.media_lists.next_file import natural_key
from gridplayer.utils.misc import is_url
from gridplayer.utils.qt import count_txt, detach_modal_dialog, translate
from gridplayer.utils.system.show_in_folder import FolderRevealer
from gridplayer.utils.there import there
from gridplayer.utils.time_txt import get_time_txt
from gridplayer.utils.url_resolve.static import PLUGIN_URLS
from gridplayer.widgets.combo_box import ElidedComboBox, cap_popup_height
from gridplayer.widgets.custom_menu import CustomMenu

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

    class WindowLists(ReadLists, Protocol):
        """What the window needs of the playlist's lists."""

        @property
        def changed(self) -> pyqtBoundSignal: ...

        @property
        def replaced(self) -> pyqtBoundSignal: ...

        @property
        def reading_changed(self) -> pyqtBoundSignal: ...

        @property
        def reading_progress(self) -> pyqtBoundSignal: ...

        def get(self, list_id: UUID | None) -> MediaList | None: ...

        def add(self, media_list: MediaList) -> MediaList: ...

        def put(self, media_list: MediaList) -> None: ...

        def rename_item(self, list_id: UUID, key: int, title: str | None) -> None: ...

        def remember_group(self, list_id: UUID, group: str | None) -> None: ...

        def remembered_group(self, list_id: UUID) -> str | None: ...

        def remember_view(self, list_id: UUID, view: ListView) -> None: ...

        def remembered_view(self, list_id: UUID) -> ListView | None: ...


DIALOG_SIZE = QSize(600, 560)
DIALOG_MIN_SIZE = QSize(460, 380)
LENGTH_COLUMN_PX = 84

# a list longer than this is looked through once typing stops for a moment,
# rather than at every key: a channel list takes a noticeable while each time
FIND_AT_ONCE_ITEMS = 20000
FIND_PAUSE_MS = 250

# the most of the row the group box takes from the box to find with
GROUP_COMBO_SHARE = 0.5


def _is_there(path: Path) -> bool:
    try:
        return path.exists()
    except (OSError, ValueError):
        return False


class MediaListDialog(QDialog):
    def __init__(
        self,
        registry: "WindowLists",
        list_id: UUID,
        reading: ListReading,
        block: "VideoBlock | None" = None,
        cells: "Callable[[], list[VideoBlock]] | None" = None,
        open_in_new_cell: Callable[[UUID, int], object] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """The window on a list of the registry. With a cell, the one it was
        opened from: its item is marked, and items are played in it. cells
        tells the cells open, first to last in the grid, to number them;
        open_in_new_cell(list_id, place) plays an item in a new one."""

        self._is_set_up = False

        super().__init__(parent)

        # to be moved off the video it plays, to see the video beside it
        detach_modal_dialog(self)

        self._registry = registry
        self._list_id = list_id
        self._reading = reading
        self._block = block
        self._cells = cells or list
        self._open_in_new_cell = open_in_new_cell

        self._original = registry.get(list_id)

        # anything done to the list here since: what is asked about before
        # the window gives way to another's
        self._is_edited = False

        self._checks = FileChecks(_is_there, self)
        # the files asked about, by uri_key: each asked once
        self._files_asked: set[str] = set()
        self._checks.checked.connect(self._on_checked)

        # what is known of the items, looked up for as long as it takes,
        # the window closed meanwhile or not
        self._lookups = reading.lookups

        self._revealer = FolderRevealer(self)
        self._menus = ListMenus(self)
        self._reader = ListReader(self, registry, reading)

        self._find_timer = QTimer(self)
        self._find_timer.setSingleShot(True)
        self._find_timer.setInterval(FIND_PAUSE_MS)
        self._find_timer.timeout.connect(self._apply_filter)

        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._show_count)

        self.setMinimumSize(DIALOG_MIN_SIZE)
        self.resize(DIALOG_SIZE)

        self._ui_setup()
        self._ui_connect()

        self._update_look()
        self._show_view(self._view_wanted())
        self._reload()
        self._source_panel.show_state()

        # on the group looked at last time
        if not self._group_combo.isHidden() and self._group_combo.currentData():
            self._apply_filter()
        self._show_shared()
        self._name_edit.setText(self.media_list.name)
        self._update_title()

        here = self._here_key()
        self._pick_keys([] if here is None else [here], current_key=here)

        self._show_count()
        self._lookup_line.show_state()

        # still being read again as the playlist opened, or not read
        self._reader.open()

        self._list.setFocus()

        self._is_set_up = True

    @property
    def block(self) -> "VideoBlock | None":
        """The cell the window was opened on, None for none."""

        return self._block

    @property
    def list_id(self) -> UUID:
        return self._list_id

    @property
    def is_edited(self) -> bool:
        """Whether anything was done to the list here since the window was
        opened; not by a cell learning how long an item is."""

        return self._is_edited

    @property
    def can_open_new(self) -> bool:
        """Whether items can be played in a new cell."""

        return self._open_in_new_cell is not None

    @property
    def can_look_up(self) -> bool:
        return self._lookups is not None

    @property
    def can_move(self) -> bool:
        """Whether the items can be put in another order by hand."""

        return not self._model.is_filtered and not self._model.is_linked

    @property
    def is_reading(self) -> bool:
        """Whether the list is read again, or added to: left as it is till
        then."""

        return self._reader.is_reading

    @property
    def media_list(self) -> MediaList:
        media_list = self._registry.get(self._list_id)

        return media_list if media_list is not None else MediaList(id=self._list_id)

    def _ui_setup(self) -> None:
        # what the box is said in it while it is empty, and over it
        name_txt = translate("Dialog - List", "Name of the list")

        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText(name_txt)
        self._name_edit.setToolTip(name_txt)
        self._name_edit.setAccessibleName(name_txt)

        self._source_panel = SourcePanel(self, self._reader)

        form = QVBoxLayout()
        form.setSpacing(10)
        form.addWidget(self._name_edit)
        form.addWidget(self._source_panel)

        self._shared_icon = QLabel()
        self._shared_icon.setPixmap(QIcon.fromTheme("information").pixmap(16, 16))
        self._shared_label = QLabel()
        self._shared_label.setWordWrap(True)

        shared = QHBoxLayout()
        shared.setSpacing(8)
        shared.addWidget(self._shared_icon, 0, Qt.AlignmentFlag.AlignTop)
        shared.addWidget(self._shared_label, 1)

        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText(
            translate("Dialog - List", "Find on the list")
        )
        self._filter_edit.setClearButtonEnabled(True)
        self._filter_edit.addAction(
            QIcon.fromTheme("zoom"), QLineEdit.ActionPosition.LeadingPosition
        )

        self._group_combo = ElidedComboBox()
        self._group_combo.setMinimumWidth(170)
        # shown once the list has groups: an empty list's is never filled
        self._group_combo.hide()
        # how many items each group had, the last time it was filled
        self._group_counts: Counter[str] | None = None

        filters = QHBoxLayout()
        filters.setSpacing(6)
        filters.addWidget(self._filter_edit, 1)
        filters.addWidget(self._group_combo)
        self._filters = filters

        self._model = ListItemsModel(self)

        self._list = ItemList()
        self._list.setModel(self._model)
        # the videos' pictures, fetched as their rows come to be shown
        self._thumbnails: ListThumbnails | None = None
        if self._reading.fetch_thumbnail is not None:
            self._thumbnails = ListThumbnails(
                self._list, self._model, self._reading.fetch_thumbnail, self
            )

        header = self._list.header()
        header.setStretchLastSection(False)
        # sized for the longest number there is rather than by every row,
        # which for a channel list is a few hundred thousand to measure
        header.setSectionResizeMode(Column.NUMBER, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(Column.TITLE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(Column.LENGTH, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(Column.LENGTH, LENGTH_COLUMN_PX)

        # the count, or what was just done
        self._hint = QLabel()
        self._hint.setWordWrap(True)

        # how far looking up what is known of the items has got, in the
        # count's place while it goes on
        self._lookup_line = LookupLine(self._lookups, self._list_id)
        self._lookup_line.shown.connect(self._hint.setHidden)
        self._lookup_line.said.connect(self.say)

        self._add_files_button = dialog_button(
            "add-files", translate("Dialog - List", "Add Files…")
        )
        self._add_folder_button = dialog_button(
            "add-folder", translate("Dialog - List", "Add Folder…")
        )
        self._add_links_button = dialog_button(
            "add-url", translate("Dialog - List", "Add Links…")
        )
        self._view_button = dialog_button(
            "list-view", translate("Dialog - List", "View")
        )
        self._view_menu = CustomMenu(parent=self._view_button)
        self._view_button.setMenu(self._view_menu)

        self._sort_button = dialog_button("sort", translate("Dialog - List", "Sort"))
        self._sort_menu = CustomMenu(parent=self._sort_button)
        self._sort_button.setMenu(self._sort_menu)

        self._export_button = dialog_button(
            "save-playlist",
            translate("Dialog - List", "Export…"),
            translate("Dialog - List", "Save the list as an M3U file"),
        )

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )

        tools = QHBoxLayout()
        tools.setSpacing(6)
        tools.addWidget(self._add_files_button)
        tools.addWidget(self._add_folder_button)
        tools.addWidget(self._add_links_button)
        tools.addStretch(1)
        tools.addWidget(self._view_button)
        tools.addWidget(self._sort_button)

        bottom = QHBoxLayout()
        bottom.addWidget(self._export_button)
        bottom.addStretch(1)
        bottom.addWidget(self._buttons)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(10)
        root.addLayout(form)
        root.addLayout(shared)
        root.addLayout(filters)
        root.addWidget(self._list, 1)
        root.addSpacing(-4)
        root.addWidget(self._hint)
        root.addWidget(self._lookup_line)
        root.addLayout(tools)
        root.addSpacing(4)
        root.addLayout(bottom)

    def _ui_connect(self) -> None:
        # the registry's, the cell's and the lookups', let go of once the
        # dialog is done: they go on after it
        self._outside_connections: list[
            tuple[pyqtBoundSignal, Callable[..., object]]
        ] = [
            (self._registry.changed, self._on_list_changed),
            (self._registry.replaced, self.accept),
            (self._registry.reading_changed, self._reader.on_read_elsewhere),
            (self._registry.reading_progress, self._reader.on_progress_elsewhere),
        ]
        if self._block is not None:
            self._outside_connections += [
                (self._block.list_place_change, self._on_place),
                (self._block.closing, self.accept),
            ]
        if self._lookups is not None:
            self._outside_connections += [
                (self._lookups.changed, self._lookup_line.on_changed),
                (self._lookups.finished, self._lookup_line.on_finished),
                (self._lookups.learned, self._on_learned),
            ]
        for signal, slot in self._outside_connections:
            signal.connect(slot)

        self._name_edit.textEdited.connect(self._rename_list)
        self._reader.changed.connect(self._on_reading)

        self._filter_edit.textChanged.connect(self._find)
        self._group_combo.currentIndexChanged.connect(self._apply_filter)

        # edits are made once the editor or the drag they came from is
        # done: made at once, they would take the rows from under it
        self._model.renamed.connect(self._rename, Qt.ConnectionType.QueuedConnection)
        self._model.moved.connect(self._move, Qt.ConnectionType.QueuedConnection)
        self._model.dropped.connect(self._add_uris, Qt.ConnectionType.QueuedConnection)

        self._list.doubleClicked.connect(lambda _index: self.play())
        self._list.play_requested.connect(self.play)
        self._list.rename_requested.connect(self.edit_name)
        self._list.remove_requested.connect(self.remove)
        self._list.add_requested.connect(self.add_files)
        self._list.copy_requested.connect(self.copy)
        self._list.paste_requested.connect(self.paste)
        self._list.menu_requested.connect(self._menus.show_row)
        self._list.list_menu_requested.connect(self._menus.show_list)

        self._add_files_button.clicked.connect(self.add_files)
        self._add_folder_button.clicked.connect(self.add_folder)
        self._add_links_button.clicked.connect(self.add_links)
        self._view_menu.aboutToShow.connect(
            lambda: self._menus.fill_view(self._view_menu)
        )
        self._sort_menu.aboutToShow.connect(
            lambda: self._menus.fill_sort(self._sort_menu)
        )
        self._export_button.clicked.connect(self._export)

        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

    def reject(self) -> None:
        # the list as it was, where it still is and was edited here; not
        # as it was before it was read again meanwhile
        if (
            self._is_edited
            and self._original is not None
            and self._registry.get(self._list_id)
        ):
            self._registry.put(self._original)

        super().reject()

    def done(self, result: int) -> None:
        self._reader.close()
        self._checks.stop()

        if self._thumbnails is not None:
            self._thumbnails.stop()
        self._source_panel.stop()

        # a lookup goes on, with nothing here to show it
        for signal, slot in self._outside_connections:
            with contextlib.suppress(TypeError, RuntimeError):
                signal.disconnect(slot)
        self._outside_connections = []

        super().done(result)

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        if not self._is_set_up:
            return

        if event.type() in {
            event.Type.PaletteChange,
            event.Type.FontChange,
            event.Type.StyleChange,
        }:
            self._update_look()

        # cells opened and closed in the player meanwhile
        if event.type() == event.Type.ActivationChange and self.isActiveWindow():
            self._show_shared()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)

        self._fit_group_combo()

    def _fit_group_combo(self) -> None:
        """The group box no wider than its share of the row, however long
        the groups' names: the rest is for finding by name."""

        layout = there(self.layout(), "The List window has no layout")
        margins = layout.contentsMargins()
        row = self.width() - margins.left() - margins.right()
        share = int((row - self._filters.spacing()) * GROUP_COMBO_SHARE)

        self._group_combo.setMaximumWidth(max(self._group_combo.minimumWidth(), share))

    def _update_look(self) -> None:
        self._model.set_look(self._list.palette(), self._list.font())

    # showing the list

    def _reload(self) -> None:
        media_list = self.media_list
        base = list_base(media_list)

        # gone through again only where the items changed, not the list's
        # name or how it is kept: a channel list's took a tenth of a second
        # at each key typed in its name
        if media_list.items is not self._model.items or base != self._model.base:
            picked = self.picked_keys()
            current = self._current_key()

            self._model.set_items(media_list.items, base)
            self._fill_groups(media_list)
            self._check_files(media_list)

            self._pick_keys(picked, current_key=current)

        self._model.set_linked(media_list.is_linked)
        self._list.empty_txt = empty_txt(media_list)
        self._model.set_here(self._here_key())
        self._fit_number_column(len(media_list.items))

        self._update_buttons()

    def _view_wanted(self) -> ListView:
        """What the list was looked at by last, or else the playlist's: by
        its pictures, where it has them and the playlist says so."""

        view = self._registry.remembered_view(self._list_id)
        has_thumbnails = have_thumbnails(self.media_list.items)

        if view == ListView.THUMBNAILS and not has_thumbnails:
            view = None

        if view is not None:
            return view

        if has_thumbnails and PlaylistSettings().get("playlist/list_thumbnails"):
            return ListView.THUMBNAILS

        return PlaylistSettings().get("playlist/list_view")

    def _show_view(self, view: ListView) -> None:
        self.view = view

        if self._thumbnails is not None:
            self._thumbnails.set_shown(view == ListView.THUMBNAILS)
        self._model.set_view(view)
        self._list.show_rows_for(view)

        # a path or a link alone: its start, and the file's name or what
        # tells a link apart
        self._list.setTextElideMode(
            Qt.TextElideMode.ElideMiddle
            if view == ListView.LOCATIONS
            else Qt.TextElideMode.ElideRight
        )

    def set_view(self, view: ListView) -> None:
        self._show_view(view)
        self._registry.remember_view(self._list_id, view)

        # found by what it is shown by now
        if self._filter_edit.text().strip():
            self._apply_filter()

        current = self._list.currentIndex()
        if current.isValid():
            self._list.scrollTo(current)

    def _fit_number_column(self, count: int) -> None:
        digits = self._list.fontMetrics().horizontalAdvance("8" * len(str(count)))

        # the play mark, the room around it and the number, and the row's
        # own padding either side
        width = HERE_ICON_PX + 8 + digits + 12 + 8

        self._list.header().resizeSection(Column.NUMBER, width)

    def _here_key(self) -> int | None:
        if self._block is None or not self._block.has_video:
            return None

        if self._block.video_params.list_id != self._list_id:
            return None

        item = self._block.list_item

        return None if item is None else item.key

    def _on_place(self, _place_txt: str | None = None) -> None:
        block = self._block

        # the cell put on another list, or on none, meanwhile
        if (
            block is not None
            and block.has_video
            and block.video_params.list_id != self._list_id
        ):
            self.accept()
            return

        here = self._here_key()
        is_gone_on = here != self._model.here_key

        self._model.set_here(here)

        # followed to the item it goes on to; not as the list is edited, its
        # place said again then, wherever the list is scrolled to
        if not is_gone_on:
            return

        row = self._model.row_of_key(here)
        if row is not None:
            self._list.scrollTo(self._model.index(row, 0))

    def _on_list_changed(self, list_id: UUID) -> None:
        if list_id != self._list_id:
            return

        if self._registry.get(self._list_id) is None:
            # taken away from under the window
            self.accept()
            return

        self._reload()
        self._source_panel.show_state()
        self._show_count_unless_saying()

    def _on_checked(self, key: str, is_there: bool) -> None:
        self._model.set_missing(key, not is_there)

    def _check_files(self, media_list: MediaList) -> None:
        for item in media_list.items:
            if not isinstance(item.uri, Path):
                continue

            key = uri_key(item.uri)

            if key not in self._files_asked:
                self._files_asked.add(key)
                self._checks.check(key, item.uri)

    def _fill_groups(self, media_list: MediaList) -> None:
        counts = Counter(item.group or "" for item in media_list.items)

        # as they were: the thousands of a channel list's not put in again
        if counts == self._group_counts:
            return

        self._group_counts = counts

        groups = sorted((group for group in counts if group), key=natural_key)

        self._group_combo.setVisible(bool(groups))

        if not groups:
            return

        # the one looked at, or the one looked at last time the window was
        # open on the list
        if self._group_combo.count():
            wanted = self._group_combo.currentData()
        else:
            wanted = self._registry.remembered_group(self._list_id)

        self._group_combo.blockSignals(True)
        self._group_combo.clear()
        self._group_combo.addItem(
            #: first choice of the group filter; COUNT is how many items the list has
            translate("Dialog - List", "All groups ({COUNT})").format(
                COUNT=count_txt(len(media_list.items))
            ),
            None,
        )
        for group in groups:
            self._group_combo.addItem(f"{group} ({count_txt(counts[group])})", group)
        if counts.get(""):
            self._group_combo.addItem(
                #: choice of the group filter for items in no group; COUNT is how many
                translate("Dialog - List", "No group ({COUNT})").format(
                    COUNT=count_txt(counts[""])
                ),
                "",
            )

        index = self._group_combo.findData(wanted)
        self._group_combo.setCurrentIndex(max(index, 0))
        self._group_combo.blockSignals(False)

        cap_popup_height(self._group_combo, self._group_combo.count())

    def _find(self, _text: str | None = None) -> None:
        if len(self._model.items) > FIND_AT_ONCE_ITEMS:
            self._find_timer.start()
        else:
            self._apply_filter()

    def _apply_filter(self, *_: object) -> None:
        picked = self.picked_keys()
        current = self._current_key()

        group = (
            None if self._group_combo.isHidden() else self._group_combo.currentData()
        )

        self._model.set_filter(self._filter_edit.text(), group)

        if not self._group_combo.isHidden():
            self._registry.remember_group(self._list_id, group)

        self._pick_keys(picked, current_key=current)
        self._update_buttons()
        self._show_count()

    def _show_shared(self) -> None:
        numbers = [
            number
            for number, block in enumerate(self._cells(), 1)
            if block is not self._block
            and block.has_video
            and block.video_params.list_id == self._list_id
        ]

        self._shared_icon.setVisible(bool(numbers))
        self._shared_label.setVisible(bool(numbers))

        if not numbers:
            return

        if self._block is None:
            #: the cells this list is open in; NUMBERS is as "1, 3, 4"
            txt = translate(
                "Dialog - List",
                "Playing in cells {NUMBERS}.",
            ).format(NUMBERS=", ".join(map(str, numbers)))
        elif len(numbers) == 1:
            #: another cell has this list open too
            txt = translate(
                "Dialog - List",
                "Cell {NUMBER} also plays this list.",
            ).format(NUMBER=numbers[0])
        else:
            #: other cells have this list open too; NUMBERS is as "1, 3, 4"
            txt = translate(
                "Dialog - List",
                "Cells {NUMBERS} also play this list.",
            ).format(NUMBERS=", ".join(map(str, numbers)))

        self._shared_label.setText(txt)

    def _update_title(self) -> None:
        name = self.media_list.name

        if name:
            self.setWindowTitle(
                translate("Dialog - List", "List — {NAME}").format(NAME=name)
            )
        else:
            self.setWindowTitle(translate("Dialog - List", "List"))

    def _show_count(self) -> None:
        items = self.media_list.items

        if self._model.is_filtered:
            #: items left by the filter, of all the items on the list
            txt = translate("Dialog - List", "Shown: {SHOWN} of {COUNT}").format(
                SHOWN=count_txt(self._model.rowCount()), COUNT=count_txt(len(items))
            )
        else:
            txt = translate("Dialog - List", "Items: {COUNT}").format(
                COUNT=count_txt(len(items))
            )

            # the whole length, once every item's is known
            if items and all(item.duration_ms is not None for item in items):
                total_ms = sum(item.duration_ms or 0 for item in items)
                txt = f"{txt} · {get_time_txt(total_ms // 1000, strip=True)}"

        self._hint.setText(txt)

    def _show_count_unless_saying(self) -> None:
        if not self._status_timer.isActive():
            self._show_count()

    def say(self, text: str) -> None:
        self._hint.setText(text)
        self._status_timer.start()

    def _on_reading(self) -> None:
        """Nothing on the list changed by hand while it is read."""

        self._model.set_locked(self._reader.is_reading)
        self._update_buttons()

    def _update_buttons(self) -> None:
        count = len(self.media_list.items)

        # what they do waits for reading as soon as it starts
        is_free = not self._reader.is_reading_shown

        self._name_edit.setEnabled(is_free)
        self._sort_button.setEnabled(count > 1 and is_free)

        # a linked list has what its source has, and nothing else
        is_linked = self.media_list.is_linked

        for button in (
            self._add_files_button,
            self._add_folder_button,
            self._add_links_button,
        ):
            button.setEnabled(is_free and not is_linked)
            button.setToolTip(unlink_to_add_txt() if is_linked else "")

    # picking rows

    def _picked_rows(self) -> list[int]:
        # by the runs of rows picked, rather than by an index made for each
        # of them: tens of thousands picked take seconds that way
        rows = set()

        for picked in self._list.selectionModel().selection():
            rows.update(range(picked.top(), picked.bottom() + 1))

        return sorted(rows)

    def picked_items(self, rows: Sequence[int] | None = None) -> list[ListItem]:
        rows = self._picked_rows() if rows is None else rows

        return [self._model.item_at(row) for row in rows]

    def picked_keys(self) -> list[int]:
        return [item.key for item in self.picked_items()]

    def _current_key(self) -> int | None:
        index = self._list.currentIndex()

        if not index.isValid():
            return None

        return self._model.item_at(index.row()).key

    def _pick_keys(self, keys: Iterable[int], current_key: int | None = None) -> None:
        selection = self._list.selectionModel()

        rows = [self._model.row_of_key(key) for key in keys]
        rows = [row for row in rows if row is not None]

        # picked at once, a run of rows at a time: each row picked on its
        # own is merged into those picked before, which for thousands of
        # rows takes seconds
        runs = []
        for row in sorted(set(rows)):
            if runs and row == runs[-1][1] + 1:
                runs[-1][1] = row
            else:
                runs.append([row, row])

        picked = QItemSelection()
        for first, last in runs:
            picked.select(self._model.index(first, 0), self._model.index(last, 0))

        selection.select(
            picked,
            selection.SelectionFlag.ClearAndSelect | selection.SelectionFlag.Rows,
        )

        current_row = self._model.row_of_key(current_key)
        if current_row is None and rows:
            current_row = rows[-1]

        if current_row is not None:
            index = self._model.index(current_row, 0)
            selection.setCurrentIndex(index, selection.SelectionFlag.NoUpdate)
            self._list.scrollTo(index)

    # edits

    def apply(self, media_list: MediaList, picked: Iterable[int] | None = None) -> None:
        """The list as it is to be now: the registry tells the cells and
        this window alike."""

        # read again with nothing new is the same list, only read later
        current = self.media_list
        if media_list.model_copy(update={"read_at": current.read_at}) != current:
            self._is_edited = True

        self._registry.put(media_list)

        if picked is not None:
            self._pick_keys(picked)

        self._update_buttons()

    def _rename_list(self, name: str) -> None:
        if self.is_reading:
            return

        self.apply(self.media_list.model_copy(update={"name": name.strip()}))
        self._update_title()

    def edit_name(self) -> None:
        index = self._list.currentIndex()

        if not index.isValid() or self.is_reading:
            return

        self._list.edit(self._model.index(index.row(), Column.TITLE))

    def _rename(self, key: int, name: str) -> None:
        media_list = self.media_list
        item = media_list.item_by_key(key)

        if item is None or self.is_reading:
            return

        name = name.strip()

        # its own name back, or none, is no name of the list's
        own_name = item_name(
            item.model_copy(update={"title": None}), list_base(media_list)
        )
        title = None if not name or name == own_name else name

        if title == item.title:
            return

        self._is_edited = True
        self._registry.rename_item(self._list_id, key, title)

    def remove(self) -> None:
        rows = self._picked_rows()

        if not rows or self.is_reading:
            return

        picked = self.picked_items(rows)

        media_list = self.media_list
        gone = {item.key for item in picked}

        # the one after the last taken off to go on from
        next_row = rows[-1] + 1
        next_key = (
            self._model.item_at(next_row).key
            if next_row < self._model.rowCount()
            else None
        )

        kept = tuple(item for item in media_list.items if item.key not in gone)

        self.apply(
            with_removed(media_list, picked).model_copy(update={"items": kept}),
            picked=[] if next_key is None else [next_key],
        )

        self.say(
            #: status line at the bottom of the List window: how many items were taken
            #: off the list
            translate("Dialog - List", "Removed: {COUNT}").format(
                COUNT=count_txt(len(picked))
            )
        )

    def _move(self, keys: tuple[int, ...], place: int) -> None:
        media_list = self.media_list
        moved = set(keys)
        moving = [item for item in media_list.items if item.key in moved]

        if not moving or self.is_reading:
            return

        before = media_list.items[:place]
        after = media_list.items[place:]

        items = (
            *(item for item in before if item.key not in moved),
            *moving,
            *(item for item in after if item.key not in moved),
        )

        self.apply(
            media_list.model_copy(
                update={"items": items, "sort": None, "is_reversed": False}
            ),
            picked=[item.key for item in moving],
        )

    def move_to_top(self) -> None:
        self._move(tuple(self.picked_keys()), 0)

    def move_to_bottom(self) -> None:
        self._move(tuple(self.picked_keys()), len(self.media_list.items))

    def sort(self, how: str) -> None:
        if self.is_reading:
            return

        media_list = self.media_list

        # kept, as is turning it round, for a list read again to be put in
        # the same order
        if how == "reverse":
            changes = {
                "items": media_list.items[::-1],
                "is_reversed": not media_list.is_reversed,
            }
        else:
            sort = ListSort(how)
            items = sorted_items(media_list.items, sort, list_base(media_list))

            # a linked list's Reverse is a setting of its own, kept; on a
            # list kept whole, sorting is done once and is what it says
            is_reversed = media_list.is_linked and media_list.is_reversed

            changes = {
                "items": tuple(items[::-1] if is_reversed else items),
                "sort": sort,
                "is_reversed": is_reversed,
            }

        self.apply(media_list.model_copy(update=changes), picked=self.picked_keys())

    # adding

    def _is_adding_refused(self) -> bool:
        """Nothing added while it is read, nor to a linked list ever: that
        is said."""

        if self.is_reading:
            return True

        if self.media_list.is_linked:
            self.say(unlink_to_add_txt())
            return True

        return False

    def add_files(self) -> None:
        if self._is_adding_refused():
            return

        files, _ = QFileDialog.getOpenFileNames(
            self,
            translate("Dialog - List", "Add Files"),
            "",
            ";;".join(self._reading.name_filters),
        )

        if files:
            self._add_uris(files)

    def add_folder(self) -> None:
        if self._is_adding_refused():
            return

        folder = QFileDialog.getExistingDirectory(
            self, translate("Dialog - List", "Add Folder")
        )

        if folder:
            self._add_uris([folder])

    def add_links(self) -> None:
        if self._is_adding_refused():
            return

        urls = QAddURLsDialog.get_urls(
            parent=self,
            title=translate("Dialog - Add URLs", "Add URL(s)", "Header"),
            supported_schemas=URL_ALLOWED_SCHEMES,
            supported_urls=PLUGIN_URLS,
        )

        urls = [url for url in urls if is_url(url)]

        if urls:
            self._add_uris(urls)

    def paste(self) -> None:
        if self._is_adding_refused():
            return

        uris = extract_mime_uris(QApplication.clipboard().mimeData())

        if not uris:
            #: status line at the bottom of the List window: the clipboard has no files
            #: or links in it
            self.say(translate("Dialog - List", "Nothing to paste"))
            return

        self._add_uris(uris)

    def _add_uris(self, uris: Iterable[str | Path], place: int | None = None) -> None:
        """Files, folders, list files and links put on the list, read off
        the interface thread: before that place on it, or after the rest."""

        if self._is_adding_refused():
            return

        self._reader.add(uris, place)

    # reading the list again

    def put_in_source_order(self) -> None:
        """The items in the order their source has them now, after an
        order of the viewer's: read again for it, nothing added or taken
        off. A linked list in it already is left be."""

        media_list = self.media_list

        if media_list.is_linked and media_list.sort is None:
            return

        self._reader.read_again("order")

    def take_as_it_was(self) -> None:
        """The list read again, rather than edited here, is the one
        Cancel puts back: nothing was done to it here meanwhile."""

        if not self._is_edited:
            self._original = self._registry.get(self._list_id)

    # what is known of the items, looked up

    def get_info(self) -> None:
        """The items picked looked up, whatever is known of them already:
        their views as they are now."""

        picked = self.picked_items()

        if picked and self._lookups is not None:
            self._lookups.look_up(self._list_id, picked, is_missing_only=False)

    def get_missing_info(self) -> None:
        """The items with nothing known of them yet looked up."""

        if self._lookups is not None:
            self._lookups.look_up(
                self._list_id, self.media_list.items, is_missing_only=True
            )

    def _on_learned(
        self, list_id: UUID, fields_by_key: dict[int, dict[str, Any]]
    ) -> None:
        """What was learned of items, kept should the window be cancelled:
        no edit made here, to be taken back with those."""

        original = self._original

        if list_id != self._list_id or original is None:
            return

        self._original = original.with_fields(fields_by_key)

    # playing

    def play(self) -> None:
        index = self._list.currentIndex()

        if not index.isValid():
            return

        place = self._model.place_at(index.row())

        if self._block is not None:
            self._block.navigation.play_list_item(place)
        elif self._open_in_new_cell is not None:
            self._open_in_new_cell(self._list_id, place)

    def open_new(self) -> None:
        index = self._list.currentIndex()

        if index.isValid() and self._open_in_new_cell is not None:
            self._open_in_new_cell(self._list_id, self._model.place_at(index.row()))

        # the new cell plays the list too
        QTimer.singleShot(0, self._show_shared)

    def open_as_new_list(self) -> None:
        """The items picked made a list of their own, played from the first
        in a new cell: some channels of a provider's thousands."""

        picked = self.picked_items()

        if not picked or self._open_in_new_cell is None:
            return

        # named after their group, if they are all of one
        groups = {item.group for item in picked}
        group = next(iter(groups)) if len(groups) == 1 else None

        media_list = self._registry.add(
            MediaList(
                name=group or self.media_list.name,
                items=tuple(
                    item.model_copy(update={"key": new_item_key()}) for item in picked
                ),
            )
        )

        self._open_in_new_cell(media_list.id, 0)

        self.say(
            #: status line at the bottom of the List window: the items picked were
            #: opened in a new cell, as a list of their own
            translate("Dialog - List", "Opened as a new list: {COUNT}").format(
                COUNT=count_txt(len(picked))
            )
        )

    # copying, showing, saving

    def copy(self) -> None:
        self._copy_lines([str(item.uri) for item in self.picked_items()])

    def copy_titles(self) -> None:
        self._copy_lines([self._model.name_of(item) for item in self.picked_items()])

    def _copy_lines(self, lines: list[str]) -> None:
        if not lines:
            return

        QApplication.clipboard().setText("\n".join(lines))

        self.say(
            #: status line at the bottom of the List window: how many paths and links
            #: were copied
            translate("Dialog - List", "Copied: {COUNT}").format(
                COUNT=count_txt(len(lines))
            )
        )

    def copy_all(self) -> None:
        self._copy_lines([str(item.uri) for item in self.media_list.items])

    def reveal(self, path: Path) -> None:
        self._revealer.show(path)

    def show_in_folder(self) -> None:
        picked = self.picked_items()

        if len(picked) == 1 and isinstance(picked[0].uri, Path):
            self.reveal(picked[0].uri)

    def _export(self) -> None:
        exported, error = export_m3u(self, self.media_list)

        if error is not None:
            self.say(
                #: status line; WHAT is the system's error
                translate("Dialog - List", "Could not be exported: {WHAT}").format(
                    WHAT=error
                )
            )
        elif exported is not None:
            self.say(
                #: status line; FILE is the file written
                translate("Dialog - List", "Exported: {FILE}").format(
                    FILE=exported.name
                )
            )

    # menus
