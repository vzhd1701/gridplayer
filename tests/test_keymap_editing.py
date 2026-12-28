"""Shortcuts changed as a viewer does it: an action's menu, the window asking
for a key or a click, and the table after."""

import pytest
from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from gridplayer.params.action_ids import GESTURE_PAN
from gridplayer.params.keymap import default_keymap
from gridplayer.widgets import keymap_add_dialogs, keymap_editor
from gridplayer.widgets.custom_menu import CustomMenu
from gridplayer.widgets.keymap_editor import KeymapEditor
from gridplayer.widgets.keymap_model import find_action_item
from tests.support.qt import wheel_over

RENAME, RELOAD = "video.rename", "video.reload"

CTRL, SHIFT = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
LEFT, MIDDLE = Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton


@pytest.fixture
def editor(delete_after):
    editor = delete_after(KeymapEditor())
    editor.set_bindings(
        {**default_keymap(), RENAME: ["Ctrl+Shift+F9"], RELOAD: ["Ctrl+Shift+F8"]}
    )
    return editor


@pytest.fixture
def menu_of(editor, mocker):
    """An action's menu: its items by what they say."""

    def _menu_of(action_id):
        shown = []
        mocker.patch.object(CustomMenu, "exec", lambda menu, *_: shown.append(menu))
        editor._show_action_menu(action_id, QPoint())
        return {
            a.text(): a for menu in shown for a in menu.actions() if not a.isSeparator()
        }

    return _menu_of


@pytest.fixture
def add(menu_of, mocker):
    """Pick an item of an action's menu, and do this in the window it opens,
    then OK. The window, closed."""

    def _add(action_id, item, do, button=QDialogButtonBox.StandardButton.Ok):
        windows = []

        def answer(window):
            windows.append(window)
            do(window)
            QTest.mouseClick(window._buttons.button(button), LEFT)
            return window.result()

        mocker.patch.object(
            keymap_add_dialogs._AddShortcutDialogBase,
            "exec",
            answer,
        )
        menu_of(action_id)[item].trigger()
        (window,) = windows
        return window

    return _add


@pytest.fixture
def confirm(mocker):
    return mocker.patch.object(keymap_add_dialogs.QCustomMessageBox, "confirm")


def _press(key, modifiers=Qt.KeyboardModifier.NoModifier):
    return lambda window: QTest.keyClick(window._key_edit, key, modifiers)


KEYBOARD, MOUSE, DRAG = "Add keyboard shortcut", "Add mouse shortcut", "Add mouse drag"


class TestAKey:
    def test_is_added_to_those_there(self, editor, add):
        add(RENAME, KEYBOARD, _press(Qt.Key.Key_F7, CTRL | SHIFT))

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9", "Ctrl+Shift+F7"]

    def test_escape_is_a_key_as_any(self, editor, add, confirm):
        confirm.return_value = True

        add(RENAME, KEYBOARD, _press(Qt.Key.Key_Escape))

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9", "Esc"]

    def test_only_the_last_pressed_counts(self, editor, add):
        def press_two(window):
            QTest.keyClick(window._key_edit, Qt.Key.Key_F6, CTRL | SHIFT)
            QTest.keyClick(window._key_edit, Qt.Key.Key_F7, CTRL | SHIFT)
            # one held for the next leaves it as it is
            QTest.keyClick(window._key_edit, Qt.Key.Key_Control)

        add(RENAME, KEYBOARD, press_two)

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9", "Ctrl+Shift+F7"]

    def test_one_held_with_no_other_is_none_yet(self, editor, add):
        window = add(RENAME, KEYBOARD, _press(Qt.Key.Key_Control))

        assert not window._ok_button.isEnabled()
        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9"]

    def test_that_cannot_be_pressed_is_picked(self, editor, add):
        def pick(window):
            (tab,) = (
                a for a in window._special_btn.menu().actions() if a.text() == "Tab"
            )
            tab.trigger()

        add(RENAME, KEYBOARD, pick)

        assert "Tab" in editor.get_bindings()[RENAME]

    def test_cleared_there_is_nothing_to_add(self, editor, add):
        def press_and_clear(window):
            _press(Qt.Key.Key_F7, CTRL | SHIFT)(window)
            assert window._ok_button.isEnabled()
            QTest.mouseClick(window._clear_button, LEFT)

        window = add(RENAME, KEYBOARD, press_and_clear)

        assert not window._ok_button.isEnabled()
        assert not window._clear_button.isEnabled()
        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9"]

    def test_it_has_already_is_not_there_twice(self, editor, add):
        add(RENAME, KEYBOARD, _press(Qt.Key.Key_F9, CTRL | SHIFT))

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9"]

    def test_cancelled_changes_nothing(self, editor, add):
        add(
            RENAME,
            KEYBOARD,
            _press(Qt.Key.Key_F7, CTRL | SHIFT),
            QDialogButtonBox.StandardButton.Cancel,
        )

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9"]


