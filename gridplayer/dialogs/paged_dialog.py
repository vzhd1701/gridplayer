"""A dialog of pages picked from an index on its left: the Settings dialog
and the Playlist window; with a search over the index, in the first."""

from collections.abc import Callable
from typing import Any, cast

from PyQt6.QtCore import QEvent, QObject, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QKeyEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QStyle,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params.settings_fields.kinds import Page
from gridplayer.params.theme import THIN_SCROLL_BARS, set_html_with_links, set_secondary
from gridplayer.utils.qt import bold, translate
from gridplayer.utils.text_search import Query
from gridplayer.utils.there import there
from gridplayer.widgets.messagebox import QCustomMessageBox
from gridplayer.widgets.section_links import SectionLinks
from gridplayer.widgets.settings_controls import NOTE_ICON_PX, Icon
from gridplayer.widgets.settings_current_page_stack import CurrentPageStackedWidget
from gridplayer.widgets.settings_form import Found, SettingsForm
from gridplayer.widgets.settings_index import SettingsIndex
from gridplayer.widgets.settings_page_scroll_area import PageScrollArea

# where each entry in the section index keeps the page it opens
SECTION_PAGE_ROLE = Qt.ItemDataRole.UserRole

# a page with this many sections or more has links to them under its title
SECTION_LINKS_MIN = 5

PAGE_TITLE_PX = 16
SCROLL_BAR_GAP = 8
# under the last card, for the end of the page to look like an end
PAGE_END_GAP = 12
# the size the index shows the page's icon at, so it is as sharp here
PAGE_TITLE_ICON_PX = 24
# on the button in a plugin's row that opens its settings
OPENER_ICON_PX = 18

# between the search box and the index under it
SEARCH_SPACING = 6
# how long typing rests before the pages are searched
SEARCH_DELAY_MS = 150


class PageNote(QWidget):
    """Something said at the top of a page, after an icon.

    Not a tooltip on any one row, because what it says is true of the
    whole page. At the top rather than the bottom because the page is
    longer than it is tall and the bottom of it is behind a scroll.
    """

    def __init__(self, text: str) -> None:
        super().__init__()

        self._label = QLabel(text)
        self._label.setWordWrap(True)
        self._label.setOpenExternalLinks(True)
        set_secondary(self._label)

        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        line.addWidget(Icon("information", NOTE_ICON_PX), 0, Qt.AlignmentFlag.AlignTop)
        line.addWidget(self._label, 1)

    def text(self) -> str:
        return self._label.text()

    def setText(self, text: str) -> None:
        self._label.setText(text)


class NoticeBubble(QFrame):
    """Something said about the settings above it, in a box of the colours of a
    field: a title in bold, and lines with links in them. Hidden when there's
    nothing to say."""

    def __init__(self) -> None:
        super().__init__()

        self.setObjectName("noticeBubble")
        self.setStyleSheet(
            "#noticeBubble { background: palette(base);"
            " border: 1px solid palette(mid); border-radius: 4px }"
        )

        self._icon = Icon("information", NOTE_ICON_PX)

        self.title = QLabel()
        self.title.setWordWrap(True)
        bold(self.title)

        self.lines = QLabel()
        self.lines.setWordWrap(True)
        self.lines.setOpenExternalLinks(True)
        set_secondary(self.lines)

        words = QVBoxLayout()
        words.setSpacing(4)
        words.addWidget(self.title)
        words.addWidget(self.lines)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(8)
        layout.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(words, 1)

        self.hide()

    def say(self, title: str, lines: tuple[str, ...], is_warning: bool) -> None:
        self._icon.set_icon("warning" if is_warning else "information")
        self.title.setText(title)
        set_html_with_links(self.lines, "<br>".join(lines))
        self.show()


def with_note(form: SettingsForm, text: str) -> tuple[QWidget, PageNote]:
    """A page with something said at the top of it, and what says it."""

    page = QWidget()

    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(16)

    note = PageNote(text)
    layout.addWidget(note)
    layout.addWidget(form)

    return page, note


