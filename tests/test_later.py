import pytest
from PyQt6.QtCore import QCoreApplication, QTranslator

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.utils import later


class _Marking(QTranslator):
    """Gives every text back marked, with what tells it from its twins."""

    def isEmpty(self):
        return False

    def translate(self, context, text, disambiguation=None, n=-1):
        return f"<{context}|{text}|{disambiguation or ''}>"


@pytest.fixture
def translator():
    marking = _Marking()
    yield lambda: QCoreApplication.installTranslator(marking)
    QCoreApplication.removeTranslator(marking)


def test_a_text_is_translated_as_it_is_shown(translator):
    text = later.translate("Actions", "Play")
    other = later.translate("Video Parameters", "On", "switch")
    assert later.shown(text) == "Play"

    translator()

    assert later.shown(text) == "<Actions|Play|>"
    assert later.shown(other) == "<Video Parameters|On|switch>"


def test_a_text_set_into_another_and_a_choice(translator):
    filled = later.fill("{}: %v", later.translate("Actions", "Delay"))
    chosen = later.choice(lambda: {1: later.shown(filled), 2: "two"}, 1)
    translator()

    assert later.shown(filled) == "<Actions|Delay|>: %v"
    assert later.shown(chosen) == "<Actions|Delay|>: %v"
    assert later.shown("as it is") == "as it is"


def _titles(entry) -> list[str]:
    title = entry["title"]
    titles = title if isinstance(title, tuple) else (title,)
    if "keymap_title" in entry:
        titles = (*titles, entry["keymap_title"])
    return [later.shown(t) for t in titles]


def test_every_title_there_was_a_translation_for_follows_the_translator(translator):
    """The tables were made before it, as they are where a module loaded
    early brings them in."""

    tables = {**ACTIONS, **{f"menu: {k}": v for k, v in SUBMENUS.items()}}
    before = {name: _titles(entry) for name, entry in tables.items()}
    translator()

    still = {
        text
        for name, entry in tables.items()
        for text, was in zip(_titles(entry), before[name], strict=True)
        if text == was
    }

    # but numbers, ratios and what the menu fills in, the same in any
    # language, and the two titles never shown
    texts = {text for text in still if any(c.isalpha() for c in text.strip("%v"))}
    assert texts == {"Next Active", "Previous Active"}