class TestAKeyOfAnother:
    def test_is_told_of_as_it_is_pressed(self, add, confirm):
        confirm.return_value = False
        told = []

        def press(window):
            _press(Qt.Key.Key_F8, CTRL | SHIFT)(window)
            told.append(window._conflict_label.text())
            assert not window._warning_frame.isHidden()
            _press(Qt.Key.Key_F7, CTRL | SHIFT)(window)
            assert window._warning_frame.isHidden()
            _press(Qt.Key.Key_F8, CTRL | SHIFT)(window)

        add(RENAME, KEYBOARD, press)

        assert "Reload" in told[0]
        assert "Ctrl+Shift+F8" in confirm.call_args.args[2]

    def test_goes_from_the_other_once_agreed(self, editor, add, confirm):
        confirm.return_value = True

        add(RENAME, KEYBOARD, _press(Qt.Key.Key_F8, CTRL | SHIFT))

        bindings = editor.get_bindings()
        assert bindings[RENAME] == ["Ctrl+Shift+F9", "Ctrl+Shift+F8"]
        assert bindings[RELOAD] == []

    def test_stays_the_other_s_otherwise(self, editor, add, confirm):
        confirm.return_value = False

        add(RENAME, KEYBOARD, _press(Qt.Key.Key_F8, CTRL | SHIFT))

        bindings = editor.get_bindings()
        assert bindings[RENAME] == ["Ctrl+Shift+F9"]
        assert bindings[RELOAD] == ["Ctrl+Shift+F8"]


def _double_click(field):
    # QTest's has a press and a release before it
    event = QMouseEvent(
        QEvent.Type.MouseButtonDblClick,
        QPointF(5, 5),
        QPointF(field.mapToGlobal(QPoint(5, 5))),
        MIDDLE,
        MIDDLE,
        CTRL,
    )
    QApplication.sendEvent(field, event)


class TestTheMouse:
    @pytest.mark.parametrize(
        ("do", "added"),
        [
            (lambda field: QTest.mousePress(field, MIDDLE, CTRL), "Ctrl+Middle-Click"),
            (_double_click, "Ctrl+Double Middle-Click"),
            (lambda field: wheel_over(field, 120), "Wheel-Up"),
        ],
    )
    def test_a_click_or_the_wheel_is_added(self, editor, add, confirm, do, added):
        confirm.return_value = True

        window = add(RENAME, MOUSE, lambda window: do(window._mouse_field))

        assert window._mouse_field._label.text() == added
        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F9", added]

    def test_a_drag_is_the_button_pressed_and_the_keys_held(self, editor, add):
        def drag(window):
            field = window._mouse_field
            # neither is a drag
            _double_click(field)
            wheel_over(field, 120)
            assert field.sequence() == ""
            QTest.mousePress(field, MIDDLE, SHIFT)

        add(GESTURE_PAN, DRAG, drag)

        assert editor.get_bindings()[GESTURE_PAN] == [
            "Middle-Drag",
            "Shift+Middle-Drag",
        ]

    def test_cleared_it_asks_again(self, add):
        def press_and_clear(window):
            QTest.mousePress(window._mouse_field, MIDDLE, CTRL)
            QTest.mouseClick(window._clear_button, LEFT)

        window = add(RENAME, MOUSE, press_and_clear)

        assert window._mouse_field._label.text() == window._mouse_field.placeholder
        assert not window._ok_button.isEnabled()


class TestTheMenu:
    def test_one_is_removed(self, editor, menu_of):
        editor.tree.set_action_shortcuts(RENAME, ["Ctrl+Shift+F9", "Ctrl+Shift+F7"])

        menu_of(RENAME)["Remove «Ctrl+Shift+F9»"].trigger()

        assert editor.get_bindings()[RENAME] == ["Ctrl+Shift+F7"]

    def test_the_default_is_put_back(self, editor, menu_of):
        menu_of(RENAME)["Reset shortcut"].trigger()

        assert editor.get_bindings()[RENAME] == default_keymap()[RENAME]
        assert "Reset shortcut" not in menu_of(RENAME)


