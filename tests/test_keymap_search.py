"""What the shortcuts' filter finds an action by."""

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

from gridplayer.widgets.keymap_editor import KeymapEditor
from gridplayer.widgets.keymap_model import find_action_items
from gridplayer.widgets.keymap_tree_view import FILTER_SCOPE_NAME


@pytest.fixture
def editor():
    editor = KeymapEditor()

    yield editor

    editor.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _haystacks(editor, action_id):
    """What each scope with names in it looks for a text in."""

    proxy = editor.tree.proxy_model
    item = find_action_items(proxy.sourceModel(), action_id)[0]
    idx = item.index()

    everything = proxy._search_haystack(idx)
    proxy._scope = FILTER_SCOPE_NAME
    names = proxy._search_haystack(idx)

    return everything, names


def test_not_by_the_domain_in_its_id(editor):
    for text in _haystacks(editor, "view.zoom.in"):
        assert "zoom in" in text
        assert "view" not in text


def test_a_seek_by_its_step_too(editor):
    for text in _haystacks(editor, "seek.forward.short"):
        assert "+5s" in text


def test_the_same_once_its_shortcut_is_changed(editor):
    editor.tree.set_action_shortcuts("seek.forward.short", ["Ctrl+Shift+P"])

    everything, _ = _haystacks(editor, "seek.forward.short")

    assert "+5s" in everything
    assert "ctrl+shift+p" in everything
    assert "seek.forward" not in everything
