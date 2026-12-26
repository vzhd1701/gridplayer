import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.utils.qt import parent_of, topmost, window_of


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


def test_the_topmost_widget_is_the_one_raised_last():
    parent = QWidget()
    a, b, c = QWidget(parent), QWidget(parent), QWidget(parent)

    assert topmost([a, b]) is b
    a.raise_()
    assert topmost([a, b, c]) is a
    assert topmost([c]) is c
    assert topmost([]) is None


def test_the_parent_of_a_widget_is_what_it_is_in():
    outer = QWidget()

    assert parent_of(QWidget(outer)) is outer


def test_the_parent_of_a_widget_in_none_is_an_error():
    with pytest.raises(RuntimeError, match="QWidget is in no other widget"):
        parent_of(QWidget())


def test_the_window_of_a_widget_with_none_is_an_error():
    widget = QWidget()

    with pytest.raises(RuntimeError, match="QWidget has no window"):
        window_of(widget)

    widget.create()
    assert window_of(widget) is widget.windowHandle()
