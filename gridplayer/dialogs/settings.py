import html
import logging
from collections.abc import Callable, Mapping
from functools import cached_property, partial
from typing import TYPE_CHECKING

from PyQt6.QtCore import QLocale, QUrl
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.checkup import CheckupDialog
from gridplayer.dialogs.cookie_store_list import CookieStoreList
from gridplayer.dialogs.paged_dialog import NoticeBubble, PagedDialog
from gridplayer.dialogs.update_notice import (
    show_check_failed,
    show_up_to_date,
    show_update,
    show_ytdlp_result,
)
from gridplayer.models.settings_draft import SettingsMode, SetValue
from gridplayer.mpv_player import conf
from gridplayer.mpv_player.libmpv import load_mpv
from gridplayer.mpv_player.window_output import is_mpv_window_output
from gridplayer.params import env
from gridplayer.params.app_dir import get_app_data_dir
from gridplayer.params.settings_fields.advanced import driver_notice
from gridplayer.params.settings_fields.kinds import (
    Info,
    InMenu,
    KeymapField,
    Page,
    ResolverPatternsField,
    Section,
    TextListField,
)
from gridplayer.params.settings_fields.registry import FIELDS
from gridplayer.params.settings_pages import PAGES
from gridplayer.params.static import CacheMode, VideoDriver, YtdlpChannel
from gridplayer.params.theme import set_secondary
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings, default_value
from gridplayer.utils import cache
from gridplayer.utils.errors.network_errors import failure_txt
from gridplayer.utils.net.cookies import (
    cookie_store,
    of_sites,
    replaced_sites,
    same_cookies,
)
from gridplayer.utils.net.network import opts_for
from gridplayer.utils.net.update_check import newer_release
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.players.media_libs import MediaLib, lib_of_driver
from gridplayer.utils.players.video_driver import session_video_driver
from gridplayer.utils.qt import translate
from gridplayer.utils.system.show_in_folder import FolderRevealer, open_folder
from gridplayer.utils.there import there
from gridplayer.utils.video.screenshots import unknown_specifiers
from gridplayer.version import __app_url__
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.settings_controls import Icon, icon_button
from gridplayer.widgets.settings_form import SettingsForm
from gridplayer.widgets.ytdlp_in_use import YtdlpBundled, YtdlpInUse

if TYPE_CHECKING:
    from gridplayer.utils.net.network import NetworkOpts
    from gridplayer.utils.net.update_check import Release
    from gridplayer.utils.ytdlp.ytdlp_update import Result
    from gridplayer.widgets.browser_cookie_card import BrowserCookieCard


_log = logging.getLogger(__name__)

COOKIES_FAQ_URL = (
    "https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
)
COOKIES_README_URL = f"{__app_url__}#streaming-cookies"

# beside the label of a setting the open playlist has its own value for
MARK_ICON_PX = 16

# as many menu items of a plugin's are told of in its row, and the rest only
# on its page
IN_MENU_MAX = 2

# Each a table or a list saved as one value: read from the file as the window
# opens, or one row changed here would take away those another player saved since
_TABLE_FIELDS = (KeymapField, ResolverPatternsField, TextListField)

# each library's log level, there to set only while its driver is chosen
_LOG_LEVEL_OF_LIB = {
    "logging/log_level_vlc": MediaLib.VLC,
    "logging/log_level_mpv": MediaLib.MPV,
}


def _told_of(item: InMenu) -> Info:
    if item.shortcuts is None:
        text = ""
    else:
        text = ", ".join(item.shortcuts) or translate("SettingsDialog", "No shortcut")

    return Info(item.path, text, icon=item.icon)


def _on_the_right(*widgets: QWidget) -> QWidget:
    """Widgets on a line, on the right of it."""

    row = QWidget()

    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addStretch(1)
    for widget in widgets:
        layout.addWidget(widget)

    return row


