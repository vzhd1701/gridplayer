import pytest
from PyQt6.QtCore import QEvent, QObject, QPoint, QSize, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLayout, QToolButton

from gridplayer.dialogs.paged_dialog import SECTION_PAGE_ROLE
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.main.init_resources import init_resources
from gridplayer.params.settings_pages import PAGES as SETTINGS_PAGES
from gridplayer.params.theme import (
    SCROLL_HANDLE_INSET,
    SCROLL_HANDLE_WIDTH,
    apply_theme,
)
from gridplayer.utils.theme.theme_colors import current_colors
from gridplayer.widgets.settings_current_page_stack import _scrolls
from gridplayer.widgets.settings_form import _FormRow
from gridplayer.widgets.settings_index import FOUND_ROLE
from gridplayer.widgets.settings_page_scroll_area import PageScrollArea

# the index as it is meant to read, group heading by group heading
SECTIONS = (
    ("General", ("Player", "Shortcuts", "Language", "Plugins")),
    ("Defaults", ("Playlist", "New Videos")),
    ("Streaming", ("Link Resolution", "yt-dlp", "Cookies", "Network")),
    ("Advanced", ("Video Decoder", "Logging")),
)

# which page each entry has to open, named independently of the binding
# so that a mis-ordered list of pages cannot agree with itself
PAGES = {
    "Player": "page_player",
    "Shortcuts": "page_shortcuts",
    "Language": "page_language",
    "Plugins": "page_plugins",
    "Playlist": "page_playlist",
    "New Videos": "page_video",
    "Link Resolution": "page_resolution",
    "yt-dlp": "page_ytdlp",
    "Cookies": "page_cookies",
    "Network": "page_network",
    "Video Decoder": "page_decoder",
    "Logging": "page_logging",
}


@pytest.fixture
def dialog():
    dialog = SettingsDialog(None)

    yield dialog

    # the app always gives this dialog a parent to own it; one made here has
    # nothing to, so it has to be taken down on the spot rather than left for
    # the garbage collector to drop in the middle of some later test
    dialog.close()
    dialog.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _rows(dialog):
    index = dialog.section_index

    return [index.item(row) for row in range(index.count())]


def _is_heading(item):
    return not (item.flags() & Qt.ItemFlag.ItemIsSelectable)


def _as_groups(dialog):
    groups = []

    for item in _rows(dialog):
        if _is_heading(item):
            groups.append((item.text(), []))
        else:
            groups[-1][1].append(item.text())

    return tuple((heading, tuple(entries)) for heading, entries in groups)


class TestHowTheIndexReads:
    def test_it_is_grouped_the_way_it_is_meant_to_be(self, dialog):
        # the headings in capitals, as headings over the entries
        assert _as_groups(dialog) == tuple(
            (heading.upper(), entries) for heading, entries in SECTIONS
        )

    def test_a_group_heading_cannot_be_picked(self, dialog):
        headings = [item.text() for item in _rows(dialog) if _is_heading(item)]

        assert headings == [heading.upper() for heading, _ in SECTIONS]

    def test_the_first_entry_is_not_a_heading(self, dialog):
        """Opening on a heading would leave the dialog showing nothing."""

        assert not _is_heading(dialog.section_items[0])


class TestEverySectionOpensItsPage:
    def test_each_one_opens_the_page_it_is_named_after(self, dialog):
        opened = {}

        for item in dialog.section_items:
            dialog.section_index.setCurrentItem(item)
            opened[item.text()] = dialog.section_page.currentWidget().objectName()

        assert opened == PAGES

    def test_none_of_them_is_bound_to_nothing(self, dialog):
        unbound = [
            item.text()
            for item in dialog.section_items
            if item.data(SECTION_PAGE_ROLE) is None
        ]

        assert unbound == []

    def test_no_page_is_left_with_no_way_in(self, dialog):
        stack = dialog.section_page
        pages = {stack.widget(i) for i in range(stack.count())}
        reachable = {item.data(SECTION_PAGE_ROLE) for item in dialog.section_items}
        # opened from a row of another page
        for page_id, (outer_id, _key) in dialog._opened_from.items():
            assert dialog.pages[outer_id] in reachable
            reachable.add(dialog.pages[page_id])
        # what a search shows when it finds nothing
        reachable.add(dialog._nothing_found)

        assert not [page.objectName() for page in pages - reachable]

    def test_it_opens_on_the_first_section(self, dialog):
        dialog.switch_page(None)

        assert dialog.section_index.currentItem() is dialog.section_items[0]
        assert dialog.section_page.currentWidget() is dialog.pages["player"]

    def test_the_player_page_scrolls_rather_than_make_the_dialog_taller(self, dialog):
        page = dialog.pages["player"]
        scroll = page.findChild(PageScrollArea)
        wanted = page.sizeHint().height() - scroll.sizeHint().height()
        wanted += scroll.widget().sizeHint().height()
        # the tallest of the pages that don't scroll, a list or a table
        tallest = max(
            p.minimumSizeHint().height()
            for p in dialog.pages.values()
            if not _scrolls(p)
        )

        assert scroll is not None
        assert dialog.section_page.sizeHint().height() == tallest < wanted


