from __future__ import annotations

from unittest.mock import patch

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from gridplayer.main.init_resources import init_resources
from gridplayer.params.languages import Language, LanguageAuthor
from gridplayer.params.theme import switch_icon_theme
from gridplayer.widgets.language_list import (
    LanguageList,
    _author_credit_html,
    _author_plain,
    _author_tooltip,
    _progress_text,
    _selection_tint,
    _shown_author_count,
)


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    app = QApplication.instance() or QApplication([])
    init_resources()
    switch_icon_theme()
    return app


def _language(
    code: str,
    authors: list[LanguageAuthor] | None = None,
    checked: int = 100,
    ai: int = 0,
) -> Language:
    return Language(code=code, authors=authors or [], checked=checked, ai=ai)


def _has_checkmark(row) -> bool:
    pixmap = row.icon_checkmark.pixmap()
    return pixmap is not None and not pixmap.isNull()


def _many_authors(count: int = 7) -> list[LanguageAuthor]:
    return [
        LanguageAuthor(
            name=f"Translator Name {i} (very_long_username_{i})",
            url=f"https://crowdin.com/profile/user{i}",
        )
        for i in range(count)
    ]


def _short_authors() -> list[LanguageAuthor]:
    return [
        LanguageAuthor("Ann", "https://crowdin.com/profile/ann"),
        LanguageAuthor("Bob", "https://crowdin.com/profile/bob"),
        LanguageAuthor("Cam", "https://crowdin.com/profile/cam"),
    ]


def test_selection_tint_matches_theme_highlight():
    from gridplayer.utils.theme.theme_colors import current_colors

    assert _selection_tint().name() == current_colors()["highlight"]


def _small_font():
    font = QFont()
    font.setPixelSize(12)
    return font


def test_every_author_is_credited_where_there_is_room():
    authors = _short_authors()

    assert _shown_author_count(authors, _small_font(), 10_000) == 3
    assert _author_credit_html(authors, 3).count("<a href=") == 3
    assert "+" not in _author_plain(authors, 3)


def test_authors_there_is_no_room_for_are_counted():
    authors = _short_authors()

    assert _shown_author_count(authors, _small_font(), 1) == 1
    assert "+2 others" in _author_plain(authors, 1)
    assert "+2 others" in _author_credit_html(authors, 1)


def test_the_authors_tooltip_names_each_on_a_line():
    assert _author_tooltip(_short_authors()) == "Ann\nBob\nCam"


@pytest.fixture
def three_languages(delete_after):
    """The list, German picked, and its rows by their codes."""

    widget = delete_after(LanguageList())
    widget.add_language_row(_language("en_US"))
    widget.add_language_row(_language("de_DE", _many_authors(2)))
    widget.add_language_row(_language("zh_CN", _many_authors(7), checked=84, ai=16))
    widget.setValue("de_DE")

    codes = ("en_US", "de_DE", "zh_CN")
    rows = {code: widget.itemWidget(widget.item(n)) for n, code in enumerate(codes)}
    assert None not in rows.values()
    return widget, rows


def test_the_value_is_the_language_set(three_languages):
    widget, _rows = three_languages
    assert widget.value() == "de_DE"

    widget.setValue("en_US")
    assert widget.value() == "en_US"


def test_the_checkmark_is_on_the_row_picked(three_languages):
    widget, rows = three_languages
    assert widget.itemWidget(widget.currentItem()) is rows["de_DE"]
    assert _has_checkmark(rows["de_DE"])
    assert not _has_checkmark(rows["en_US"])

    widget.setValue("en_US")
    assert not _has_checkmark(rows["de_DE"])
    assert _has_checkmark(rows["en_US"])


def test_the_checkmarks_place_is_kept_in_every_row(three_languages):
    _widget, rows = three_languages

    for row in rows.values():
        assert row.icon_checkmark.width() == row.check_slot_size.width()
    assert rows["de_DE"].check_icon_size.width() >= 32


def test_the_row_picked_has_a_background_of_its_own(three_languages):
    widget, rows = three_languages

    widget.setValue("en_US")

    assert "background-color:" in rows["en_US"].styleSheet()
    assert "LanguageRow" in rows["en_US"].styleSheet()