class SettingsDialog(PagedDialog):
    """The pages of gridplayer.params.settings_pages, each one a SettingsForm.

    What is here is what a page can't say for itself: the buttons and lists
    that aren't settings (the Slots), and the few settings that lean on each
    other in a way a rule can't put.
    """

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)

        self.ui_build()
        self.ui_connect()

        self._show_ytdlp()

        self.load_settings()

        self.measure_cache()
        self.switch_page(None)
        self.fit_to_index()

    # building

    def ui_build(self) -> None:
        self.setWindowTitle(translate("SettingsDialog", "Settings"))

        body = self.build_index(search=True)

        self.dataDirOpen = QPushButton(
            QIcon.fromTheme("show-in-folder"),
            translate("SettingsDialog", "Open data folder"),
        )
        self.dataDirOpen.setMinimumWidth(130)
        self.dataDirOpen.setToolTip(
            translate(
                "SettingsDialog",
                "Holds the log, settings and cookies. You can also put a JavaScript"
                " runtime here.",
            )
        )

        buttons = QHBoxLayout()
        buttons.addWidget(self.dataDirOpen)
        buttons.addWidget(self.buttonBox, 1)

        root = QVBoxLayout(self)
        root.addLayout(body, 1)
        root.addLayout(buttons)

        # the pages last, built where they go: a widget moved under another
        # parent is styled over again, all of it, and the pages are most of
        # what the dialog has
        self._build_index()

    def _build_index(self) -> None:
        slots = self._slots()

        for group in PAGES:
            self.add_heading(group.title)

            for page in group.pages:
                self._add_settings(page, slots)
                for key in page.inner | page.in_menu:
                    self._add_inner(page, key, slots)

    def _add_inner(
        self, page: Page, key: str, slots: Mapping[str, Callable[[], QWidget]]
    ) -> None:
        """The page opened from a setting's row, and what the setting adds to
        the menu: said in the row, and listed on that page if it's long."""

        inner = page.inner.get(key)
        items = page.in_menu[key]() if key in page.in_menu else ()
        told = [html.escape(item.path) for item in items[:IN_MENU_MAX]]

        if len(items) > IN_MENU_MAX:
            if inner is None:
                field = FIELDS[key]
                inner = Page(f"{key}_in_menu", field.label, icon=field.icon)
            #: heading over a list of the menu items a plugin adds
            heading = translate("SettingsDialog", "In the menu")
            inner = inner.with_items(Section(heading, *map(_told_of, items)))

            #: a link after a list of menu items, to the rest of them; COUNT is
            #: how many
            more = translate("SettingsDialog", "{COUNT} more").format(
                COUNT=len(items) - IN_MENU_MAX
            )
            told.append(f'<a href="#more">{more}</a>')

        if inner is not None:
            self._add_settings(inner, slots, opened_from=(page, key))

        if not told:
            return

        line = self.forms[page.id].add_line(
            key,
            #: before the menu items a plugin adds, as "Add > Open Copied Links"
            translate("SettingsDialog", "In the menu:"),
            ", ".join(told),
        )
        if inner is not None:
            line.linkActivated.connect(lambda _: self.show_page(inner.id))

    def _add_settings(
        self,
        page: Page,
        slots: Mapping[str, Callable[[], QWidget]],
        *,
        opened_from: tuple[Page, str] | None = None,
    ) -> None:
        form = SettingsForm(
            page.items,
            reset_to=default_value,
            mode=SettingsMode.DEFAULTS,
            slots=slots,
        )
        note = self._mark_playlist_own(form)
        self.add_form_page(page, form, note, opened_from=opened_from)

    def _mark_playlist_own(self, form: SettingsForm) -> str | None:
        """The settings the open playlist has its own value for, which a
        change here won't reach: marked on their rows, and said at the top
        of the page, as what it says."""

        session = PlaylistSettings()

        own = [key for key in form.keys() if session.is_overridden(key)]

        if not own:
            return None

        # every row marked would say nothing
        if len(own) == len(form.keys()):
            return translate(
                "SettingsDialog",
                "The open playlist keeps all its settings. A change here won't"
                " reach it.",
            )

        for key in own:
            form.add_mark(key, self._own_value_mark(form, key, session.get(key)))

        return translate(
            "SettingsDialog",
            "The open playlist has its own value for the settings marked with the"
            " playlist icon. A change here won't reach it.",
        )

    @staticmethod
    def _own_value_mark(form: SettingsForm, key: str, value: object) -> QWidget:
        mark = Icon("page-playlist", MARK_ICON_PX)

        text = form.text_of(key, value)
        if text is None:
            mark.setToolTip(
                #: tooltip of a setting the open playlist has a value of its own for
                translate("SettingsDialog", "The open playlist has its own value.")
            )
        else:
            mark.setToolTip(
                #: tooltip of a setting the open playlist has a value of its own for;
                #: VALUE is that value
                translate(
                    "SettingsDialog", "The open playlist has its own value: {VALUE}"
                ).format(VALUE=text)
            )

        return mark

    def _slots(self) -> Mapping[str, Callable[[], QWidget]]:
        """What fills each Slot of the pages: _slot_<name>."""

        return {
            name.removeprefix("_slot_"): getattr(self, name)
            for name in dir(type(self))
            if name.startswith("_slot_")
        }

    def _slot_driver_notice(self) -> NoticeBubble:
        self.driverNotice = NoticeBubble()
        return self.driverNotice

    def _slot_cache_clear(self) -> QWidget:
        self.cacheSize = QLabel()
        set_secondary(self.cacheSize)

        self.cacheClear = QPushButton(
            QIcon.fromTheme("trash"), translate("SettingsDialog", "Clear")
        )
        self.cacheClear.setToolTip(
            translate(
                "SettingsDialog", "Delete everything in the cache folder:\n{FOLDER}"
            ).format(FOLDER=cache.cache_root())
        )
        self.cacheClear.clicked.connect(self.clear_cache)

        # the folder it is in, as a folder field's button
        self.cacheOpen = icon_button(
            "show-in-folder", translate("SettingsDialog", "Open Folder")
        )
        self.cacheOpen.clicked.connect(self.open_cache_dir)

        row = _on_the_right(self.cacheSize, self.cacheClear, self.cacheOpen)
        # as far apart as fields in a row are
        there(row.layout(), "The row has no layout").setSpacing(8)
        return row

    def _slot_screenshot_template_help(self) -> QPushButton:
        self.screenshotsFilenameTemplateHelpButton = icon_button(
            "question", translate("SettingsDialog", "Screenshot file name format")
        )
        self.screenshotsFilenameTemplateHelpButton.clicked.connect(
            self.show_screenshot_template_help
        )
        return self.screenshotsFilenameTemplateHelpButton

    def _slot_mpv_output_help(self) -> QPushButton:
        self.mpvOutputHelpButton = icon_button(
            "question", translate("SettingsDialog", "Which video output to pick")
        )
        self.mpvOutputHelpButton.clicked.connect(self.show_mpv_output_help)
        return self.mpvOutputHelpButton

    def _slot_mpv_conf_open(self) -> QPushButton:
        self.mpvConfOpenButton = QPushButton(translate("SettingsDialog", "Open"))
        self.mpvConfOpenButton.setToolTip(
            #: tooltip of the Open button; FILE is where mpv.conf is
            translate(
                "SettingsDialog", "Open mpv.conf, made if there isn't one:\n{FILE}"
            ).format(FILE=conf.conf_path())
        )
        self.mpvConfOpenButton.setAutoDefault(False)
        self.mpvConfOpenButton.clicked.connect(self.open_mpv_conf)
        return self.mpvConfOpenButton

    def _slot_mpv_conf_check(self) -> QPushButton:
        #: button: checks mpv.conf for lines MPV can't use
        self.mpvConfCheckButton = QPushButton(translate("SettingsDialog", "Check"))
        self.mpvConfCheckButton.setToolTip(
            translate("SettingsDialog", "Show the lines that can't be used")
        )
        self.mpvConfCheckButton.setAutoDefault(False)
        self.mpvConfCheckButton.clicked.connect(self.check_mpv_conf)
        return self.mpvConfCheckButton

    def _slot_youtube_test(self) -> QWidget:
        self.streamingTestButton = QPushButton(
            QIcon.fromTheme("checkup"),
            translate("SettingsDialog", "Test a YouTube link"),
        )
        self.streamingTestButton.setToolTip(
            translate(
                "SettingsDialog",
                "Open a YouTube link step by step and show which step fails",
            )
        )
        self.streamingTestButton.clicked.connect(self.run_youtube_checkup)
        return _on_the_right(self.streamingTestButton)

    def _slot_ytdlp_in_use(self) -> YtdlpInUse:
        """Which yt-dlp is in use, with Update Now. Where GridPlayer doesn't
        update it, only which."""

        self.ytdlpInUse = YtdlpInUse()
        self.ytdlpInUse.update_requested.connect(self.update_ytdlp)

        self._ytdlp_update = OffThread(self)
        self._ytdlp_update.done.connect(self.ytdlp_updated)

        return self.ytdlpInUse

    def _slot_ytdlp_bundled(self) -> YtdlpBundled:
        """The way back to the bundled yt-dlp: there only while one is
        downloaded."""

        self.ytdlpBundled = YtdlpBundled()
        self.ytdlpBundled.reset_requested.connect(self.reset_ytdlp)
        self.ytdlpBundled.folder_requested.connect(self.open_ytdlp_folder)

        return self.ytdlpBundled

    def _slot_browser_cookies(self) -> "BrowserCookieCard":
        card = self.cookiesList.browser_card
        card.help_button.clicked.connect(self.show_browser_cookies_help)

        return card

    def _slot_cookies_list(self) -> CookieStoreList:
        return self.cookiesList

    @cached_property
    def cookiesList(self) -> CookieStoreList:
        """The cookie list, made by whichever of its two slots comes first:
        the browser's card above it is its own."""

        cookies_list = CookieStoreList()
        cookies_list.error.connect(self.cookie_import_failed)

        self.cookiesHowToButton = cookies_list.help_button
        self.cookiesHowToButton.clicked.connect(self.show_cookies_howto)

        return cookies_list

    def _slot_network_test(self) -> QWidget:
        self.networkTestButton = QPushButton(
            QIcon.fromTheme("checkup"), translate("SettingsDialog", "Test network")
        )
        self.networkTestButton.setToolTip(
            translate(
                "SettingsDialog",
                "Test these settings on a real link and show which step fails",
            )
        )
        self.networkTestButton.clicked.connect(self.run_network_checkup)
        return _on_the_right(self.networkTestButton)

    def _slot_update_check_now(self) -> QWidget:
        self.updateCheckButton = QPushButton()
        self.updateCheckButton.clicked.connect(self.check_for_updates)
        self._set_checking(False)

        self._update_check = OffThread(self)
        self._update_check.done.connect(self.update_checked)

        return _on_the_right(self.updateCheckButton)

    def ui_connect(self) -> None:
        self.connect_pages()

        self.dataDirOpen.clicked.connect(self.open_data_dir)

        self._cache_size = OffThread(self, mostly_waits=True)
        self._cache_size.done.connect(self.cache_measured)

        self.form_of("cache/mode").values_changed.connect(self.cache_mode_selected)
        self.form_of("player/mpv_conf").values_changed.connect(self.mpv_conf_switched)
        self.form_of("player/video_driver").values_changed.connect(
            self.video_driver_selected
        )

    # settings that lean on each other

    def video_driver_selected(self, *_: object) -> None:
        driver = self.value("player/video_driver")

        notice = driver_notice(Settings().get("player/video_driver"), driver)
        if notice is None:
            self.driverNotice.hide()
        else:
            self.driverNotice.say(notice.title, notice.lines, notice.is_problem)

        # on another page, where a rule of the field can't see the driver
        for key, lib in _LOG_LEVEL_OF_LIB.items():
            self.form_of(key).hold_off(key, lib_of_driver(driver) != lib)

    def mpv_conf_switched(self, *_: object) -> None:
        is_on = bool(self.value("player/mpv_conf"))

        self.mpvConfOpenButton.setVisible(is_on)
        self.mpvConfCheckButton.setVisible(is_on)

    def cache_mode_selected(self, *_: object) -> None:
        # nothing on disk to see, kept in memory
        self.cacheOpen.setEnabled(self.value("cache/mode") == CacheMode.DISK)

    # loading and saving

    def load_settings(self) -> None:
        # a plugin's too
        self._tables = [
            key for key, spec in FIELDS.items() if isinstance(spec, _TABLE_FIELDS)
        ]

        self._as_loaded = Settings().get_all()
        self._as_loaded.update({key: Settings().saved(key) for key in self._tables})
        for form in self.forms.values():
            form.set_values({key: self._as_loaded[key] for key in form.keys()})

        # what the page started with, to tell if it changed them
        self._cookies_as_loaded = cookie_store().jar
        self.cookiesList.set_jar(self._cookies_as_loaded)
        self.cookiesList.set_source(Settings().get("cookies/browser_source"))

        self.cache_mode_selected()
        self.mpv_conf_switched()
        self.video_driver_selected()
        self.update_reset_page()

    def save_settings(self) -> None:
        """Only what was changed here: another player may have saved the rest
        otherwise since."""

        # what the window showed of another player's is this one's too now
        for key in self._tables:
            Settings().take_on(key, self._as_loaded[key])

        for form in self.forms.values():
            for key, change in form.persistence_result().items():
                if isinstance(change, SetValue):
                    if change.value != self._as_loaded[key]:
                        Settings().set(key, change.value)
                elif default_value(key) != self._as_loaded[key]:
                    Settings().reset(key)
                else:
                    Settings().forget_default(key)

        self.save_cookies()

    def save_cookies(self) -> None:
        """Put the jar the page is showing on the disk.

        Left until now on purpose: an import or a removal is staged in
        the widget, so Cancel undoes it the way it undoes anything else
        in this dialog.
        """

        store = cookie_store()
        jar = self.cookiesList.jar

        saved_source = Settings().get("cookies/browser_source")
        source = self.cookiesList.source
        if source != saved_source:
            if source.is_set:
                Settings().set("cookies/browser_source", source)
            else:
                Settings().reset("cookies/browser_source")

        self.cookiesList.keep_reads()

        # Untouched here: what the store got meanwhile stays, the browser
        # read again on start or on a lost login, cookies sites renewed
        if same_cookies(jar, self._cookies_as_loaded):
            return

        # Edited here, and the browser read again meanwhile: its sites as it
        # gave them, the page's edits to the rest kept
        if (
            jar is not None
            and source.is_set
            and source == saved_source
            and not self.cookiesList.took_from_browser
        ):
            stored = of_sites(store.jar, source.sites)

            if not same_cookies(
                stored, of_sites(self._cookies_as_loaded, source.sites)
            ):
                jar = replaced_sites(jar, source.sites, stored)

        if jar is None:
            if not store.is_empty:
                store.clear()
            return

        if not same_cookies(jar, store.jar):
            store.save(jar)

    def is_screenshot_template_valid(self) -> bool:
        template = self.value("screenshots/filename_template")

        unknown = unknown_specifiers(template)

        if not unknown:
            return True

        QCustomMessageBox.warning(
            self,
            translate("SettingsDialog", "Screenshots"),
            #: SPECIFIERS is the %-codes in the screenshot file name that mean nothing,
            #: as "%q"
            translate(
                "SettingsDialog", "Unknown specifiers in the file name: {SPECIFIERS}"
            ).format(SPECIFIERS=", ".join(unknown)),
            #: keep "%%" as it is: it is what is typed in the file name
            info=translate("SettingsDialog", "Write %% for a percent sign."),
        )

        self.show_page_of("screenshots/filename_template")
        self.form_of("screenshots/filename_template").point_to(
            "screenshots/filename_template"
        )

        return False

    def accept(self) -> None:
        if not self.is_screenshot_template_valid():
            return

        self.save_settings()

        super().accept()

    # what the buttons do

    def run_youtube_checkup(self) -> None:
        """Resolve a real link the way playback would, step by step.

        It lives on this page rather than beside the cookies because
        two of its six steps are about cookies and the other four are
        about whether a link resolves at all, which is what this page
        is for. The runtime it can report as missing is set here too.

        Every setting it uses is read off the pages rather than out of
        the store: the point is to try what is on screen, which may be
        a runtime folder just typed, a proxy just changed, or an import
        of cookies nobody has pressed OK on yet.
        """

        # yt-dlp and streamlink are slow to import, and the settings dialog
        # is imported at startup
        from gridplayer.utils.ytdlp.ytdlp_checkup import YouTubeCheckup

        checkup = YouTubeCheckup(
            jar=self.cookiesList.jar,
            are_cookies_enabled=self.value("cookies/enabled"),
            js_runtime_path=self.value("streaming/js_runtime_path"),
            net_opts=self.network_opts_on_page,
        )

        CheckupDialog(self, checkup).exec()

    def run_network_checkup(self) -> None:
        """Try the network settings as the page has them now.

        Read off the widgets rather than out of the store, for the same
        reason the cookies test is: what somebody wants tried is what
        they have just typed, and they have not pressed OK yet.
        """

        # slow to import for the same reason as the YouTube one
        from gridplayer.utils.net.network_checkup import NetworkCheckup

        CheckupDialog(self, NetworkCheckup(self.network_opts_on_page)).exec()

    @property
    def network_opts_on_page(self) -> "NetworkOpts":
        """The Network page as the settings it would be saved as."""

        return opts_for(
            proxy_mode=self.value("network/proxy_mode"),
            proxy_url=self.value("network/proxy_url"),
            user_agent=self.value("network/user_agent"),
            force_ipv4=self.value("network/force_ipv4"),
            timeout=self.value("network/timeout"),
            verify_tls=self.value("network/verify_tls"),
        )

    def check_for_updates(self) -> None:
        """Asked at once, a development build too if the box is ticked now:
        not greyed out with the check off."""

        self._set_checking(True)

        include_dev = self.value("player/update_check") and self.value(
            "player/update_check_dev"
        )

        self._update_check.run("update_check", newer_release, include_dev)

    def update_checked(
        self, _what: str, release: "Release | None", error: Exception | None
    ) -> None:
        self._set_checking(False)

        if error is not None:
            show_check_failed(self, error)
        elif release is not None:
            show_update(self, release)
        else:
            show_up_to_date(self)

    def _set_checking(self, is_checking: bool) -> None:
        self.updateCheckButton.setEnabled(not is_checking)

        if is_checking:
            #: on the Check Now button while it asks
            self.updateCheckButton.setText(translate("SettingsDialog", "Checking..."))
        else:
            self.updateCheckButton.setText(translate("SettingsDialog", "Check Now"))

    def update_ytdlp(self) -> None:
        """Asked at once, for the builds chosen now, OK pressed or not."""

        from gridplayer.utils.ytdlp import ytdlp_update

        self._show_ytdlp(is_updating=True)

        include_nightly = self.value("streaming/ytdlp_channel") == YtdlpChannel.NIGHTLY

        self._ytdlp_update.run(
            "ytdlp_update", partial(ytdlp_update.update, by_hand=True), include_nightly
        )

    def ytdlp_updated(
        self, what: str, result: "Result | None", error: Exception | None
    ) -> None:
        self._show_ytdlp()

        if what == "ytdlp_reset":
            self._ytdlp_reset(error)
        else:
            show_ytdlp_result(self, result, error)

    def reset_ytdlp(self) -> None:
        """Off the interface thread: it waits for another GridPlayer, or
        this one's own update, changing what was downloaded."""

        from gridplayer.utils.ytdlp import ytdlp_update

        # (a moment, as a rule: not "Updating...")
        self.ytdlpInUse.update_button.setEnabled(False)
        self.ytdlpBundled.reset_button.setEnabled(False)

        self._ytdlp_update.run("ytdlp_reset", ytdlp_update.reset_to_bundled)

    def _ytdlp_reset(self, error: Exception | None) -> None:
        from gridplayer.utils.ytdlp import ytdlp_runtime

        if error is not None:
            QCustomMessageBox.warning(
                self,
                "yt-dlp",
                translate("SettingsDialog", "Couldn't reset yt-dlp"),
                info=failure_txt(error),
            )
        elif ytdlp_runtime.imported_from() is not None:
            QCustomMessageBox.information(
                self,
                "yt-dlp",
                translate(
                    "SettingsDialog", "Restart GridPlayer to use the bundled yt-dlp."
                ),
            )

    def open_ytdlp_folder(self) -> None:
        from gridplayer.utils.ytdlp.ytdlp_update import root_dir

        open_folder(root_dir())

    def _show_ytdlp(self, is_updating: bool = False) -> None:
        from gridplayer.utils.ytdlp.ytdlp_update import is_update_possible, which_in_use

        in_use = which_in_use()
        is_possible = is_update_possible()

        self.ytdlpInUse.show_state(in_use, is_updating, is_possible)
        self.ytdlpBundled.show_state(in_use, is_updating)
        self.forms["ytdlp"].show_slot(
            "ytdlp_bundled", is_possible and in_use.has_downloads
        )

    def cookie_import_failed(self, message: str) -> None:
        QCustomMessageBox.critical(self, translate("Dialog", "Error"), message)

    def show_cookies_howto(self) -> None:
        """Explain the export in a box of its own.

        The Cookies page is mostly table, and the table stops being a
        table below about 125px. A procedure long enough to be worth
        reading does not fit in what is left, and translations run
        longer than the English it would have been measured against.
        """

        howto = translate(
            "SettingsDialog - Cookies",
            "<p>Export from a private window, and close it when you are"
            " done:</p>"
            "<ol>"
            "<li>Open a private browsing window and log in to the site.</li>"
            "<li>In the same tab, go to a page that will not keep talking to"
            " the site, such as <tt>/robots.txt</tt>.</li>"
            "<li>Export the site's cookies with a cookies.txt browser"
            " extension.</li>"
            "<li>Close the window <b>without logging out</b>. Logging out kills"
            " the session you just exported.</li>"
            "<li>Import the file here, or paste it.</li>"
            "</ol>"
            "<p>Sites like YouTube rotate cookies on open tabs. Export from"
            " your normal session, keep browsing, and your copy goes stale,"
            " usually within hours. A private window you never reopen has"
            " nothing left to rotate them.</p>"
            '<p><a href="{README}">Full instructions</a> &middot;'
            ' <a href="{FAQ}">yt-dlp FAQ</a></p>',
        ).format(README=COOKIES_README_URL, FAQ=COOKIES_FAQ_URL)

        QCustomMessageBox.information(
            self,
            translate("SettingsDialog - Cookies", "Cookies", "Header"),
            translate("SettingsDialog - Cookies", "How to export cookies"),
            info=howto,
        )

    def show_browser_cookies_help(self) -> None:
        """When the cookies are taken from the browser again, which the
        card has no room to say."""

        how = translate(
            "SettingsDialog - Cookies",
            "<p>GridPlayer keeps its own copy of the cookies of the sites you"
            " picked. It takes them from the browser again:</p>"
            "<ul>"
            "<li>each time GridPlayer starts,</li>"
            "<li>when YouTube stops seeing you as logged in, and then tries the"
            " video once more,</li>"
            "<li>when you press Read now.</li>"
            "</ul>"
            "<p>In between, sites renew their cookies as you watch, if"
            " “Save new cookies from sites” is on.</p>"
            "<p>Logged in or out in the browser? Press Read now. If a read"
            " fails, the cookies from before are kept. Nothing is ever written"
            " to your browser.</p>",
        )

        # Chrome-like browsers' key is in the keychain, which asks on each read
        # unless told to trust GridPlayer
        if env.IS_MACOS:
            #: macOS only: “Always Allow” is a button of macOS's own prompt,
            #: write it as macOS does in your language
            how += translate(
                "SettingsDialog - Cookies",
                "<p>For Chrome and browsers like it, macOS asks to let GridPlayer"
                " use your keychain. Choose “Always Allow”, or it asks at every"
                " read.</p>",
            )

        QCustomMessageBox.information(
            self,
            translate("SettingsDialog - Cookies", "Cookies", "Header"),
            translate("SettingsDialog - Cookies", "Cookies from your browser"),
            info=how,
        )

    def show_mpv_output_help(self) -> None:
        """What each of MPV's outputs does and when to pick it, which a name
        can't say and a tooltip has no room for. One table for Windows, one for
        macOS, which has no Direct, one for Linux, where Direct takes X11."""

        if env.IS_WINDOWS:
            help_text = translate(
                "SettingsDialog",
                "<table cellspacing='0' cellpadding='4'>"
                "<tr><td></td><td><b>Frames go</b></td><td><b>CPU</b></td>"
                "<td><b>VRAM</b></td><td><b>Resizing</b></td></tr>"
                "<tr><td><b>Copy</b></td>"
                "<td>OpenGL &rarr; RAM &rarr; GridPlayer</td>"
                "<td>more</td><td>high</td><td>smooth</td></tr>"
                "<tr><td><b>Shared</b></td>"
                "<td>OpenGL &rarr; GridPlayer</td>"
                "<td>depends on GPU</td><td>high</td><td>smooth</td></tr>"
                "<tr><td><b>Direct</b></td>"
                "<td>Direct3D 11 &rarr; own window</td>"
                "<td>least</td><td>least</td><td>edges flicker</td></tr>"
                "</table>"
                "<p>OpenGL costs more to decode on the GPU: &asymp;150 MB more VRAM"
                " per video on NVIDIA, a CPU copy per frame on AMD and Intel.</p>"
                "<p><b>Use Direct.</b> For smooth resizing: Copy, or Shared where it's"
                " lighter (not on NVIDIA).</p>",
            )
        elif env.IS_MACOS:
            help_text = translate(
                "SettingsDialog",
                "<table cellspacing='0' cellpadding='4'>"
                "<tr><td></td><td><b>Frames go</b></td><td><b>CPU</b></td></tr>"
                "<tr><td><b>Copy</b></td>"
                "<td>OpenGL &rarr; RAM &rarr; GridPlayer</td>"
                "<td>more</td></tr>"
                "<tr><td><b>Shared</b></td>"
                "<td>OpenGL &rarr; GridPlayer</td>"
                "<td>less</td></tr>"
                "</table>"
                "<p><b>Use Shared</b>, or Copy if it misbehaves.</p>",
            )
        else:
            help_text = translate(
                "SettingsDialog",
                "<table cellspacing='0' cellpadding='4'>"
                "<tr><td></td><td><b>Frames go</b></td><td><b>CPU</b></td></tr>"
                "<tr><td><b>Copy</b></td>"
                "<td>OpenGL &rarr; RAM &rarr; GridPlayer</td>"
                "<td>more</td></tr>"
                "<tr><td><b>Shared</b></td>"
                "<td>OpenGL &rarr; GridPlayer</td>"
                "<td>less</td></tr>"
                "<tr><td><b>Direct</b></td>"
                "<td>OpenGL &rarr; own window</td>"
                "<td>less</td></tr>"
                "</table>"
                "<p><b>Use Shared</b>, or Copy if it misbehaves. Direct is about the"
                " same as Shared, and works only with X11.</p>",
            )

        QCustomMessageBox.information(
            self,
            translate("SettingsDialog", "Video output"),
            translate("SettingsDialog", "Which video output to pick"),
            info=help_text,
        )

    def show_screenshot_template_help(self) -> None:
        """The specifiers, in a box of their own.

        Seven of them with what each gives is a table, and a table does not
        go in a tooltip anyone can read or under a field on a page that is
        already full. See gridplayer.utils.video.screenshots for what they do.
        """

        help_text = translate(
            "SettingsDialog",
            "<p>The file name is made from the format, with these replaced:</p>"
            "<table cellspacing='0' cellpadding='3'>"
            "<tr><td><tt>%f</tt></td><td>video name</td></tr>"
            "<tr><td><tt>%F</tt></td><td>video name without extension</td></tr>"
            "<tr><td><tt>%p</tt></td><td>position in the video, 01-02-03</td></tr>"
            "<tr><td><tt>%P</tt></td>"
            "<td>position in the video with milliseconds, 01-02-03.456</td></tr>"
            "<tr><td><tt>%n</tt></td>"
            "<td>number, 0001 and up, the first one not taken yet</td></tr>"
            "<tr><td><tt>%D</tt></td><td>date, 2026-09-24</td></tr>"
            "<tr><td><tt>%T</tt></td>"
            "<td>date and time, 2026-09-24_13-05-09</td></tr>"
            "<tr><td><tt>%tY</tt></td><td>year, 2026</td></tr>"
            "<tr><td><tt>%ty</tt></td><td>year, 26</td></tr>"
            "<tr><td><tt>%tm</tt></td><td>month, 09</td></tr>"
            "<tr><td><tt>%td</tt></td><td>day, 24</td></tr>"
            "<tr><td><tt>%tH</tt></td><td>hour, 13</td></tr>"
            "<tr><td><tt>%tM</tt></td><td>minute, 05</td></tr>"
            "<tr><td><tt>%tS</tt></td><td>second, 09</td></tr>"
            "<tr><td><tt>%%</tt></td><td>a percent sign</td></tr>"
            "</table>"
            "<p>For example:</p>"
            "<table cellspacing='0' cellpadding='3'>"
            "<tr><td><tt>%F_%P</tt></td><td><tt>clip_00-01-02.345.png</tt></td></tr>"
            "<tr><td><tt>%D_%n</tt></td>"
            "<td><tt>2026-09-24_0001.png</tt></td></tr>"
            "<tr><td><tt>%F %T</tt></td>"
            "<td><tt>clip 2026-09-24_13-05-09.png</tt></td></tr>"
            "</table>"
            "<p>Without <tt>%n</tt>, a name that is taken gets a number"
            " in brackets after it. Characters a file name can't have are"
            " replaced with <tt>_</tt>. Leave the format empty to go back to"
            " <tt>%F_%P</tt>.</p>",
        )

        QCustomMessageBox.information(
            self,
            translate("SettingsDialog", "Screenshots"),
            translate("SettingsDialog", "Screenshot file name format"),
            info=help_text,
        )

    # folders and the cache

    def open_cache_dir(self) -> None:
        folder = cache.cache_root()

        # opened before anything was kept there, as an empty folder
        folder.mkdir(parents=True, exist_ok=True)

        open_folder(folder)

    def open_mpv_conf(self) -> None:
        path = conf.conf_path()

        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(conf.TEMPLATE, encoding="utf-8")
        except OSError as e:
            QCustomMessageBox.warning(
                self,
                "mpv.conf",
                translate("SettingsDialog", "Couldn't make mpv.conf"),
                info=html.escape(str(e)),
            )
            return

        # no program for .conf files: the file picked out in its folder
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self._mpv_conf_revealer = FolderRevealer(self)
            self._mpv_conf_revealer.show(path)

    def check_mpv_conf(self) -> None:
        if not conf.conf_path().exists():
            QCustomMessageBox.information(
                self,
                "mpv.conf",
                translate("SettingsDialog", "There's no mpv.conf yet"),
                info=translate("SettingsDialog", "Click Open to make one."),
            )
            return

        is_direct = session_video_driver(
            Settings().get("player/video_driver")
        ) == VideoDriver.MPV_HW and is_mpv_window_output(
            Settings().get("player/mpv_output")
        )

        try:
            checked = conf.check_conf(load_mpv(), is_direct)
        except OSError:
            checked = None

        if checked is None:
            QCustomMessageBox.warning(
                self,
                "mpv.conf",
                translate("SettingsDialog", "Couldn't start MPV to check it"),
            )
            return

        taken, skipped = checked

        if not skipped:
            QCustomMessageBox.information(
                self,
                "mpv.conf",
                #: COUNT is how many options mpv.conf has
                translate("SettingsDialog", "All options can be used: {COUNT}").format(
                    COUNT=taken
                ),
            )
            return

        reasons = {
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.NOT_AN_OPTION: translate("SettingsDialog", "not an option"),
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.UNKNOWN: translate("SettingsDialog", "not an mpv option"),
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.BAD_VALUE: translate(
                "SettingsDialog", "mpv won't take this value"
            ),
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.APP_OWN: translate(
                "SettingsDialog", "GridPlayer sets this itself"
            ),
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.DIRECT_ONLY: translate(
                "SettingsDialog", "only with Direct video output"
            ),
            #: why a line of mpv.conf is not used, in brackets after the line
            conf.Skip.PROFILE: translate("SettingsDialog", "profiles aren't used"),
        }
        #: a line of mpv.conf that is not used: its number, its text, and why
        line_text = translate("SettingsDialog", "Line {LINE}: {TEXT} ({REASON})")
        lines = "<br>".join(
            line_text.format(
                LINE=line.number,
                TEXT=f"<code>{html.escape(line.text)}</code>",
                REASON=reasons[line.why],
            )
            for line in skipped
        )

        QCustomMessageBox.information(
            self,
            "mpv.conf",
            translate(
                "SettingsDialog", "Options used: {TAKEN}. Lines skipped: {SKIPPED}."
            ).format(TAKEN=taken, SKIPPED=len(skipped)),
            info=lines,
        )

    def open_data_dir(self) -> None:
        """The folder rather than the log file that used to be opened.

        The log is in there and named for what it is, so nothing is lost
        by stopping one short of it, and the folder is now somewhere a
        person is sent for reasons of their own: it is where a
        JavaScript runtime goes on the packages that cannot see one
        installed anywhere else. See gridplayer.utils.ytdlp.js_runtime.
        """

        open_folder(get_app_data_dir())

    def measure_cache(self, first: Callable[[], object] | None = None) -> None:
        """What the cache comes to, put beside Clear once it is known.

        On a thread of its own, after whatever is to be done first: a
        large cache is a lot of files to look over, or to delete.
        """

        def work() -> int:
            if first is not None:
                first()

            return cache.kept_bytes()

        self._cache_size.run("cache_size", work)

    def cache_measured(
        self, _what: str, size: int | None, error: Exception | None
    ) -> None:
        if error is not None:
            _log.error("Could not measure the cache", exc_info=error)
            return

        self.show_cache_size(there(size, "Nothing was measured"))

    def clear_cache(self) -> None:
        """Cleared at once rather than on OK: nothing is lost but what
        would be downloaded again."""

        self.cacheClear.setEnabled(False)
        #: in place of the cache's size while it is emptied
        self.cacheSize.setText(translate("SettingsDialog", "Clearing..."))

        self.measure_cache(first=cache.clear)

    def show_cache_size(self, size: int) -> None:
        self.cacheClear.setEnabled(size > 0)

        if size == 0:
            #: the cache's size when it is empty
            self.cacheSize.setText(translate("SettingsDialog", "Nothing"))
            return

        megabytes = QLocale().toString(max(size / cache.MB, 0.1), "f", 1)

        self.cacheSize.setText(
            translate("SettingsDialog", "{SIZE} MB").format(SIZE=megabytes)
        )