def _shown(dialog):
    return dialog.section_page.currentWidget().objectName()


class TestAPluginsSettings:
    """On a page of their own, opened from the plugin's row."""

    @pytest.fixture
    def opened(self, dialog):
        dialog.show_page("plugins")
        opener = dialog.findChild(QToolButton, "open_sponsorblock")
        assert opener.toolTip() == "SponsorBlock settings"
        opener.click()
        return dialog

    def test_its_button_opens_them(self, opened):
        assert _shown(opened) == "page_sponsorblock"
        # still in Plugins
        assert opened.section_index.currentItem().text() == "Plugins"

    def test_the_way_back(self, opened):
        page = opened.pages["sponsorblock"]
        page.findChild(QToolButton, "page_back").click()

        assert _shown(opened) == "page_plugins"

    def test_the_index_goes_back_too(self, opened):
        opened.show()
        QApplication.processEvents()
        index = opened.section_index
        at = index.visualItemRect(index.currentItem()).center()

        QTest.mouseClick(index.viewport(), Qt.MouseButton.LeftButton, pos=at)

        assert _shown(opened) == "page_plugins"

    def test_another_page_and_back_is_the_list(self, opened):
        opened.show_page("player")
        opened.show_page("plugins")

        assert _shown(opened) == "page_plugins"

    def test_one_of_them_can_be_gone_to(self, dialog):
        dialog.show_page_of("sponsorblock/filler")

        assert _shown(dialog) == "page_sponsorblock"
        assert dialog.section_index.currentItem().text() == "Plugins"

    def test_a_search_opens_them_when_all_is_there(self, dialog):
        dialog.search("filler tangent")

        assert _shown(dialog) == "page_sponsorblock"
        assert dialog.section_index.currentItem().data(FOUND_ROLE) == 1

    def test_a_search_finds_their_row_saying_how_many_are_there(self, dialog):
        dialog.search("sponsorblock")

        assert _shown(dialog) == "page_plugins"
        row = dialog.form_of("plugins/sponsorblock")._rows["plugins/sponsorblock"]
        count = len(dialog.forms["sponsorblock"].keys())
        assert row.hint.text() == f"Found in its settings: {count}"
        assert dialog.section_index.currentItem().data(FOUND_ROLE) == count + 1

    def test_the_page_open_stays_through_a_search(self, opened):
        opened.search("sponsorblock")
        assert _shown(opened) == "page_sponsorblock"

        opened.search("")
        assert _shown(opened) == "page_sponsorblock"

    def test_a_search_elsewhere_leaves_them(self, opened):
        opened.search("log file")

        assert _shown(opened) == "page_logging"


class TestKeepingTheTwoSidesInStep:
    def test_the_index_is_made_from_the_pages(self, dialog):
        """An entry and the page it opens are one thing in settings_pages,
        so neither can be added without the other."""

        titles = [page.title for group in SETTINGS_PAGES for page in group.pages]

        assert [item.text() for item in dialog.section_items] == titles

    def test_headings_are_not_counted_as_sections(self, dialog):
        entries = sum(len(entries) for _, entries in SECTIONS)

        assert len(dialog.section_items) == entries


@pytest.fixture
def themed():
    """The app as the theme leaves it, put back after."""

    app = QApplication.instance()
    style_sheet, palette = app.styleSheet(), app.palette()

    apply_theme(app)

    yield

    app.setStyleSheet(style_sheet)
    app.setPalette(palette)


def _darkest(widget, rect):
    image = widget.grab(rect).toImage()

    return min(
        image.pixelColor(x, y).lightness()
        for x in range(image.width())
        for y in range(image.height())
    )


@pytest.mark.usefixtures("themed")
def test_headings_are_drawn_as_text_not_greyed_out(dialog):
    """They can't be picked, so they are disabled items, which the theme
    draws in the secondary text colour rather than as something switched
    off."""

    # with no font of its own, offscreen Windows draws no text at all, and
    # whether one is there yet depends on which tests ran before
    init_resources()

    index = dialog.section_index
    dialog.show()
    QApplication.processEvents()

    text = QColor(current_colors()["text_secondary"]).lightness()
    greyed = QColor(current_colors()["text_disabled"]).lightness()

    heading = _darkest(index.viewport(), index.visualItemRect(_rows(dialog)[0]))

    assert abs(heading - text) < abs(heading - greyed)


@pytest.fixture(params=[None, 14], ids=["default font", "larger font"])
def font_size(request):
    app = QApplication.instance()
    font = app.font()

    if request.param is not None:
        larger = app.font()
        larger.setPointSize(request.param)
        app.setFont(larger)

    yield request.param

    app.setFont(font)


