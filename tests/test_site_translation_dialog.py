"""Picking the language to have a site's captions translated into."""

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from gridplayer.dialogs.site_translation import PickTranslationDialog

LANGUAGES = [
    ("af", "Afrikaans"),
    ("de", "German"),
    ("pt", "Portuguese (pt)"),
    ("pt-PT", "Portuguese (pt-PT)"),
    ("ru", "Russian"),
]


def _shown(dialog):
    return [
        dialog.languages.item(row).text()
        for row in range(dialog.languages.count())
        if not dialog.languages.item(row).isHidden()
    ]


def test_it_opens_on_the_one_picked():
    dialog = PickTranslationDialog(LANGUAGES, current="ru")

    assert dialog.picked == "ru"


def test_on_the_first_where_none_is():
    assert PickTranslationDialog(LANGUAGES).picked == "af"


def test_typing_narrows_the_list_by_name_or_code():
    dialog = PickTranslationDialog(LANGUAGES, current="ru")

    QTest.keyClicks(dialog.search, "portu")
    assert _shown(dialog) == ["Portuguese (pt)", "Portuguese (pt-PT)"]
    assert dialog.picked == "pt"

    dialog.search.setText("de")
    assert _shown(dialog) == ["German"]
    assert dialog.picked == "de"


def test_from_the_start_of_a_word():
    dialog = PickTranslationDialog(LANGUAGES)

    dialog.search.setText("man")

    assert _shown(dialog) == []


def test_the_one_picked_stays_while_it_matches():
    dialog = PickTranslationDialog(LANGUAGES, current="ru")

    dialog.search.setText("r")

    assert dialog.picked == "ru"


def test_nothing_matching_is_nothing_picked():
    dialog = PickTranslationDialog(LANGUAGES)

    dialog.search.setText("klingon")

    assert _shown(dialog) == []
    assert dialog.picked is None


def test_the_arrows_move_through_the_list_from_the_search():
    dialog = PickTranslationDialog(LANGUAGES, current="de")

    QTest.keyClick(dialog.search, Qt.Key.Key_Down)

    assert dialog.picked == "pt"
