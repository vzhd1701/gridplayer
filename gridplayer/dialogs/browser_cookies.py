import html
from collections.abc import Iterable, Iterator
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.params import env
from gridplayer.utils.net.browser_cookies import (
    BrowserCookiesError,
    BrowserProfile,
    failed_text,
    find_browsers,
    is_chromium_readable,
    is_flatpak_firefox_allowed,
    profile_in_folder,
    read_cookies,
)
from gridplayer.utils.net.cookies import CookieJar, of_sites, site_counts
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import translate
from gridplayer.utils.system.portal_folder import choose_folder
from gridplayer.utils.text_search import Query
from gridplayer.utils.there import there
from gridplayer.version import __app_url__
from gridplayer.widgets.elided_label import ElidedLabel

# ticked from the start where the profile has them: what the app is mostly
# signed in to play
USUAL_SITES = ("youtube.com", "google.com", "x.com", "twitter.com")

SITE_COLUMN = 0
COUNT_COLUMN = 1
COUNT_COLUMN_WIDTH = 70

# where the Firefox the Flatpak or the Snap can't see keeps its profiles
FIREFOX_FOLDER_URL = f"{__app_url__}#firefox-in-the-flatpak-and-the-snap"

# rows of the list shown at once, before it scrolls
SHOWN_ROWS = 12