class _PageTitle(QWidget):
    """The page's icon and title, and the page's Reset at the right of it
    while that page is shown. For one opened from a row of another page, the
    way back to that one first."""

    back = pyqtSignal()

    def __init__(self, page: Page, outer: Page | None = None) -> None:
        super().__init__()

        self.text = page.title

        title = QLabel(page.title)
        font = title.font()
        font.setPixelSize(PAGE_TITLE_PX)
        font.setBold(True)
        title.setFont(font)

        self._line = QHBoxLayout(self)
        self._line.setContentsMargins(2, 0, 0, 0)
        self._line.setSpacing(8)
        if outer is not None:
            self._add_back(outer.title, font)
        if page.icon is not None:
            self._line.addWidget(Icon(page.icon, PAGE_TITLE_ICON_PX))
        self._line.addWidget(title, 1)

    def _add_back(self, title: str, font: QFont) -> None:
        font = QFont(font)
        font.setBold(False)

        back = _TextToolButton("chevron-left", title, self)
        back.setObjectName("page_back")
        back.setFont(font)
        back.clicked.connect(self.back)
        self._line.addWidget(back)

        between = QLabel("/")
        between.setFont(font)
        set_secondary(between)
        self._line.addWidget(between)

    def take(self, button: QToolButton) -> None:
        self._line.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)


class _TextToolButton(QToolButton):
    """An icon and words, as wide as they are.

    Qt makes a tool button room for a space either side of its words and a
    little more, and draws them from the left: what was left over was all
    on the right, where the words seemed to stop short."""

    def __init__(self, icon: str, text: str, parent: QWidget) -> None:
        super().__init__(parent)

        self.setIcon(QIcon.fromTheme(icon))
        self.setText(text)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setAutoRaise(True)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        frame = self.style().pixelMetric(
            QStyle.PixelMetric.PM_DefaultFrameWidth, None, self
        )
        words = self.fontMetrics().horizontalAdvance(self.text())
        # Qt draws the icon with 2 px either side of it, and the words
        # right after: as much after them, and the frame
        pad = 2
        hint.setWidth(2 * frame + pad + self.iconSize().width() + pad + words + pad)
        return hint

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()


