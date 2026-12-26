import contextlib
from collections.abc import Callable, Generator
from html import escape
from typing import Any, NamedTuple, cast

from PyQt6 import QtWidgets
from PyQt6.QtCore import (
    QAbstractItemModel,
    QModelIndex,
    QPoint,
    QSignalBlocker,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QDropEvent, QIcon, QPainter

from gridplayer.models.resolver_patterns import (
    ResolverPattern,
    ResolverPatterns,
    ResolverPatternType,
)
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.utils.url_resolve import resolvers
from gridplayer.widgets.combo_box import combo_index
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.settings_controls import RoundedBox, icon_button

REGEX_SITE = "https://regex101.com/"


def pattern_type_names() -> dict[ResolverPatternType, str]:
    return {
        ResolverPatternType.WILDCARD_HOST: translate(
            "SettingsDialog - Resolver Pattern Type", "Host Wildcard"
        ),
        ResolverPatternType.WILDCARD_URL: translate(
            "SettingsDialog - Resolver Pattern Type", "URL Wildcard"
        ),
        ResolverPatternType.REGEX: translate(
            "SettingsDialog - Resolver Pattern Type", "URL Regex"
        ),
        ResolverPatternType.DISABLED: translate(
            "SettingsDialog - Resolver Pattern Type", "Disabled"
        ),
    }


def pattern_examples() -> list[tuple[ResolverPatternType, str, list[tuple[str, str]]]]:
    """Each kind of pattern: a word on how it matches, and its examples
    with what they match. tests/test_resolver_patterns.py tries every one
    of them on links, so what is said here is what happens."""

    return [
        (
            ResolverPatternType.WILDCARD_HOST,
            translate("SettingsDialog", "Matches the site's name only."),
            [
                ("youtube.com", translate("SettingsDialog", "youtube.com only")),
                (
                    "*.youtube.com",
                    translate("SettingsDialog", "youtube.com and its subdomains"),
                ),
                ("**.youtube.com", translate("SettingsDialog", "Its subdomains only")),
            ],
        ),
        (
            ResolverPatternType.WILDCARD_URL,
            #: * is the wildcard character: keep it as it is
            translate("SettingsDialog", "Matches the whole link, so start it with *."),
            [
                (
                    "*youtube.com/live/*",
                    translate("SettingsDialog", "YouTube live streams"),
                ),
                ("*.m3u8*", translate("SettingsDialog", "Links to .m3u8 playlists")),
            ],
        ),
        (
            ResolverPatternType.REGEX,
            #: ^ and $ are regex characters: keep them as they are
            translate(
                "SettingsDialog",
                "Matches anywhere in the link, and case matters. Use ^ and $ to"
                " tie it to the start or the end.",
            ),
            [
                (
                    r"youtube\.com/(live|shorts)/",
                    translate("SettingsDialog", "YouTube live streams and Shorts"),
                ),
                (
                    r"^https?://(www\.)?twitch\.tv/videos/\d+",
                    translate("SettingsDialog", "Past Twitch broadcasts"),
                ),
            ],
        ),
    ]


def pattern_examples_html() -> str:
    """The examples, each kind under a line of its own that wraps, and
    its examples in a table: a box widens to a table's unwrapped width."""

    names = pattern_type_names()

    #: * and ? are wildcard characters: keep them as they are
    wildcards = translate(
        "SettingsDialog",
        "In a wildcard, * stands for any text, ? for any one character,"
        " and case doesn't matter.",
    )
    #: SITE is a link to regex101.com
    regex_site = translate("SettingsDialog", "Try out a regex at {SITE}.")

    site_link = f'<a href="{REGEX_SITE}">regex101.com</a>'

    parts = [f"<p>{escape(wildcards)}</p>"]
    for pattern_type, how, examples in pattern_examples():
        parts.append(f"<p><b>{escape(names[pattern_type])}</b>: {escape(how)}</p>")
        rows = "".join(
            f'<tr><td style="padding-right: 16px"><code>{escape(pattern)}</code>'
            f"</td><td>{escape(what)}</td></tr>"
            for pattern, what in examples
        )
        parts.append(f"<table>{rows}</table>")
    parts.append(f"<p>{escape(regex_site).format(SITE=site_link)}</p>")

    return "".join(parts)


class RowDropIndicatorStyle(QtWidgets.QProxyStyle):
    """
    Draws drop indicator for the whole row
    """

    def drawPrimitive(
        self,
        element: QtWidgets.QStyle.PrimitiveElement,
        option: QtWidgets.QStyleOption,
        painter: QPainter,
        widget: QtWidgets.QWidget | None = None,
    ) -> None:
        is_indicator = (
            element == QtWidgets.QStyle.PrimitiveElement.PE_IndicatorItemViewItemDrop
        )

        if is_indicator and not option.rect.isNull():
            option.rect.setLeft(0)
            if widget:
                option.rect.setWidth(widget.width())
            option.rect.setHeight(1)

        super().drawPrimitive(element, option, painter, widget)


class _Cell(NamedTuple):
    """What is in a cell of a row being moved."""

    item: QtWidgets.QTableWidgetItem
    widget: QtWidgets.QWidget | None


class TableWidgetDragRows(QtWidgets.QTableWidget):
    is_something_selected = pyqtSignal(bool)
    # a row added, removed, moved or edited, once that is done
    edited = pyqtSignal()

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._batch_depth = 0

        self.ui_init()

        self.itemSelectionChanged.connect(self._on_selection_changed)

        model = self._rows_model
        model.rowsInserted.connect(self.note_edit)
        model.rowsRemoved.connect(self.note_edit)
        model.rowsMoved.connect(self.note_edit)
        self.itemChanged.connect(self.note_edit)

    @property
    def _rows_model(self) -> QAbstractItemModel:
        return there(self.model(), "The table has no model")

    def cell(self, row_idx: int, column_idx: int) -> QtWidgets.QTableWidgetItem:
        return there(self.item(row_idx, column_idx), "The row has no such cell")

    def ui_init(self) -> None:
        # parented, so it is not freed before the list (see KeymapTreeView)
        style = RowDropIndicatorStyle("Fusion")
        style.setParent(self)
        self.setStyle(style)

        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropOverwriteMode(False)
        self.setDropIndicatorShown(True)

        self.setSelectionMode(
            QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.setSelectionBehavior(
            QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)

        self.verticalHeader().hide()

    def note_edit(self, *_: object) -> None:
        if not self._batch_depth:
            self.edited.emit()

    @contextlib.contextmanager
    def batch(self) -> Generator[None]:
        """Changes told as one, once they are all made.

        A row goes in empty and is filled in after, and a moved one is taken
        out and put back: until then, it is no row anyone can read.
        """

        self._batch_depth += 1
        try:
            yield
        finally:
            self._batch_depth -= 1

        self.note_edit()

    @property
    def selected_row_ids(self) -> list[int]:
        return sorted({t_item.row() for t_item in self.selectedItems()})

    @property
    def header_view(self) -> QtWidgets.QHeaderView:
        return self.horizontalHeader()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.isAccepted() or event.source() != self:
            return super().dropEvent(event)

        drop_row = self._drop_on(event)

        self._move_selected_to(drop_row)

        event.accept()

    def set_current_row_idx(self, row_idx: int) -> None:
        self.setCurrentItem(self.item(row_idx, 0))

    def remove_selected(self) -> None:
        with self.batch():
            for row_index in reversed(self.selected_row_ids):
                self.removeRow(row_index)

    def move_selected_up(self) -> None:
        if not self.selected_row_ids:
            return

        cur_idx = self.selected_row_ids[0]
        move_to_idx = max(cur_idx - 1, 0)

        if cur_idx == move_to_idx:
            return

        self._move_selected_to(move_to_idx)

    def move_selected_down(self) -> None:
        if not self.selected_row_ids:
            return

        cur_idx = self.selected_row_ids[-1] + 1
        move_to_idx = min(cur_idx + 1, self.rowCount())

        if cur_idx == move_to_idx:
            return

        self._move_selected_to(move_to_idx)

    def add_new_row(self) -> int:
        self.insertRow(self.rowCount())
        return self.rowCount() - 1

    def _on_selection_changed(self) -> None:
        self.is_something_selected.emit(bool(self.selected_row_ids))

    def _move_selected_to(self, dst_row_idx: int) -> None:
        with self.batch():
            rows_to_move = self._take_selected_rows()

            self._insert_rows_after(rows_to_move, dst_row_idx)

            self._remove_empty_rows()

            self._set_current_rows(rows_to_move)

    def _take_selected_rows(self) -> list[list[_Cell]]:
        return [
            [
                _Cell(
                    there(
                        self.takeItem(row_index, column_index),
                        "The row has no such cell",
                    ),
                    self.cellWidget(row_index, column_index),
                )
                for column_index in range(self.columnCount())
            ]
            for row_index in self.selected_row_ids
        ]

    def _insert_rows_after(self, rows: list[list[_Cell]], dst_row_idx: int) -> None:
        for row_idx, row in enumerate(rows, dst_row_idx):
            self.insertRow(row_idx)
            for column_idx, column in enumerate(row):
                self.setItem(row_idx, column_idx, column.item)
                if column.widget:
                    self.setCellWidget(row_idx, column_idx, column.widget)

    def _remove_empty_rows(self) -> None:
        empty_rows = [
            row_idx for row_idx in range(self.rowCount()) if not self.item(row_idx, 0)
        ]
        for row_idx in reversed(empty_rows):
            self.removeRow(row_idx)

    def _set_current_rows(self, rows: list[list[_Cell]]) -> None:
        for row_idx, row in enumerate(rows):
            if row_idx == 0:
                self.setCurrentItem(row[0].item)

            for col in row:
                col.item.setSelected(True)

    def _drop_on(self, event: QDropEvent) -> int:
        index = self.indexAt(event.position().toPoint())
        if not index.isValid():
            return self.rowCount()

        if self._is_below(event.position().toPoint(), index):
            return index.row() + 1

        return index.row()

    def _is_below(self, pos: QPoint, index: QModelIndex) -> bool:
        rect = self.visualRect(index)
        margin = 2
        if pos.y() - rect.top() < margin:
            return False
        elif rect.bottom() - pos.y() < margin:
            return True

        return (
            rect.contains(pos, True)
            and not (self._rows_model.flags(index) & Qt.ItemFlag.ItemIsDropEnabled)
            and pos.y() >= rect.center().y()
        )


class ResolverPatternsList(QtWidgets.QWidget):
    # a row added, removed, moved or edited
    changed = pyqtSignal()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.table = self.ui_table()
        self.buttons = self.ui_buttons()

        self.table.edited.connect(self.changed)
        self.table.edited.connect(self.mark_broken)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addLayout(self.buttons)
        layout.addWidget(RoundedBox(self.table))

    def ui_table(self) -> TableWidgetDragRows:
        table = TableWidgetDragRows(parent=self)
        table.setColumnCount(3)

        table.setHorizontalHeaderLabels(
            [
                translate("SettingsDialog", "Pattern"),
                translate("SettingsDialog", "Pattern Type"),
                translate("SettingsDialog", "Resolver"),
            ]
        )

        table.header_view.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        table.header_view.setSectionResizeMode(
            0, QtWidgets.QHeaderView.ResizeMode.Stretch
        )
        for col_idx in range(1, table.columnCount()):
            table.header_view.setSectionResizeMode(
                col_idx, QtWidgets.QHeaderView.ResizeMode.Fixed
            )
            table.header_view.resizeSection(col_idx, 100)

        return table

    def ui_buttons(self) -> QtWidgets.QHBoxLayout:
        buttons = QtWidgets.QHBoxLayout()

        self.add_button = self._create_button(
            "add",
            translate("SettingsDialog", "Add"),
            self.add_blank_row,
            is_selection_needed=False,
        )
        self.remove_button = self._create_button(
            "remove", translate("SettingsDialog", "Remove"), self.table.remove_selected
        )

        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(
            self._create_button(
                "move-up",
                translate("SettingsDialog", "Move up"),
                self.table.move_selected_up,
            )
        )
        buttons.addWidget(
            self._create_button(
                "move-down",
                translate("SettingsDialog", "Move down"),
                self.table.move_selected_down,
            )
        )

        buttons.addStretch()

        self.help_button = self._create_button(
            "question",
            translate("SettingsDialog", "Pattern examples"),
            self.show_pattern_examples,
            is_selection_needed=False,
        )
        buttons.addWidget(self.help_button)

        return buttons

    def show_pattern_examples(self) -> None:
        """Examples of each kind of pattern, in a box of its own rather than
        folded out under the table, where it took the room of the rows."""

        QCustomMessageBox.information(
            self,
            translate("SettingsDialog", "Link Resolution"),
            translate("SettingsDialog", "Pattern examples"),
            info=pattern_examples_html(),
        )

    def mark_broken(self) -> None:
        """A pattern that can't be used, as a regex with a typo, marked with
        why in its tooltip; it is skipped when links are opened."""

        # an icon set is an edit of the row, told back here again
        with QSignalBlocker(self.table):
            for row_idx, row in enumerate(self.rows_data()):
                item = self.table.cell(row_idx, 0)
                if row.error is None:
                    item.setIcon(QIcon())
                    item.setToolTip("")
                    continue

                item.setIcon(QIcon.fromTheme("warning"))
                #: ERROR is Python's own message, in English, as
                #: "missing ), unterminated subpattern at position 0"
                tip = translate("SettingsDialog", "This regex doesn't work: {ERROR}")
                # as rich text, or a message with "<a" in it is taken for a link
                item.setToolTip(f"<p>{escape(tip.format(ERROR=row.error))}</p>")

    def add_blank_row(self) -> None:
        """A row to fill in.

        Its own slot because clicked() carries whether the button is
        checked, and wiring it straight to add_row would hand that bool
        over as the pattern to fill the row in with.
        """

        self.add_row()

    @property
    def empty_row_idx(self) -> int | None:
        return next(
            (
                row_idx
                for row_idx, row in enumerate(self.rows_data())
                if row.pattern == ""
            ),
            None,
        )

    def _combo(self, row_idx: int, col_idx: int) -> QtWidgets.QComboBox:
        # what _init_row puts in all columns but the first
        return cast("QtWidgets.QComboBox", self.table.cellWidget(row_idx, col_idx))

    def rows_data(self) -> ResolverPatterns:
        return ResolverPatterns(
            [
                ResolverPattern(
                    pattern=self.table.cell(row_idx, 0).text(),
                    pattern_type=self._combo(row_idx, 1).currentData(),
                    resolver=self._combo(row_idx, 2).currentData(),
                )
                for row_idx in range(self.table.rowCount())
            ]
        )

    def setDataRows(self, data_rows: ResolverPatterns) -> None:
        for row in data_rows:
            self.add_row(row)

    def set_rows(self, data_rows: ResolverPatterns) -> None:
        """These rows in place of the ones there are."""

        with self.table.batch():
            self.table.setRowCount(0)
            self.setDataRows(data_rows)

    def add_row(self, row_data: ResolverPattern | None = None) -> None:
        # a blank row to fill in goes to the one there is; a saved row is
        # loaded whatever is above it, a blank one too
        if row_data is None and self.empty_row_idx is not None:
            self.table.set_current_row_idx(self.empty_row_idx)
            return

        with self.table.batch():
            row_idx = self.table.add_new_row()

            self._init_row(row_idx)

            if row_data is not None:
                self._set_row_data(row_idx, row_data)

        self.table.setCurrentItem(self.table.item(row_idx, 0))

        self.table.resizeColumnToContents(1)
        self.table.resizeColumnToContents(2)

    def _init_row(self, row_idx: int) -> None:
        columns = [
            QtWidgets.QTableWidgetItem("") for _ in range(self.table.columnCount())
        ]

        for col_idx, col in enumerate(columns):
            if col_idx > 0:
                col.setFlags(col.flags() ^ Qt.ItemFlag.ItemIsEditable)

            # allow drop only in between rows
            col.setFlags(col.flags() ^ Qt.ItemFlag.ItemIsDropEnabled)

            self.table.setItem(row_idx, col_idx, col)

            if col_idx == 1:
                combo = self._create_pattern_type_combo()
            elif col_idx == 2:
                combo = self._create_resolver_combo()
            else:
                continue

            combo.currentIndexChanged.connect(self.table.note_edit)
            self.table.setCellWidget(row_idx, col_idx, combo)

    def _set_row_data(self, row_idx: int, row_data: ResolverPattern) -> None:
        self.table.cell(row_idx, 0).setText(row_data.pattern)
        for col_idx, value in ((1, row_data.pattern_type), (2, row_data.resolver)):
            combo = self._combo(row_idx, col_idx)
            combo.setCurrentIndex(combo_index(combo, value))

    def _create_button(
        self,
        icon: str,
        tooltip: str,
        callback: Callable[[], None],
        is_selection_needed: bool = True,
    ) -> QtWidgets.QPushButton:
        button = icon_button(icon, tooltip)
        button.clicked.connect(callback)
        if is_selection_needed:
            button.setEnabled(False)
            self.table.is_something_selected.connect(button.setEnabled)
        return button

    def _create_pattern_type_combo(self) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox(self)
        for pattern_id, pattern_name in pattern_type_names().items():
            combo.addItem(pattern_name, pattern_id)

        return combo

    def _create_resolver_combo(self) -> QtWidgets.QComboBox:
        combo = QtWidgets.QComboBox(self)
        for resolver_id, resolver_name in resolvers.titles().items():
            combo.addItem(resolver_name, resolver_id)

        return combo
