"""Where a list was read from, and what is done with that, in the List window."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.error_details import ErrorDetailsDialog
from gridplayer.dialogs.media_list_buttons import (
    SOURCE_ICON_PX,
    TagButton,
    corner_button,
)
from gridplayer.dialogs.media_list_error_box import ReadErrorBox
from gridplayer.dialogs.media_list_lookups import PROGRESS_BAR_HEIGHT_PX
from gridplayer.dialogs.media_list_reading import ListReader
from gridplayer.dialogs.media_list_txts import (
    copy_source_txt,
    list_error_rows,
    source_kind,
)
from gridplayer.dialogs.media_list_update_button import UpdateButton
from gridplayer.dialogs.unlink_list import UnlinkListDialog
from gridplayer.models.media_list import MediaList
from gridplayer.models.playlist import saved_list_bytes
from gridplayer.params.static import ListSourceKind
from gridplayer.params.theme import set_secondary
from gridplayer.utils.errors.video_errors import shown_read_error
from gridplayer.utils.qt import count_txt, translate
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon
from gridplayer.widgets.elided_label import ElidedLabel
from gridplayer.widgets.messagebox import QCustomMessageBox

if TYPE_CHECKING:
    from PyQt6.QtCore import QPoint

    from gridplayer.dialogs.media_list import MediaListDialog


class SourcePanel(QFrame):
    """Where the list was read from: what it is and where, the button to
    read it again in its corner, and how far reading has got under them. The
    button stops it while it reads.

    A part of the List window, which it reaches by its public names only
    (`self._window`)."""

    def __init__(self, window: MediaListDialog, reader: ListReader) -> None:
        super().__init__()

        self._window = window
        self._reader = reader

        self._source_icon = QLabel()

        self._source_title = QLabel()
        font = self._source_title.font()
        font.setBold(True)
        self._source_title.setFont(font)

        # said of a linked list, in a box of its own beside what it is, with
        # the button to unlink it in the box
        self._linked_tag = self._linked_tag_setup()
        self._linked_label.setToolTip(
            translate(
                "Dialog - List",
                "Updates from its source. Only your changes are saved in the"
                " playlist. Unlink it to add items or reorder them by hand.",
            )
        )

        # when it was last read from its source, quieter still, in the room
        # the rest of the row leaves; for a linked list, how often it is
        # read again picked from it
        self._update_button = UpdateButton(window)

        self._source_copy_button = corner_button()
        self._source_copy_button.setIcon(QIcon.fromTheme("copy"))

        self._source_button = corner_button()

        # where it came from, quieter than what it is
        self._source_label = ElidedLabel()
        set_secondary(self._source_label)

        # how far reading the list again, or what is added, has got
        self._progress_label = ElidedLabel()
        self._progress_bar = QProgressBar()
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(PROGRESS_BAR_HEIGHT_PX)

        self._progress_box = QWidget()
        progress = QVBoxLayout(self._progress_box)
        progress.setContentsMargins(0, 4, 0, 0)
        progress.setSpacing(4)
        progress.addWidget(self._progress_label)
        progress.addWidget(self._progress_bar)

        self._progress_box.hide()

        # what it could not be read for, in the same place
        self._error_box = ReadErrorBox()
        self._error_box.details_wanted.connect(self._show_error_details)
        self._error_box.again_wanted.connect(reader.try_again)
        self._error_box.hide_wanted.connect(reader.forget_error)

        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(self._source_icon)
        head.addWidget(self._source_title)
        head.addWidget(self._linked_tag)
        head.addStretch(1)
        head.addWidget(self._update_button)
        head.addWidget(self._source_copy_button)
        head.addWidget(self._source_button)

        self.setObjectName("sourcePanel")
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setStyleSheet(
            "#sourcePanel { border: 1px solid palette(mid); border-radius: 6px;"
            " background: palette(base); }"
        )

        panel = QVBoxLayout(self)
        panel.setContentsMargins(12, 6, 6, 10)
        panel.setSpacing(4)
        panel.addLayout(head)
        panel.addWidget(self._source_label)
        panel.addWidget(self._progress_box)
        panel.addWidget(self._error_box)

        self._source_button.clicked.connect(self._on_source_button)
        self._source_copy_button.clicked.connect(self.copy_source)
        self._unlink_button.clicked.connect(self.unlink)
        self.customContextMenuRequested.connect(self.show_menu)
        reader.changed.connect(self.show_state)
        reader.progressed.connect(self._show_progress)

    def stop(self) -> None:
        self._update_button.stop()

    def show_state(self) -> None:
        """Where the list was read from; for one read from nowhere, the
        panel only while what is added is read, to say how far it has got.
        What the list could not be read for, until it is read again."""

        source = self._window.media_list.source
        reader = self._reader
        is_free = not reader.is_reading_shown

        self._progress_box.setVisible(reader.is_reading_shown)
        self._error_box.show_error(None if reader.is_reading else reader.error)

        self.setVisible(source is not None or reader.is_reading_shown)
        self._source_label.setVisible(source is not None)

        if source is None:
            icon = "add-files"
            #: heading of the List window for a list with no source, made by hand
            title = translate("Dialog - List", "Adding to the list")
        else:
            icon, title = source_kind(source)
            self._source_label.setText(str(source.location))

        self._source_icon.setPixmap(
            QIcon.fromTheme(icon).pixmap(SOURCE_ICON_PX, SOURCE_ICON_PX)
        )
        self._source_title.setText(title)
        self._update_button.show_state()
        self._update_button.setEnabled(is_free)
        self._linked_tag.setVisible(
            source is not None and self._window.media_list.is_linked
        )
        self._unlink_button.setEnabled(is_free)

        self._source_copy_button.setVisible(source is not None)
        if source is not None:
            self._source_copy_button.setToolTip(copy_source_txt(source))

        self._show_source_button(source is not None)

    def refresh(self) -> None:
        self._reader.read_again("refresh")

    def link(self) -> None:
        """Read again from its source each time the playlist opens, from
        now on: read again now, for the playlist to keep only what was
        done to it."""

        added = sum(item.is_added for item in self._window.media_list.items)

        if self._window.is_reading or (added and not self._is_link_confirmed(added)):
            return

        self._reader.read_again("link")

    def unlink(self) -> None:
        """Kept in the playlist whole from now on, as it is, once the
        viewer says so: told first how much bigger that makes the
        playlist's file, for a long list."""

        media_list = self._window.media_list

        if self._window.is_reading or not media_list.is_linked:
            return

        if not self._is_unlink_confirmed(media_list):
            return

        self._window.apply(
            self._window.media_list.model_copy(update={"is_linked": False})
        )
        #: status line at the bottom of the List window: the list no longer follows its
        #: source, and stays as it is
        self._window.say(translate("Dialog - List", "Unlinked"))

    def reload(self) -> None:
        """The list as its source has it now, everything done to it here
        undone, once the viewer says so."""

        if self._window.media_list.source is None or self._window.is_reading:
            return

        if self._is_reload_confirmed():
            self._reader.read_again("reload")

    def toggle_subfolders(self) -> None:
        """A folder's list with the files of its subfolders, or without
        them: read again so, the viewer's changes kept."""

        source = self._window.media_list.source

        if source is None or source.kind != ListSourceKind.FOLDER:
            return

        self._reader.read_again(
            "subfolders",
            source.model_copy(update={"is_recursive": not source.is_recursive}),
        )

    def _is_unlink_confirmed(self, media_list: MediaList) -> bool:
        return UnlinkListDialog.ask(
            media_list.name, saved_list_bytes(media_list), parent=self._window
        )

    def _is_link_confirmed(self, added: int) -> bool:
        box = QCustomMessageBox(
            QMessageBox.Icon.Warning,
            translate("Dialog - List", "Link to Source"),
            translate("Dialog - List", "Link the list to its source?"),
            parent=self._window,
        )
        box.setInformativeText(
            translate(
                "Dialog - List",
                "Items you added ({COUNT}) will be removed. A linked list only has"
                " what its source has.",
            ).format(COUNT=count_txt(added))
        )

        link_button = box.addButton(
            translate("Dialog - List", "Link"), QMessageBox.ButtonRole.DestructiveRole
        )
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))

        box.exec()

        return box.clickedButton() is link_button

    def _is_reload_confirmed(self) -> bool:
        box = QCustomMessageBox(
            QMessageBox.Icon.Warning,
            translate("Dialog - List", "Reload and Discard Changes"),
            translate(
                "Dialog - List",
                "Reload the list and discard your changes?",
            ),
            parent=self._window,
        )
        box.setInformativeText(
            translate(
                "Dialog - List",
                "Items you added, removed or renamed and your order are reset to"
                " match the source.",
            )
        )

        reload_button = box.addButton(
            translate("Dialog - List", "Reload"), QMessageBox.ButtonRole.DestructiveRole
        )
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))

        box.exec()

        return box.clickedButton() is reload_button

    def copy_source(self) -> None:
        source = self._window.media_list.source

        if source is None:
            return

        QApplication.clipboard().setText(str(source.location))

        #: status line at the bottom of the List window: the path or link the list comes
        #: from was copied
        self._window.say(translate("Dialog - List", "Source copied"))

    def show_in_folder(self) -> None:
        source = self._window.media_list.source

        if source is not None and source.kind != ListSourceKind.URL:
            self._window.reveal(Path(source.location))

    def show_menu(self, pos: QPoint) -> None:
        source = self._window.media_list.source

        if source is None:
            return

        menu = CustomMenu(parent=self._window)

        menu.addAction(
            QIcon.fromTheme("copy"), copy_source_txt(source), self.copy_source
        )

        if source.kind != ListSourceKind.URL:
            menu.addAction(
                QIcon.fromTheme("show-in-folder"),
                translate("Dialog - List", "Show in Folder"),
                self.show_in_folder,
            )

        if source.kind == ListSourceKind.FOLDER:
            subfolders = menu.addAction(
                checked_icon(QIcon.fromTheme("folder-tree"), is_choice=False),
                translate("Dialog - List", "Include Subfolders"),
                self.toggle_subfolders,
            )
            subfolders.setCheckable(True)
            subfolders.setChecked(source.is_recursive)
            subfolders.setEnabled(not self._window.is_reading)

        menu.addSeparator()

        menu.addAction(
            QIcon.fromTheme("reload"),
            translate("Dialog - List", "Refresh"),
            self.refresh,
        ).setEnabled(not self._window.is_reading)
        menu.addAction(
            QIcon.fromTheme("empty"),
            translate("Dialog - List", "Reload and Discard Changes…"),
            self.reload,
        ).setEnabled(not self._window.is_reading)

        menu.addSeparator()

        if self._window.media_list.is_linked:
            update_menu = CustomMenu(parent=menu)
            update_menu.setTitle(translate("Dialog - List", "Update"))
            update_menu.setIcon(QIcon.fromTheme("empty"))
            self._update_button.fill_menu(update_menu)
            menu.addMenu(update_menu)

            menu.addAction(
                QIcon.fromTheme("empty"),
                translate("Dialog - List", "Unlink"),
                self.unlink,
            ).setEnabled(not self._window.is_reading)
        else:
            menu.addAction(
                QIcon.fromTheme("empty"),
                translate("Dialog - List", "Link to Source"),
                self.link,
            ).setEnabled(not self._window.is_reading)

        menu.exec(self.mapToGlobal(pos))
        menu.deleteLater()

    def _linked_tag_setup(self) -> QFrame:
        tag = QFrame()
        tag.setObjectName("linkedTag")
        tag.setStyleSheet(
            "#linkedTag { border: 1px solid palette(mid); border-radius: 4px; }"
            " #unlinkButton { border: none; border-radius: 3px; padding: 1px; }"
            " #unlinkButton:hover { background: palette(highlight); }"
        )

        self._linked_label = QLabel(translate("Dialog - List", "Linked"))
        set_secondary(self._linked_label)

        self._unlink_button = TagButton()
        self._unlink_button.setObjectName("unlinkButton")
        self._unlink_button.setIcon(QIcon.fromTheme("cross"))
        self._unlink_button.setToolTip(translate("Dialog - List", "Unlink"))
        self._unlink_button.setAccessibleName(translate("Dialog - List", "Unlink"))

        layout = QHBoxLayout(tag)
        layout.setContentsMargins(5, 1, 1, 1)
        layout.setSpacing(3)
        layout.addWidget(self._linked_label)
        layout.addWidget(self._unlink_button)

        return tag

    def _show_source_button(self, has_source: bool) -> None:
        """To read the list again; to stop reading, while it reads."""

        button = self._source_button

        if self._reader.is_reading_shown:
            button.setIcon(QIcon.fromTheme("close"))
            button.setText(translate("Dialog - List", "Stop"))
            button.setToolTip(translate("Dialog - List", "Stop"))
            button.show()
            return

        button.setIcon(QIcon.fromTheme("reload"))
        button.setText(translate("Dialog - List", "Refresh"))
        button.setToolTip(
            translate(
                "Dialog - List",
                "Update from the source. Your changes are kept.",
            )
        )
        button.setVisible(has_source)

    def _on_source_button(self) -> None:
        if self._reader.is_reading_shown:
            self._reader.stop()
        else:
            self.refresh()

    def _show_progress(self, text: str, percent: int) -> None:
        """How far reading has got: in percent where that is known, or
        under way where it is not."""

        self._progress_label.setText(text)

        if percent:
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(percent)
        else:
            self._progress_bar.setRange(0, 0)

    def _show_error_details(self) -> None:
        """All that is known of why the list could not be read, the error
        as it was raised among it, in a window of its own."""

        error = self._reader.error

        if error is None:
            return

        shown = shown_read_error(error, is_video=False)

        dialog = ErrorDetailsDialog(
            shown, list_error_rows(shown, self._window.media_list), parent=self._window
        )
        dialog.try_again.connect(self._reader.try_again)
        dialog.exec()
        dialog.deleteLater()
