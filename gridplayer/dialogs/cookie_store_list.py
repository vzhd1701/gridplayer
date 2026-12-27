import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PyQt6 import QtWidgets
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QFileDialog

from gridplayer.dialogs.browser_cookies import ImportBrowserCookiesDialog
from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.utils.net.browser_cookies import (
    BrowserCookiesError,
    LastRead,
    last_read,
    note_read,
    read_again,
)
from gridplayer.utils.net.cookies import (
    CookieImportError,
    CookieJar,
    DomainRow,
    domain_summary,
    jar_or_none,
    merged_with,
    of_sites,
    parse_cookies,
    replaced_sites,
    site_of,
    without_domains,
)
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import translate
from gridplayer.widgets.browser_cookie_card import BrowserCookieCard
from gridplayer.widgets.settings_controls import (
    ICON_BUTTON_SIZE,
    RoundedBox,
    icon_button,
)

DOMAIN_COLUMN = 0
COUNT_COLUMN = 1
EXPIRES_COLUMN = 2

COUNT_COLUMN_WIDTH = 70
EXPIRES_COLUMN_WIDTH = 170

# reads better than a hyphen between two dates that are full of them
EXPIRY_SPAN_DASH = chr(0x2013)


class CookieStoreList(QtWidgets.QWidget):
    """Where the cookie jar is looked at, added to and thinned out.

    Hosts and counts only, never a value: cookies are logins, and this page
    is as likely as any other to be read over somebody's shoulder.

    Nothing here touches the disk. What is shown is a jar of its own until
    the dialog is accepted, so Cancel undoes an import the way it undoes
    every other change in the dialog.
    """

    error = pyqtSignal(str)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self._jar: CookieJar | None = None
        # where the cookies of some sites were taken from a browser, to take
        # them again on start; staged like the jar
        self._source = BrowserCookieSource()
        # the source being read by Read now
        self._reading: BrowserCookieSource | None = None
        # the browser read by Import here, kept as the last read once OK
        # is pressed
        self._imported: LastRead | None = None
        # the browser's sites taken here, by Import or Read now: OK puts
        # them in as they are
        self._took_from_browser = False

        self._reader = OffThread(self)
        self._reader.done.connect(self._read_now_done)

        # in a section of its own, above the list: the dialog places it
        self.browser_card = BrowserCookieCard()
        self.browser_card.import_clicked.connect(self.import_from_browser)
        self.browser_card.read_clicked.connect(self.read_now)
        self.browser_card.stop_clicked.connect(self.stop_reading)

        self.table = self.ui_table()
        self.summary = QtWidgets.QLabel()
        self.buttons = self.ui_buttons()

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addLayout(self.buttons)
        layout.addWidget(RoundedBox(self.table))
        layout.addWidget(self.summary)

        self.table.itemSelectionChanged.connect(self.refresh_buttons)

        self.set_jar(None)

    def ui_table(self) -> QtWidgets.QTableWidget:
        table = QtWidgets.QTableWidget(parent=self)
        table.setColumnCount(3)

        table.setHorizontalHeaderLabels(
            [
                translate("SettingsDialog", "Domain"),
                translate("SettingsDialog", "Cookies"),
                translate("SettingsDialog", "Expires"),
            ]
        )

        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(
            QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection
        )
        table.setSelectionBehavior(
            QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows
        )
        table.verticalHeader().hide()

        header = table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        header.setSectionResizeMode(
            DOMAIN_COLUMN, QtWidgets.QHeaderView.ResizeMode.Stretch
        )
        header.setSectionResizeMode(
            COUNT_COLUMN, QtWidgets.QHeaderView.ResizeMode.Fixed
        )
        header.setSectionResizeMode(
            EXPIRES_COLUMN, QtWidgets.QHeaderView.ResizeMode.Fixed
        )
        header.resizeSection(COUNT_COLUMN, COUNT_COLUMN_WIDTH)
        header.resizeSection(EXPIRES_COLUMN, EXPIRES_COLUMN_WIDTH)

        return table

    def ui_buttons(self) -> QtWidgets.QHBoxLayout:
        buttons = QtWidgets.QHBoxLayout()

        # it opens a file, as the folder picker of a path field does
        self.import_file_button = icon_button(
            "browse-folder", translate("SettingsDialog", "Import from file...")
        )
        self.import_file_button.clicked.connect(self.import_from_file)

        self.paste_button = icon_button(
            "paste", translate("SettingsDialog", "Paste from clipboard")
        )
        self.paste_button.clicked.connect(self.import_from_clipboard)

        self.remove_button = icon_button("cross", translate("SettingsDialog", "Remove"))
        self.remove_button.clicked.connect(self.remove_selected)

        # spelled out: it throws away every login at once
        self.clear_button = QtWidgets.QPushButton(
            QIcon.fromTheme("trash"), translate("SettingsDialog", "Clear all")
        )
        self.clear_button.setFixedHeight(ICON_BUTTON_SIZE.height())
        self.clear_button.clicked.connect(self.clear)

        # the dialog says what it opens: the steps are its own
        self.help_button = icon_button(
            "question", translate("SettingsDialog", "How to export cookies")
        )

        buttons.addWidget(self.import_file_button)
        buttons.addWidget(self.paste_button)
        buttons.addWidget(self.remove_button)
        buttons.addWidget(self.clear_button)
        buttons.addStretch()
        buttons.addWidget(self.help_button)

        return buttons

    @property
    def jar(self) -> CookieJar | None:
        """What the store would hold, were the dialog accepted now."""

        return self._jar

    @property
    def source(self) -> BrowserCookieSource:
        """Where the cookies would be taken from again, were the dialog
        accepted now."""

        return self._source

    @property
    def took_from_browser(self) -> bool:
        """Whether the browser's sites were taken here, by Import or Read
        now, rather than left as the page started."""

        return self._took_from_browser

    def set_source(self, source: BrowserCookieSource) -> None:
        self._source = source

        self.refresh_card()

    def keep_reads(self) -> None:
        """The dialog was accepted: an Import's read is the last read."""

        if self._imported is not None and _is_read_of(self._imported, self._source):
            note_read(self._source)

    def refresh_card(self) -> None:
        source = self._source
        imported = self._imported

        self.browser_card.show_source(
            source,
            len(of_sites(self._jar, source.sites)),
            imported if _is_read_of(imported, source) else last_read(source),
            is_reading=self._reading is not None,
        )

    @property
    def selected_domains(self) -> list[str]:
        rows = sorted({item.row() for item in self.table.selectedItems()})

        cells = (self.table.item(row, DOMAIN_COLUMN) for row in rows)
        return [cell.text() for cell in cells if cell is not None]

    def set_jar(self, jar: CookieJar | None) -> None:
        self._jar = jar_or_none(jar)

        self.refresh_table()

    def refresh_table(self) -> None:
        rows = domain_summary(self._jar)

        self.table.clearContents()
        self.table.setRowCount(len(rows))

        for row_idx, row in enumerate(rows):
            self._fill_row(row_idx, row)

        self.summary.setText(_summary_text(rows))

        self.refresh_buttons()
        self.refresh_card()

    def refresh_buttons(self) -> None:
        self.remove_button.setEnabled(bool(self.table.selectedItems()))
        self.clear_button.setEnabled(self._jar is not None)

    def import_from_file(self) -> None:
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            translate("SettingsDialog", "Open cookies file"),
            "",
            #: file types in the open window: translate "Cookies" and "All files", keep
            #: the rest as it is
            translate("SettingsDialog", "Cookies (*.txt *.json);;All files (*)"),
        )

        if not file_name:
            return

        try:
            text = _read_text(file_name)
        except OSError as e:
            self.error.emit(str(e))
            return

        self.import_text(text)

    def import_from_browser(self) -> None:
        stored_sites = {site_of(cookie.domain) for cookie in self._jar or ()}

        picked = ImportBrowserCookiesDialog.get(
            stored_sites=stored_sites, source=self._source, parent=self
        )

        if picked is None:
            return

        jar, source = picked

        # the dialog read it just now; the run's last read once OK is pressed
        self._imported = LastRead(source.browser, source.path, time.time())
        self._took_from_browser = True

        # what the browser has now for those sites, in place of what was
        self._source = source
        self.set_jar(replaced_sites(self._jar, source.sites, jar))

    def read_now(self) -> None:
        """Take the source's sites from the browser again, now.

        Into the store at once, as a read on start would, and into what
        the page shows: OK saves that, and Cancel keeps what was read.
        """

        if not self._source.is_set or self._reading is not None:
            return

        self._reading = self._source
        self.refresh_card()

        self._reader.run("read", read_again, self._source)

    def _read_now_done(
        self, _what: str, jar: CookieJar | None, error: Exception | None
    ) -> None:
        source, self._reading = self._reading, None

        if error is None and source == self._source:
            self._took_from_browser = True
            self.set_jar(replaced_sites(self._jar, source.sites, jar))
        elif error is not None and not isinstance(error, BrowserCookiesError):
            # the store couldn't be written: the card says only how reads go
            self.error.emit(str(error))

        self.refresh_card()

    def stop_reading(self) -> None:
        """Take nothing from the browser again; what it gave stays."""

        self.set_source(BrowserCookieSource())

    def import_from_clipboard(self) -> None:
        self.import_text(QApplication.clipboard().text())

    def import_text(self, text: str) -> None:
        """Add whatever cookies are in this text to the ones already here."""

        try:
            incoming = parse_cookies(text)
        except CookieImportError as e:
            self.error.emit(str(e))
            return

        self.set_jar(merged_with(self._jar, incoming))

    def remove_selected(self) -> None:
        domains = self.selected_domains

        if not domains:
            return

        # the browser's sites stay as they are: Read now, or the next start,
        # takes them again; ✕ on its card is how to stop that
        self.set_jar(without_domains(self._jar, domains))

    def clear(self) -> None:
        self.set_jar(None)

    def _fill_row(self, row_idx: int, row: DomainRow) -> None:
        cells = (
            (DOMAIN_COLUMN, row.domain),
            (COUNT_COLUMN, str(row.count)),
            (EXPIRES_COLUMN, _expiry_text(row)),
        )

        for column, text in cells:
            self.table.setItem(row_idx, column, QtWidgets.QTableWidgetItem(text))