@pytest.mark.parametrize("is_agreed", [True, False])
def test_all_are_reset_once_agreed(editor, mocker, is_agreed):
    mocker.patch.object(
        keymap_editor.QCustomMessageBox, "confirm", return_value=is_agreed
    )

    QTest.mouseClick(editor.reset_all_btn, LEFT)

    assert editor.is_modified() is not is_agreed
    assert (editor.get_bindings()[RENAME] == default_keymap()[RENAME]) is is_agreed


def test_with_nothing_changed_a_reset_asks_nothing(editor, mocker):
    confirm = mocker.patch.object(keymap_editor.QCustomMessageBox, "confirm")
    editor.reset_all()

    QTest.mouseClick(editor.reset_all_btn, LEFT)

    confirm.assert_not_called()


def _found(editor):
    """The actions the filter leaves."""

    return {
        index.data()
        for index in editor.tree._all_proxy_indexes()
        if not editor.tree.proxy_model.hasChildren(index)
    }


@pytest.mark.parametrize(
    ("scope", "is_by_name", "is_by_key"),
    [(0, True, True), (1, True, False), (2, False, True)],
)
def test_the_filter_goes_by_names_shortcuts_or_both(
    editor, scope, is_by_name, is_by_key
):
    title = find_action_item(editor.tree.source_model(), RENAME).text()
    everything = editor.filter_edit.placeholderText()

    editor.filter_scope.setCurrentIndex(scope)

    assert (editor.filter_edit.placeholderText() == everything) is (scope == 0)

    editor.filter_edit.setText("ctrl+shift+f9")
    assert (_found(editor) == {title}) is is_by_key

    editor.filter_edit.setText(title)
    assert (title in _found(editor)) is is_by_name


def _folder(editor, row=1):
    return editor.tree.proxy_model.index(row, 0)


def test_the_filter_cleared_the_folders_are_as_they_were(editor):
    editor.tree.collapseAll()
    editor.tree.expand(_folder(editor))

    editor.filter_edit.setText("video")
    assert editor.tree.isExpanded(_folder(editor, 0))
    editor.filter_edit.setText("")

    folders = range(editor.tree.proxy_model.rowCount())
    assert [row for row in folders if editor.tree.isExpanded(_folder(editor, row))] == [
        1
    ]


def test_the_buttons_open_and_close_every_folder(editor):
    folders = range(editor.tree.proxy_model.rowCount())

    QTest.mouseClick(editor.expand_btn, LEFT)
    assert all(editor.tree.isExpanded(_folder(editor, row)) for row in folders)

    QTest.mouseClick(editor.collapse_btn, LEFT)
    assert not any(editor.tree.isExpanded(_folder(editor, row)) for row in folders)


class TestInTheTable:
    @pytest.fixture
    def tree(self, editor):
        editor.resize(700, 500)
        editor.show()
        editor.tree.collapseAll()
        editor.asked = []
        editor.tree.action_menu_requested.disconnect()
        editor.tree.action_menu_requested.connect(
            lambda action_id, _pos: editor.asked.append(action_id)
        )
        return editor.tree

    def _at(self, tree, index):
        tree.scrollTo(index)
        return tree.visualRect(index).center()

    def _double_click(self, tree, index):
        QTest.mouseDClick(tree.viewport(), LEFT, pos=self._at(tree, index))

    def test_a_double_click_opens_and_closes_a_folder(self, editor, tree):
        self._double_click(tree, _folder(editor))
        assert tree.isExpanded(_folder(editor))

        self._double_click(tree, _folder(editor))
        assert not tree.isExpanded(_folder(editor))
        assert editor.asked == []

    def test_on_an_action_it_opens_its_menu_as_a_right_click_does(self, editor, tree):
        item = find_action_item(tree.source_model(), RENAME)
        index = tree._proxy_index_for_item(item)

        self._double_click(tree, index)
        assert editor.asked == [RENAME]

        tree.customContextMenuRequested.emit(self._at(tree, index))
        assert editor.asked == [RENAME, RENAME]

        tree.customContextMenuRequested.emit(self._at(tree, _folder(editor)))
        assert editor.asked == [RENAME, RENAME]

    def test_a_row_shows_its_shortcuts_as_they_change(self, tree):
        index = tree._proxy_index_for_item(
            find_action_item(tree.source_model(), RENAME)
        )
        tree.scrollTo(index)
        tree.viewport().grab()

        def shown():
            return [label.text() for label in tree.indexWidget(index)._labels]

        assert shown() == ["Ctrl+Shift+F9"]
        assert tree.indexWidget(index).is_modified

        tree.set_action_shortcuts(RENAME, default_keymap()[RENAME])

        assert shown() == default_keymap()[RENAME]
        assert not tree.indexWidget(index).is_modified
