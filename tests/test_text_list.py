"""A setting that is a list of short texts, one to a row."""

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog, QLineEdit, QPushButton, QVBoxLayout

from gridplayer.widgets.text_list import MAX_ROWS, MIN_ROWS, TextList


@pytest.fixture
def made():
    """The list in a window, where Enter would press OK."""

    window = QDialog()
    layout = QVBoxLayout(window)
    texts = TextList(clean=str.lower, is_right=lambda t: "." in t, wrong="No dot")
    texts.set_value("a.com, b.com, c.com")
    ok = QPushButton("OK")
    ok.setDefault(True)
    ok.clicked.connect(window.accept)
    layout.addWidget(texts)
    layout.addWidget(ok)
    window.show()
    yield texts
    window.close()


def _shown(texts):
    return [texts.rows.item(row).text() for row in range(texts.rows.count())]


def _box(texts):
    [box] = [b for b in texts.rows.findChildren(QLineEdit) if b.isVisible()]
    return box


def _type(texts, text, key=Qt.Key.Key_Return):
    box = _box(texts)
    box.setText(text)
    QTest.keyClick(box, key)
    QApplication.sendPostedEvents()


def test_a_row_each_and_back(made):
    assert _shown(made) == ["a.com", "b.com", "c.com"]
    assert made.value() == "a.com, b.com, c.com"


def test_one_added(made):
    changes = []
    made.changed.connect(lambda: changes.append(made.value()))

    made.add_button.click()
    _type(made, "D.com")

    assert _shown(made)[-1] == "d.com"
    assert changes[-1] == "a.com, b.com, c.com, d.com"
    assert made.window().isVisible()


def test_several_pasted_in_one_row(made):
    made.add_button.click()
    _type(made, "d.com, e.com a.com")

    assert made.value() == "a.com, b.com, c.com, d.com, e.com"


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Escape])
def test_one_left_blank_goes(made, key):
    made.add_button.click()
    _type(made, "", key)

    assert _shown(made) == ["a.com", "b.com", "c.com"]
    assert made.window().isVisible()


def test_add_pressed_again_leaves_one_blank(made):
    made.add_button.click()
    made.add_button.click()

    assert _shown(made) == ["a.com", "b.com", "c.com", ""]
    _box(made)


def test_add_pressed_while_typing_keeps_it(made):
    made.add_button.click()
    _box(made).setText("d.com")
    made.add_button.click()

    assert _shown(made) == ["a.com", "b.com", "c.com", "d.com", ""]


def test_one_edited(made):
    made.rows.setCurrentRow(1)
    made.rows.editItem(made.rows.item(1))
    _type(made, "x.com")

    assert made.value() == "a.com, x.com, c.com"
    assert made.rows.currentRow() == 1


def test_what_is_being_typed_counts(made):
    """OK clicked on macOS takes no focus from it."""

    made.add_button.click()
    _box(made).setText("d.com")

    assert made.value() == "a.com, b.com, c.com, d.com"


def test_the_row_picked_is_removed_by_the_button(made):
    made.rows.setCurrentRow(0)
    made.remove_button.click()

    assert _shown(made) == ["b.com", "c.com"]


@pytest.mark.parametrize("key", [Qt.Key.Key_Delete, Qt.Key.Key_Backspace])
def test_the_row_picked_is_removed_by_a_key(made, key):
    made.rows.setCurrentRow(0)
    QTest.keyClick(made.rows, key)

    assert made.value() == "b.com, c.com"


def test_once_one_is_removed_the_next_is_picked(made):
    made.rows.setCurrentRow(0)
    made.remove_button.click()
    QTest.keyClick(made.rows, Qt.Key.Key_Delete)
    assert made.value() == "c.com"

    QTest.keyClick(made.rows, Qt.Key.Key_Backspace)
    assert made.value() == ""


def test_the_remove_button_is_greyed_with_no_row_picked(made):
    assert not made.remove_button.isEnabled()


def test_the_remove_button_is_greyed_with_no_rows_left(made):
    made.rows.setCurrentRow(0)
    for _ in range(3):
        made.remove_button.click()

    assert made.value() == ""
    assert not made.remove_button.isEnabled()


def test_a_wrong_one_stays_and_is_marked(made):
    made.add_button.click()
    _type(made, "nodot")

    item = made.rows.item(3)
    assert (item.text(), item.toolTip()) == ("nodot", "No dot")
    assert made.rows.item(0).toolTip() == ""


def test_as_tall_as_what_is_in_it_within_limits(made):
    def height(count):
        made.set_value(", ".join(f"{n}.com" for n in range(count)))
        return made.rows.height()

    assert height(1) == height(MIN_ROWS) < height(MIN_ROWS + 1)
    assert height(MAX_ROWS) == height(MAX_ROWS + 5)


@pytest.mark.parametrize("typed", ["", "d.com"])
def test_a_row_being_typed_in_is_the_one_removed(made, typed):
    made.window().activateWindow()
    assert QTest.qWaitForWindowActive(made.window())
    QTest.mouseClick(made.add_button, Qt.MouseButton.LeftButton)
    QTest.keyClicks(_box(made), typed)

    QTest.mouseClick(made.remove_button, Qt.MouseButton.LeftButton)
    QApplication.sendPostedEvents()

    assert _shown(made) == ["a.com", "b.com", "c.com"]
    assert made.value() == "a.com, b.com, c.com"
    # by hand, one that was there
    made.rows.setCurrentRow(1)
    QTest.mouseClick(made.remove_button, Qt.MouseButton.LeftButton)
    assert made.value() == "a.com, c.com"
