from collections.abc import Iterable
from typing import cast

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QKeyEvent, QShowEvent
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gridplayer.utils.qt import translate
from gridplayer.utils.text_search import Query
from gridplayer.utils.there import there

# rows of the list shown at once, before it scrolls
SHOWN_ROWS = 14


class PickTranslationDialog(QDialog):
    """Which language to have the site's automatic captions translated into.

    A site can offer well over a hundred, too many for a menu to walk: here
    they can be typed for, and the one picked is where the list opens.
    """

    def __init__(
        self,
        languages: Iterable[tuple[str, str]],
        current: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle(
            translate("Dialog - Auto-translated subtitles", "Auto-Translated Subtitles")
        )
        self.setModal(True)

        self.search = QLineEdit(self)
        self.search.setPlaceholderText(
            translate("Dialog - Auto-translated subtitles", "Search")
        )
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)

        self.languages = QListWidget(self)
        for tag, name in languages:
            item = QListWidgetItem(name, self.languages)
            item.setData(Qt.ItemDataRole.UserRole, tag)
            # found by its code too: "pt-BR", "zh-Hans"
            item.setData(Qt.ItemDataRole.ToolTipRole, tag)

            if tag == current:
                self.languages.setCurrentItem(item)

        if self.languages.currentItem() is None and self.languages.count():
            self.languages.setCurrentRow(0)

        self.languages.itemActivated.connect(lambda _item: self.accept())

        row_height = self.languages.sizeHintForRow(0) if self.languages.count() else 20
        self.languages.setMinimumHeight(row_height * SHOWN_ROWS)

        hint = QLabel(
            translate(
                "Dialog - Auto-translated subtitles",
                "Machine translated from the automatic captions. Some sites"
                " only give them to signed-in users.",
            ),
            self,
        )
        hint.setWordWrap(True)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addWidget(self.search)
        root.addWidget(self.languages)
        root.addWidget(hint)
        root.addWidget(buttons)

        # typing goes to the search, arrows and Enter still to the list
        self.search.installEventFilter(self)
        self.search.setFocus()

        self.resize(self.sizeHint().width() + 80, self.sizeHint().height())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)

        current = self.languages.currentItem()
        if current is not None:
            self.languages.scrollToItem(
                current, QListWidget.ScrollHint.PositionAtCenter
            )

    def eventFilter(self, watched: QObject | None, event: QEvent) -> bool:
        if watched is self.search and event.type() == event.Type.KeyPress:
            if cast("QKeyEvent", event).key() in {
                Qt.Key.Key_Up,
                Qt.Key.Key_Down,
                Qt.Key.Key_PageUp,
                Qt.Key.Key_PageDown,
            }:
                self.languages.event(event)
                return True

        return super().eventFilter(watched, event)

    def _filter(self, text: str) -> None:
        # as the settings are searched: from the start of words, any accents
        query = Query(text)
        first_shown = None

        for row in range(self.languages.count()):
            item = there(self.languages.item(row), "There is no such language")
            tag = item.data(Qt.ItemDataRole.UserRole)
            is_match = not query or query.is_in((item.text(), tag))

            item.setHidden(not is_match)

            if is_match and first_shown is None:
                first_shown = item

        current = self.languages.currentItem()

        if current is None or current.isHidden():
            self.languages.setCurrentItem(first_shown)

    @property
    def picked(self) -> str | None:
        item = self.languages.currentItem()

        if item is None or item.isHidden():
            return None

        return item.data(Qt.ItemDataRole.UserRole)

    @classmethod
    def get_language(
        cls,
        languages: Iterable[tuple[str, str]],
        current: str | None = None,
        parent: QWidget | None = None,
    ) -> str | None:
        """The tag of the language picked, or None where it was dismissed.

        languages: (tag, name) pairs, in the order to list them.
        """

        dialog = cls(languages, current=current, parent=parent)

        return dialog.picked if dialog.exec() else None
