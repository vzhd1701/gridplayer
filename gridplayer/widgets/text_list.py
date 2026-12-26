"""A setting that is a list of short texts, one to a row, edited in place."""

from collections.abc import Callable

from PyQt6.QtCore import QEvent, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon, QKeyEvent, QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params.settings_fields.kinds import TEXTS_SEPARATOR, split_texts
from gridplayer.utils.qt import translate
from gridplayer.widgets.settings_controls import RoundedBox, icon_button

# as tall as what is in it, between these
MIN_ROWS = 4
MAX_ROWS = 12
ROW_PADDING = 8
MARK_SIZE = 16


class _Rows(QListWidget):
    removing = pyqtSignal()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return

        if event.matches(QKeySequence.StandardKey.Delete) or (
            # the only such key on a Mac's keyboard
            event.key() == Qt.Key.Key_Backspace
        ):
            self.removing.emit()
            return

        super().keyPressEvent(event)

    def take_typed(self) -> None:
        """What is being typed in a row, put in it: OK clicked on macOS takes
        no focus from it, which would."""

        for box in self.findChildren(QLineEdit):
            self.commitData(box)


class TextList(QWidget):
    changed = pyqtSignal()

    def __init__(
        self,
        clean: Callable[[str], str],
        is_right: Callable[[str], bool],
        wrong: str,
    ) -> None:
        """clean: what is typed, as it is to be kept. is_right: whether that is
        of any use; one that isn't stays, marked, with `wrong` for a tooltip."""

        super().__init__()

        self._clean = clean
        self._is_right = is_right
        self._wrong = wrong

        self.rows = _Rows()
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.rows.setIconSize(QSize(MARK_SIZE, MARK_SIZE))
        self.rows.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )

        self.add_button = icon_button("add", translate("SettingsDialog", "Add"))
        self.remove_button = icon_button(
            "remove", translate("SettingsDialog", "Remove")
        )
        self.remove_button.setEnabled(False)
        # clicked, it leaves the focus where it is: a row being typed in would
        # be done with first, a blank one gone and another selected in its place
        self.remove_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        self.add_button.clicked.connect(self._add_blank)
        self.remove_button.clicked.connect(self._remove_selected)
        self.rows.removing.connect(self._remove_selected)
        self.rows.itemSelectionChanged.connect(self._selection_changed)
        delegate = self.rows.itemDelegate()
        assert delegate is not None
        delegate.closeEditor.connect(self._typed)

        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(buttons)
        layout.addWidget(RoundedBox(self.rows))

        self._fit_height()

    def value(self) -> str:
        self.rows.take_typed()

        return TEXTS_SEPARATOR.join(self._texts())

    def set_value(self, value: str) -> None:
        self._show(split_texts(value))
        self.changed.emit()

    def changeEvent(self, event: QEvent | None) -> None:
        super().changeEvent(event)

        if event is not None and event.type() in {
            QEvent.Type.FontChange,
            QEvent.Type.StyleChange,
        }:
            self._fit_height()

    def _texts(self) -> list[str]:
        """What is in the rows, each once, however many were pasted in one."""

        typed = [
            self._clean(text)
            for row in range(self.rows.count())
            for text in split_texts(self._item(row).text())
        ]
        return list(dict.fromkeys(text for text in typed if text))

    def _item(self, row: int) -> QListWidgetItem:
        item = self.rows.item(row)
        assert item is not None
        return item

    def _show(self, texts: list[str]) -> None:
        self.rows.clear()
        for text in texts:
            self.rows.addItem(self._made_item(text))

        self._selection_changed()
        self._fit_height()

    def _made_item(self, text: str) -> QListWidgetItem:
        item = QListWidgetItem(text)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)

        if text and not self._is_right(text):
            item.setIcon(QIcon.fromTheme("warning"))
            item.setToolTip(self._wrong)

        return item

    def _add_blank(self) -> None:
        # one being typed, if any, is done with first
        self.rows.take_typed()
        self._typed()

        item = self._made_item("")
        self.rows.addItem(item)
        self._fit_height()
        self.rows.setCurrentItem(item)
        self.rows.editItem(item)

    def _typed(self) -> None:
        """A row typed in, or left blank: all of them as they are to be kept."""

        row = self.rows.currentRow()

        self._show(self._texts())

        self.rows.setCurrentRow(min(row, self.rows.count() - 1))
        self.changed.emit()

    def _remove_selected(self) -> None:
        rows = sorted(self.rows.row(i) for i in self.rows.selectedItems())
        if not rows:
            return

        for row in reversed(rows):
            self.rows.takeItem(row)

        # the next one, for the key to be pressed again
        self.rows.setCurrentRow(min(rows[0], self.rows.count() - 1))
        self._fit_height()
        self.changed.emit()

    def _selection_changed(self) -> None:
        self.remove_button.setEnabled(bool(self.rows.selectedItems()))

    def _fit_height(self) -> None:
        # all the same, marked or not
        row_height = self.rows.fontMetrics().height() + ROW_PADDING
        for row in range(self.rows.count()):
            self._item(row).setSizeHint(QSize(0, row_height))

        rows = max(MIN_ROWS, min(self.rows.count(), MAX_ROWS))
        self.rows.setFixedHeight(rows * row_height + 2 * self.rows.frameWidth())