def test_authors_collapse_and_expand_with_width():
    widget = LanguageList()
    widget.add_language_row(_language("de_DE", _short_authors()))
    widget.resize(900, 300)
    widget.show()
    QApplication.processEvents()

    row = widget.itemWidget(widget.item(0))
    assert row is not None
    assert row.authors is not None
    assert "Ann" in row.authors.text()
    assert "Bob" in row.authors.text()
    assert "Cam" in row.authors.text()
    assert "+" not in row.authors.text()
    assert row.authors.toolTip() == ""

    full_width = QFontMetrics(row.authors.font()).horizontalAdvance("Ann, Bob, Cam")
    used = (
        row.layout().contentsMargins().left()
        + row.layout().contentsMargins().right()
        + row.check_slot_size.width()
        + row.icon_flag.sizeHint().width()
        + row.layout().spacing() * 2
    )
    widget.resize(used + max(full_width // 2, 40), 300)
    QApplication.processEvents()

    assert "Ann" in row.authors.text()
    assert "+2 others" in row.authors.text()
    assert row.authors.toolTip() == "Ann\nBob\nCam"

    widget.resize(900, 300)
    QApplication.processEvents()

    assert "Cam" in row.authors.text()
    assert "+" not in row.authors.text()
    assert row.authors.toolTip() == ""


def test_the_list_never_scrolls_sideways():
    widget = LanguageList()

    assert widget.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_arabic_row_stays_left_aligned():
    widget = LanguageList()
    widget.add_language_row(_language("ar_SA", _many_authors(1)))
    widget.add_language_row(_language("en_US"))
    widget.resize(360, 300)
    widget.show()
    QApplication.processEvents()

    arabic = widget.itemWidget(widget.item(0))
    english = widget.itemWidget(widget.item(1))
    assert arabic is not None
    assert english is not None

    assert widget.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert arabic.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert arabic.title.layoutDirection() == Qt.LayoutDirection.LeftToRight
    assert arabic.title.alignment() & Qt.AlignmentFlag.AlignAbsolute
    assert arabic.title.alignment() & Qt.AlignmentFlag.AlignLeft
    assert 'dir="ltr"' in arabic.title.text()
    assert arabic.title.alignment() == english.title.alignment()


@pytest.fixture
def row_with_authors(delete_after):
    """The list, English picked, and the row of German, which has authors."""

    widget = delete_after(LanguageList())
    widget.add_language_row(_language("en_US"))
    widget.add_language_row(_language("de_DE", _short_authors()))
    widget.resize(500, 300)
    widget.show()
    QApplication.processEvents()

    widget.setValue("en_US")
    row = widget.itemWidget(widget.item(1))
    assert row is not None
    assert row.authors is not None
    return widget, row


def _takes_by_mouse(label, flag):
    return bool(label.textInteractionFlags() & flag)


def test_authors_are_links_and_not_text_to_select(row_with_authors):
    _widget, row = row_with_authors

    flags = Qt.TextInteractionFlag
    assert not _takes_by_mouse(row.authors, flags.TextSelectableByMouse)
    assert _takes_by_mouse(row.authors, flags.LinksAccessibleByMouse)


def test_a_click_on_the_authors_picks_their_row(row_with_authors):
    widget, row = row_with_authors
    assert widget.value() == "en_US"

    with patch("PyQt6.QtGui.QDesktopServices.openUrl"):
        QTest.mouseClick(row.authors, Qt.MouseButton.LeftButton)
        QApplication.processEvents()

    assert widget.value() == "de_DE"
    flags = Qt.TextInteractionFlag
    assert not _takes_by_mouse(row.authors, flags.TextSelectableByMouse)


@pytest.mark.parametrize(
    ("checked", "ai", "text"),
    [
        (100, 0, ""),
        (72, 28, " · 72% checked · 28% AI"),
        (90, 0, " · 90% checked"),
        (0, 100, " · 100% AI"),
        (0, 0, " · 0% checked"),
    ],
)
def test_progress_says_what_people_checked_and_what_ai_did(checked, ai, text):
    assert _progress_text(_language("cs_CZ", checked=checked, ai=ai)) == text