class ImportBrowserCookiesDialog(QDialog):
    """Which sites' cookies to take from which browser profile.

    The profile picked is read whole, off the interface thread, to list its
    sites; only the ticked ones are taken, and the rest is dropped with the
    dialog. Sites, counts and the profile's name only, never a value.
    """

    def __init__(
        self,
        stored_sites: Iterable[str] = (),
        source: BrowserCookieSource | None = None,
        profiles: Iterable[BrowserProfile] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle(
            translate("SettingsDialog - Cookies", "Import from Browser")
        )
        self.setModal(True)

        source = source or BrowserCookieSource()

        self._jar: CookieJar | None = None
        self._profile: BrowserProfile | None = None
        self._reads = 0
        self._wanted = {*stored_sites, *USUAL_SITES, *source.sites}

        self._reader = OffThread(self)
        self._reader.done.connect(self._read)

        # the profile picked, for one listed by a name that isn't telling;
        # cut short in the middle, whole in its tooltip
        self.folder = ElidedLabel(parent=self)

        self.browsers = QComboBox(self)
        self._fill_browsers(find_browsers() if profiles is None else profiles, source)
        self.browsers.activated.connect(self._browser_picked)

        self.status = QLabel(self)
        self.status.setWordWrap(True)

        self.search = QLineEdit(self)
        self.search.setPlaceholderText(translate("SettingsDialog - Cookies", "Search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)

        self.sites = self._ui_sites()

        hint = QLabel(
            translate(
                "SettingsDialog - Cookies", "Only the ticked sites are imported."
            ),
            self,
        )
        hint.setWordWrap(True)

        self.buttons = QDialogButtonBox(self)
        self.import_button = self.buttons.addButton(
            translate("SettingsDialog - Cookies", "Import"),
            QDialogButtonBox.ButtonRole.AcceptRole,
        )
        self.buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        form = QFormLayout()
        form.addRow(translate("SettingsDialog - Cookies", "Browser"), self.browsers)
        form.addRow(translate("SettingsDialog - Cookies", "Folder"), self.folder)

        root = QVBoxLayout(self)
        root.addLayout(form)

        # what can't be read here, and what is to be allowed first
        self.note = None if is_chromium_readable() else self._ui_chromium_note()
        if self.note is not None:
            root.addWidget(self.note)

        root.addWidget(self.status)
        root.addWidget(self.search)
        root.addWidget(self.sites)
        root.addWidget(hint)
        root.addWidget(self.buttons)

        self.resize(self.sizeHint().width() + 120, self.sizeHint().height())

        if self.browsers.currentData() is None:
            # nothing found: the folder is for the user to pick, when they want
            self._show_error(
                translate(
                    "SettingsDialog - Cookies",
                    "No browser found. Choose a profile folder.",
                )
            )
        else:
            self._browser_picked(self.browsers.currentIndex())

    @classmethod
    def get(
        cls,
        stored_sites: Iterable[str] = (),
        source: BrowserCookieSource | None = None,
        parent: QWidget | None = None,
    ) -> tuple[CookieJar, BrowserCookieSource] | None:
        """The cookies of the sites ticked, and where they came from, or None
        where the dialog was dismissed."""

        dialog = cls(stored_sites=stored_sites, source=source, parent=parent)

        try:
            if not dialog.exec():
                return None

            return dialog.picked_jar, dialog.picked_source
        finally:
            # every cookie of the profile, logins and all
            dialog._jar = None
            dialog.deleteLater()

    @property
    def ticked_sites(self) -> list[str]:
        return [
            item.text(SITE_COLUMN)
            for item in self._site_items()
            if item.checkState(SITE_COLUMN) == Qt.CheckState.Checked
        ]

    @property
    def picked_jar(self) -> CookieJar:
        return of_sites(self._jar, self.ticked_sites)

    @property
    def picked_source(self) -> BrowserCookieSource:
        if self._profile is None:
            return BrowserCookieSource()

        return self._profile.source(self.ticked_sites)

    def _ui_sites(self) -> QTreeWidget:
        sites = QTreeWidget(self)
        sites.setColumnCount(2)
        sites.setHeaderLabels(
            [
                translate("SettingsDialog - Cookies", "Site"),
                translate("SettingsDialog", "Cookies"),
            ]
        )
        sites.setRootIsDecorated(False)
        sites.setUniformRowHeights(True)

        header = sites.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(SITE_COLUMN, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COUNT_COLUMN, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COUNT_COLUMN, COUNT_COLUMN_WIDTH)

        sites.setMinimumHeight(sites.fontMetrics().height() * 2 * SHOWN_ROWS)
        sites.itemChanged.connect(self._site_ticked)

        return sites

    def _ui_chromium_note(self) -> QLabel:
        if env.IS_WINDOWS:
            text = translate(
                "SettingsDialog - Cookies",
                "Chrome, Edge and other browsers like them lock their cookies on"
                " Windows. Use Firefox, or export a cookies.txt.",
            )
        else:
            text = translate(
                "SettingsDialog - Cookies",
                "Only Firefox can be read here. For other browsers, export a"
                " cookies.txt.",
            )

        text = html.escape(text)

        if env.IS_SNAP or (env.IS_FLATPAK and not is_flatpak_firefox_allowed()):
            text += f"<br>{self._firefox_folder_html()}"

        note = QLabel(text, self)
        note.setTextFormat(Qt.TextFormat.RichText)
        note.setOpenExternalLinks(True)
        note.setWordWrap(True)

        return note

    @staticmethod
    def _firefox_folder_html() -> str:
        # the Flatpak sees the Flatpak Firefox once the user allows it, the
        # Snap any Firefox once its folder is picked
        if env.IS_FLATPAK:
            text = translate(
                "SettingsDialog - Cookies",
                "GridPlayer needs your permission to read the Flatpak Firefox.",
            )
            #: a link after "GridPlayer needs your permission to read the Flatpak
            #: Firefox."
            link = translate("SettingsDialog - Cookies", "How to allow it")
        else:
            #: "Other profile folder..." is the last item of the Browser list
            text = translate(
                "SettingsDialog - Cookies",
                'To read Firefox, pick "Other profile folder..." and choose its'
                " profile folder.",
            )
            #: a link after "To read Firefox, pick ... and choose its profile
            #: folder."
            link = translate("SettingsDialog - Cookies", "Where to find it")

        return (
            f'{html.escape(text)} <a href="{FIREFOX_FOLDER_URL}">'
            f"{html.escape(link)}</a>"
        )

    def _fill_browsers(
        self, profiles: Iterable[BrowserProfile], source: BrowserCookieSource
    ) -> None:
        current = None

        for profile in profiles:
            self._list_profile(profile)

            if source.is_set and str(profile.path) == source.path:
                current = self.browsers.count() - 1

        # a folder picked before, and not among those found
        if current is None and source.is_set and Path(source.path).exists():
            self._list_profile(
                BrowserProfile(source.browser, source.title, Path(source.path))
            )
            current = self.browsers.count() - 1

        self.browsers.addItem(
            translate("SettingsDialog - Cookies", "Other profile folder..."), None
        )

        self.browsers.setCurrentIndex(current or 0)

    def _list_profile(self, profile: BrowserProfile, at: int | None = None) -> None:
        """In the list of browsers, at the end or before `at`, its folder in
        its tooltip."""

        at = self.browsers.count() if at is None else at

        self.browsers.insertItem(at, profile.title, profile)
        self.browsers.setItemData(at, str(profile.path), Qt.ItemDataRole.ToolTipRole)

    def _browser_picked(self, index: int) -> None:
        profile = self.browsers.itemData(index)

        if profile is None:
            profile = self._pick_folder()

            if profile is None:
                if self._profile is not None:
                    self._show_profile(self._profile)
                return

        self._profile = profile
        self._read_profile(profile)

    def _pick_folder(self) -> BrowserProfile | None:
        folder = choose_folder(
            self, translate("SettingsDialog - Cookies", "Choose a profile folder")
        )

        if not folder:
            return None

        profile = profile_in_folder(Path(folder))

        if profile is None:
            self._show_error(
                translate(
                    "SettingsDialog - Cookies",
                    "There's no browser profile in this folder.",
                )
            )
            return None

        listed = self._listed_at(profile.path)

        if listed is not None:
            self.browsers.setCurrentIndex(listed)
            return self.browsers.itemData(listed)

        # listed from now on, before "Other profile folder..."
        at = self.browsers.count() - 1
        self._list_profile(profile, at)
        self.browsers.setCurrentIndex(at)

        return profile

    def _listed_at(self, path: Path) -> int | None:
        for index in range(self.browsers.count()):
            listed = self.browsers.itemData(index)
            if isinstance(listed, BrowserProfile) and listed.path == path:
                return index

        return None

    def _show_profile(self, profile: BrowserProfile) -> None:
        for index in range(self.browsers.count()):
            if self.browsers.itemData(index) == profile:
                self.browsers.setCurrentIndex(index)
                return

    def _read_profile(self, profile: BrowserProfile) -> None:
        self._reads += 1
        self._jar = None

        self.folder.setText(str(profile.path))
        self.sites.clear()
        self.status.setText(translate("SettingsDialog - Cookies", "Reading..."))
        self.status.show()
        self.import_button.setEnabled(False)

        self._reader.run(str(self._reads), read_cookies, profile.browser, profile.path)

    def _read(self, what: str, jar: CookieJar | None, error: Exception | None) -> None:
        # a profile picked since, or one read before it
        if what != str(self._reads):
            return

        if error is not None:
            self._show_error(
                str(error)
                if isinstance(error, BrowserCookiesError)
                else failed_text(error)
            )
            return

        self._jar = jar

        self._fill_sites(site_counts(jar))

        if jar is None or not len(jar):
            self._show_error(
                translate(
                    "SettingsDialog - Cookies", "There are no cookies in this profile."
                )
            )
            return

        self.status.hide()
        self._refresh_import()

    def _show_error(self, text: str) -> None:
        self.status.setText(text)
        self.status.show()
        self._refresh_import()

    def _fill_sites(self, counts: Iterable[tuple[str, int]]) -> None:
        self.sites.blockSignals(True)

        # the ticked ones first in sight
        for site, count in sorted(
            counts, key=lambda entry: entry[0] not in self._wanted
        ):
            item = QTreeWidgetItem(self.sites, [site, str(count)])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                SITE_COLUMN,
                Qt.CheckState.Checked
                if site in self._wanted
                else Qt.CheckState.Unchecked,
            )

        self.sites.blockSignals(False)

        self._filter(self.search.text())

    def _site_ticked(self, item: QTreeWidgetItem, column: int) -> None:
        if column != SITE_COLUMN:
            return

        site = item.text(SITE_COLUMN)

        # kept for another profile picked after
        if item.checkState(SITE_COLUMN) == Qt.CheckState.Checked:
            self._wanted.add(site)
        else:
            self._wanted.discard(site)

        self._refresh_import()

    def _refresh_import(self) -> None:
        self.import_button.setEnabled(self._jar is not None and bool(self.ticked_sites))

    def _filter(self, text: str) -> None:
        query = Query(text)

        for item in self._site_items():
            item.setHidden(bool(query) and not query.is_in((item.text(SITE_COLUMN),)))

    def _site_items(self) -> Iterator[QTreeWidgetItem]:
        for index in range(self.sites.topLevelItemCount()):
            yield there(self.sites.topLevelItem(index), "There is no such row")