def _read_text(file_name: str) -> str:
    # utf-8-sig so a byte order mark from a Windows export does not end up
    # glued to the first line the parser looks at
    return Path(file_name).read_text(encoding="utf-8-sig", errors="replace")


def _expiry_text(row: DomainRow) -> str:
    """Over what span this host's good cookies run out.

    An export carries the odd cookie that lapsed on the way out of the
    browser, so the span covers the ones still standing. Only when none of
    them is does the row say the whole host has gone off.
    """

    if row.expires_from is None or row.expires_to is None:
        if row.is_expired:
            #: in the Expires column: the cookie has run out
            return translate("SettingsDialog - Cookies", "expired")

        #: in the Expires column: the cookie ends when the browser closes
        return translate("SettingsDialog - Cookies", "session")

    first = _date_text(row.expires_from)
    last = _date_text(row.expires_to)

    if first == last:
        return first

    return f"{first} {EXPIRY_SPAN_DASH} {last}"


def _date_text(expires: int) -> str:
    # stored in UTC, read by somebody sitting in their own timezone
    lapses = datetime.fromtimestamp(expires, tz=UTC).astimezone()

    return lapses.strftime("%Y-%m-%d")


def _summary_text(rows: Sequence[DomainRow]) -> str:
    if not rows:
        return translate("SettingsDialog - Cookies", "No cookies stored")

    cookies = sum(row.count for row in rows)

    # labelled rather than written out, so no count has to agree with a
    # noun; the project has no plural forms and this is a poor reason to
    # give translators their first
    return translate(
        "SettingsDialog - Cookies", "Cookies: {COOKIES}    Domains: {DOMAINS}"
    ).format(COOKIES=cookies, DOMAINS=len(rows))


def _is_read_of(read: LastRead | None, source: BrowserCookieSource) -> bool:
    return read is not None and (read.browser, read.path) == (
        source.browser,
        source.path,
    )