@pytest.mark.usefixtures("font_size")
def test_no_page_is_cut_off_at_the_narrowest(dialog):
    """Nothing scrolls sideways, so a page wider than the room it is given
    loses its right end: the dialog can't be made narrower than that."""

    dialog.show()
    dialog.resize(dialog.minimumSize())
    QApplication.processEvents()

    for page_id, page in dialog.pages.items():
        dialog.show_page(page_id)
        QApplication.processEvents()

        if isinstance(page, PageScrollArea):
            content, room = page.widget(), page.viewport().width()
        else:
            content, room = page, page.width()

        assert content.minimumSizeHint().width() <= room, page_id


def test_a_sub_option_starts_on_the_same_edge_as_the_rest(dialog):
    """No step in: it goes right under the row it belongs to instead."""

    dialog.show()
    dialog.show_page_of("misc/mouse_hide_timeout")
    QApplication.processEvents()

    form = dialog.form_of("misc/mouse_hide_timeout")

    def left(key):
        widget = form.editor(key).label or form.widget(key)
        return widget.mapTo(form, QPoint()).x()

    assert left("misc/mouse_hide_timeout") == left("player/video_init_timeout")
    assert left("misc/mouse_hide_timeout") == left("misc/mouse_hide")


def test_nothing_flashes_up_as_a_window_while_it_is_made():
    """A part of a page shown before it was put in one was a window of its
    own for a moment, and the desktop blinked as the dialog opened."""

    shown = []

    class _Spy(QObject):
        def eventFilter(self, obj, event):
            if (
                event.type() == QEvent.Type.Show
                and obj.isWidgetType()
                and obj.isWindow()
            ):
                shown.append(type(obj).__name__)
            return False

    spy = _Spy()
    QApplication.instance().installEventFilter(spy)
    try:
        dialog = SettingsDialog(None)
    finally:
        QApplication.instance().removeEventFilter(spy)

    assert shown == []

    dialog.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_no_row_is_painted_squeezed_as_it_opens():
    """Rows that come back as a page is shown made the page taller only
    once the event loop came round to it: the first paint had every row of
    the Player page squeezed into the height it had before."""

    squeezed = []

    class _Spy(QObject):
        def eventFilter(self, obj, event):
            if (
                event.type() == QEvent.Type.Paint
                and isinstance(obj, _FormRow)
                and obj.height() < obj.minimumSizeHint().height()
            ):
                squeezed.append(obj.height())
            return False

    dialog = SettingsDialog(None)
    spy = _Spy()
    QApplication.instance().installEventFilter(spy)
    try:
        dialog.show()
        for _ in range(5):
            QApplication.processEvents()
    finally:
        QApplication.instance().removeEventFilter(spy)

    assert squeezed == []

    dialog.close()
    dialog.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_a_page_scrolls_by_a_thin_handle_with_no_arrows(themed, dialog):
    bar = dialog.pages["video"].findChild(PageScrollArea).verticalScrollBar()

    assert bar.sizeHint().width() == SCROLL_HANDLE_WIDTH + 2 * SCROLL_HANDLE_INSET


@pytest.mark.parametrize("page_id", ["player", "playlist", "video", "cookies"])
def test_the_size_grip_widens_it_without_making_it_taller(dialog, page_id):
    """A page that scrolls once counted as tall as all of it unscrolled,
    and the first drag of the grip took the dialog off the bottom of the
    screen. The grip asks this for each size it is dragged to."""

    dialog.show()
    dialog.show_page(page_id)
    QApplication.processEvents()

    wider = QSize(dialog.minimumWidth() + 40, 560)

    assert QLayout.closestAcceptableSize(dialog, wider) == wider


def test_a_wide_slot_ends_where_the_fields_do():
    """Not on the left with the labels, as a lone button is."""

    from PyQt6.QtWidgets import QWidget

    from gridplayer.models.settings_draft import SettingsMode
    from gridplayer.params.settings_fields.kinds import Slot
    from gridplayer.settings import default_value
    from gridplayer.widgets.settings_form import SettingsForm

    made = {}

    def make(name):
        def slot():
            made[name] = QWidget()
            return made[name]

        return slot

    form = SettingsForm(
        (Slot("wide", wide=True), Slot("lone")),
        reset_to=default_value,
        mode=SettingsMode.DEFAULTS,
        slots={"wide": make("wide"), "lone": make("lone")},
    )

    wide_line = made["wide"].parentWidget().line
    lone_line = made["lone"].parentWidget().line

    assert wide_line.stretch(wide_line.indexOf(made["wide"])) == 1
    assert lone_line.stretch(lone_line.indexOf(made["lone"])) == 0
    assert lone_line.stretch(lone_line.count() - 1) == 1

    form.deleteLater()