class PagedDialog(QDialog):
    """The index, the page picked in it under its title, and the Reset of
    the page shown. A page is a SettingsForm, or anything else, made the
    first time it is shown."""

    def __init__(self, parent: QWidget | None) -> None:
        super().__init__(parent)

        # the theme's thin scroll bars
        self.setProperty(THIN_SCROLL_BARS, True)
        self.setSizeGripEnabled(True)
        self.setModal(True)

        self.buttonBox = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttonBox.accepted.connect(self.accept)
        self.buttonBox.rejected.connect(self.reject)

        # every page by its id, as it sits in the stack, and the form on it
        self.pages: dict[str, QWidget] = {}
        self.forms: dict[str, SettingsForm] = {}
        # what is said at the top of a page, by its id
        self.notes: dict[str, PageNote] = {}
        # the title over each page, by the page
        self._titles: dict[QWidget, _PageTitle] = {}
        # the page each setting is on, by id
        self._page_id_of: dict[str, str] = {}
        self._index_items: dict[str, QListWidgetItem] = {}
        # the page each one out of the index is opened from, and the setting
        # whose row has the button, by their ids
        self._opened_from: dict[str, tuple[str, str]] = {}
        self._form_on: dict[QWidget, SettingsForm] = {}
        # the links to the sections of a long page, by its id
        self.section_links: dict[str, SectionLinks] = {}
        # what makes a page that isn't made yet, by the page
        self._to_make: dict[QWidget, Callable[[], None]] = {}

        # the search box, in a dialog that has one, and what is searched
        # for, while something is
        self.search_box: QLineEdit | None = None
        self._query: Query | None = None
        self._found_on: dict[str, list[Found]] = {}

    # building

    def build_index(self, *, search: bool = False) -> QHBoxLayout:
        """The index and the pages beside it, and the Reset of the pages;
        a search box over the index, if asked for."""

        self.section_index = SettingsIndex()

        self.section_page = CurrentPageStackedWidget(min_width=500)

        index = QVBoxLayout()
        index.setSpacing(SEARCH_SPACING)
        if search:
            index.addWidget(self._build_search())
        index.addWidget(self.section_index, 1)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addLayout(index)
        body.addWidget(self.section_page)

        # in the title of the page shown, see switch_page; shown, as the
        # reset beside a field, only while there is something to reset
        self.resetPage = _TextToolButton(
            "reset", translate("SettingsDialog", "Reset"), self
        )
        self.resetPage.setToolTip(self.reset_tooltip())
        self.resetPage.hide()

        return body

    def _build_search(self) -> QLineEdit:
        self.search_box = QLineEdit()
        self.search_box.setObjectName("settings_search")
        self.search_box.setPlaceholderText(translate("SettingsDialog", "Search"))
        self.search_box.setClearButtonEnabled(True)
        self.search_box.addAction(
            QIcon.fromTheme("zoom"), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search_box.setFixedWidth(self.section_index.width())
        self.search_box.installEventFilter(self)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_DELAY_MS)
        self._search_timer.timeout.connect(self.search_now)
        self.search_box.textChanged.connect(self._search_timer.start)

        find = QShortcut(QKeySequence.StandardKey.Find, self)
        find.activated.connect(self.focus_search)

        # where the rows would be, when nothing is found
        self._nothing_found = QLabel()
        self._nothing_found.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        )
        self._nothing_found.setContentsMargins(0, 80, 0, 0)
        self._nothing_found.setWordWrap(True)
        set_secondary(self._nothing_found)
        self.section_page.addWidget(self._nothing_found)

        return self.search_box

    def add_heading(self, title: str) -> None:
        self.section_index.add_heading(title)

    def add_form_page(
        self,
        page: Page,
        form: SettingsForm,
        note: str | None = None,
        *,
        opened_from: tuple[Page, str] | None = None,
    ) -> QWidget:
        """A page of settings; the note, if given, in place of the page's.
        One opened from another is left out of the index: that page, made
        before, gets a button for it in the row of the setting given, if
        there is anything to set on it."""

        outer = None
        if opened_from is not None:
            outer, key = opened_from
            self._opened_from[page.id] = (outer.id, key)
            if form.keys():
                self._add_opener(page, outer, key)

        self.forms[page.id] = form
        for key in form.keys():
            self._page_id_of[key] = page.id

        note = page.note if note is None else note

        content = form
        if note is not None:
            content, self.notes[page.id] = with_note(form, note)

        widget, layout = self._add_page(page, outer)

        if page.scroll:
            # clear of the scroll bar, and room under the end
            there(content.layout(), "The page has no layout").setContentsMargins(
                0, 0, SCROLL_BAR_GAP, PAGE_END_GAP
            )
            scroll = PageScrollArea()
            layout.addWidget(scroll, 1)
            scroll.setWidget(content)

            if len(form.sections()) >= SECTION_LINKS_MIN:
                self.section_links[page.id] = SectionLinks(scroll, form.sections())
                layout.insertWidget(1, self.section_links[page.id])
        else:
            layout.addWidget(content, 1)

        self._form_on[widget] = form

        return widget

    def add_later_page(self, page: Page, make: Callable[[], QWidget]) -> QWidget:
        """A page made only once it is shown: one that is slow to make, or
        that starts work of its own."""

        widget, layout = self._add_page(page)

        self._to_make[widget] = lambda: layout.addWidget(make(), 1)

        return widget

    def _add_page(
        self, page: Page, outer: Page | None = None
    ) -> tuple[QWidget, QVBoxLayout]:
        # the title over what scrolls, so it stays in view
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        title = _PageTitle(page, outer)
        layout.addWidget(title)
        self.section_page.addWidget(widget)

        widget.setObjectName(f"page_{page.id}")

        self.pages[page.id] = widget
        self._titles[widget] = title

        if outer is not None:
            title.back.connect(lambda: self.show_page(outer.id))
            return widget, layout

        item = self.section_index.add_page(page.title, page.icon)
        item.setData(SECTION_PAGE_ROLE, widget)
        self._index_items[page.id] = item

        return widget, layout

    def _add_opener(self, page: Page, outer: Page, key: str) -> None:
        opener = QToolButton()
        opener.setObjectName(f"open_{page.id}")
        opener.setIcon(QIcon.fromTheme("settings"))
        opener.setIconSize(QSize(OPENER_ICON_PX, OPENER_ICON_PX))
        opener.setAutoRaise(True)
        #: what the button with a gear in a plugin's row opens; NAME is the plugin
        name = translate("SettingsDialog", "{NAME} settings").format(NAME=page.title)
        opener.setToolTip(name)
        opener.setAccessibleName(name)
        opener.clicked.connect(lambda: self.show_page(page.id))
        self.forms[outer.id].put_before_field(key, opener)

    def connect_pages(self) -> None:
        self.section_index.currentItemChanged.connect(self.switch_page)
        self.section_index.picked_again.connect(self.back_to_outer)
        self.section_index.itemSelectionChanged.connect(self.keep_index_selection)

        self.resetPage.clicked.connect(self.ask_reset_page)

        for form in self.forms.values():
            form.values_changed.connect(self.update_reset_page)

    def fit_to_screen(self) -> None:
        """As small as the pages let it be, but taller: the hints are only
        what every page needs, and the long ones show more than a few rows
        at a time."""

        self.adjustSize()
        screen = there(self.screen(), "There is no screen")
        room = screen.availableGeometry().height() * 2 // 3
        self.resize(self.width(), max(self.height(), room))

    def fit_to_index(self) -> None:
        """As tall as the index, every entry in sight, and no taller: a long
        page scrolls."""

        self.adjustSize()

    # the settings, wherever they are

    def form_of(self, key: str) -> SettingsForm:
        return self.forms[self._page_id_of[key]]

    def widget(self, key: str) -> QWidget:
        """What a setting is edited with."""

        return self.form_of(key).widget(key)

    def value(self, key: str) -> Any:
        """A setting as the page has it now, saved or not."""

        return self.form_of(key).value(key)

    # pages

    @property
    def section_items(self) -> list[QListWidgetItem]:
        """The entries that open a page, leaving out the group headings."""

        return self.section_index.page_items()

    def keep_index_selection(self) -> None:
        if not self.section_index.selectedItems():
            self.section_index.setCurrentItem(self.section_index.currentItem())

    def switch_page(
        self,
        section_item: QListWidgetItem | None,
        _previous: QListWidgetItem | None = None,
    ) -> None:
        if section_item is None:
            self.section_index.setCurrentItem(self.section_items[0])
            return

        page = section_item.data(SECTION_PAGE_ROLE)

        if page is None:
            return

        inner_id = self._inner_to_show(page)
        self._open(page if inner_id is None else self.pages[inner_id])

    def _inner_to_show(self, page: QWidget) -> str | None:
        """The page opened from a row of this one to show in its place: the
        one shown already, or, searching, the only one with anything found."""

        inner_ids = [
            page_id
            for page_id, (outer_id, _key) in self._opened_from.items()
            if self.pages[outer_id] is page
            and (self._query is None or self._found_on.get(page_id))
        ]
        for page_id in inner_ids:
            if self.pages[page_id] is self.section_page.currentWidget():
                return page_id

        if self._query is None or len(inner_ids) != 1:
            return None

        outer_id, _key = self._opened_from[inner_ids[0]]
        is_all_inside = all(f.count == f.inside for f in self._found_on[outer_id])
        return inner_ids[0] if is_all_inside else None

    def back_to_outer(self, section_item: QListWidgetItem) -> None:
        """The page open picked in the index again: it, if one opened from it
        is shown."""

        self._open(section_item.data(SECTION_PAGE_ROLE))

    def _open(self, page: QWidget) -> None:
        make = self._to_make.pop(page, None)
        if make is not None:
            make()

        self.section_page.setCurrentWidget(page)
        if page in self._form_on:
            self._form_on[page].back_from_search()
        self._titles[page].take(self.resetPage)
        self.update_reset_page()

    def show_page(self, page_id: str) -> None:
        in_index, _key = self._opened_from.get(page_id, (page_id, ""))
        self.section_index.setCurrentItem(self._index_items[in_index])

        page = self.pages[page_id]
        if self.section_page.currentWidget() is not page:
            self._open(page)

    def show_page_of(self, key: str) -> None:
        # out of a search, which could leave its row out
        self.end_search()
        self.show_page(self._page_id_of[key])

    @property
    def current_form(self) -> SettingsForm | None:
        return self._form_on.get(self.section_page.currentWidget())

    def update_reset_page(self, *_: object) -> None:
        # not while searching: it would reset rows out of sight
        form = self.current_form
        self.resetPage.setVisible(
            self._query is None
            and form is not None
            and form.can_reset()
            and form.has_modified()
        )

    # searching

    @property
    def _searched_in(self) -> QLineEdit:
        return there(self.search_box, "The window has no search box")

    def focus_search(self) -> None:
        box = self._searched_in
        box.setFocus(Qt.FocusReason.ShortcutFocusReason)
        box.selectAll()

    def search(self, text: str) -> None:
        """The pages searched for the text at once, as if typed."""

        self._searched_in.setText(text)
        self.search_now()

    def end_search(self) -> None:
        if self.search_box is not None and self.search_box.text():
            self.search_box.clear()
            self.search_now()

    def _search_waiting(self) -> None:
        """What is typed searched now, if it isn't yet."""

        if self._search_timer.isActive():
            self.search_now()

    def search_now(self) -> None:
        self._search_timer.stop()

        query = Query(self._searched_in.text())
        if not query:
            self.show_search(None)
            return

        found = {
            page_id: form.find_rows(query, self._title_of(page_id))
            for page_id, form in self.forms.items()
        }

        # a tooltip says more than a name, and finds more: only when no
        # name has the words, whatever a list finds in itself
        if any(
            not f.by_tooltip and not f.by_content
            for page in found.values()
            for f in page
        ):
            found = {
                page_id: [f for f in page if not f.by_tooltip]
                for page_id, page in found.items()
            }

        for inner_id, (outer_id, key) in self._opened_from.items():
            count = sum(f.count for f in found[inner_id])
            if count:
                outer = self.forms[outer_id]
                found[outer_id] = outer.with_inside(found[outer_id], key, count)

        self.show_search(query, found)

    def _title_of(self, page_id: str) -> str:
        return self._titles[self.pages[page_id]].text

    def show_search(
        self, query: Query | None, found: dict[str, list[Found]] | None = None
    ) -> None:
        """Only what was found, on every page, and how much on each; or
        everything back, with no query."""

        if query is None and self._query is None:
            return

        self._query = query
        self._found_on = found = found or {}

        for page_id, form in self.forms.items():
            # the page as it is, only while it is all there: first, for the
            # form to scroll in the room they leave it
            if page_id in self.section_links:
                self.section_links[page_id].setVisible(query is None)
            if page_id in self.notes:
                self.notes[page_id].setVisible(query is None)

            page_found = found.get(page_id, [])
            form.show_found(query, page_found)

            if page_id not in self._index_items:
                continue
            count = None if query is None else sum(f.count for f in page_found)
            self.section_index.set_found(self._index_items[page_id], count)

        if query is None:
            self.switch_page(self.section_index.currentItem())
        else:
            self._show_found_page(query)

    def _show_found_page(self, query: Query) -> None:
        # the page open, if anything was found on it; or the first with a
        # setting found, rather than one with only a list that found its own
        current = self.section_index.currentItem()
        if current is not None and self.section_index.can_pick(current):
            self.switch_page(current)
            return

        def has_settings(page_id: str) -> bool:
            return any(not f.by_content for f in self._found_on[page_id])

        page_ids = [i for i in self._index_items if self._found_on.get(i)]
        page_ids.sort(key=lambda page_id: not has_settings(page_id))
        if page_ids:
            self.section_index.setCurrentItem(self._index_items[page_ids[0]])
            return

        self._nothing_found.setText(
            #: the Settings search found nothing; TEXT is what was typed
            translate("SettingsDialog", 'Nothing found for "{TEXT}".').format(
                TEXT=query.text
            )
        )
        self.section_page.setCurrentWidget(self._nothing_found)
        self.update_reset_page()

    def _focus_found(self) -> None:
        """The first setting found on the page open, for Enter in the box."""

        form = self.current_form
        if form is None:
            return

        key = form.found_key()
        if key is not None:
            form.point_to(key)

    def eventFilter(self, obj: QObject | None, event: QEvent) -> bool:
        if obj is self.search_box and event.type() == QEvent.Type.KeyPress:
            key = cast("QKeyEvent", event).key()
            # Esc empties the box first, and closes the dialog only then
            if key == Qt.Key.Key_Escape and self._searched_in.text():
                self.end_search()
                return True
            # not OK, as Enter is anywhere else in the dialog
            if key in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
                self._search_waiting()
                self._focus_found()
                return True
            if key == Qt.Key.Key_Down:
                self._search_waiting()
                self.section_index.setFocus(Qt.FocusReason.TabFocusReason)
                return True

        return super().eventFilter(obj, event)

    def reset_tooltip(self) -> str:
        return translate(
            "SettingsDialog", "Put the settings on this page back to default"
        )

    def reset_info(self) -> str:
        return translate(
            "SettingsDialog",
            "They go back to their defaults. Nothing is saved until you press OK.",
        )

    def ask_reset_page(self) -> None:
        is_reset = QCustomMessageBox.confirm(
            self,
            translate("SettingsDialog", "Reset page"),
            translate("SettingsDialog", "Reset all settings on this page?"),
            translate("SettingsDialog", "Reset"),
            info=self.reset_info(),
            is_destructive=True,
        )
        if is_reset:
            self.reset_page()

    def reset_page(self) -> None:
        """The page back to what a reset goes back to, until Cancel."""

        form = self.current_form
        if form is not None:
            form.reset_all()
