"""The scenarios' click: one a viewer couldn't make is a failure, not a pass."""

import pytest
from PyQt6.QtCore import QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QPushButton, QScrollArea, QWidget

from tests.real_app.support.mouse import click


class _Driver:
    def __init__(self):
        self.failures = []

    def fail(self, message):
        self.failures.append(message)

    def pump(self, _seconds):
        QTest.qWait(1)


@pytest.fixture
def driver():
    return _Driver()


@pytest.fixture
def window(delete_after):
    window = delete_after(QWidget())
    window.resize(300, 200)
    return window


@pytest.fixture
def clicks():
    return []


@pytest.fixture
def button(window, clicks):
    button = QPushButton("Undo", window)
    button.setGeometry(20, 20, 80, 30)
    button.clicked.connect(lambda: clicks.append("Undo"))
    window.show()
    return button


def test_a_button_there_to_click_is_clicked(driver, button, clicks):
    assert click(driver, button)

    assert clicks == ["Undo"]
    assert not driver.failures


def test_a_greyed_button_is_a_failure(driver, button, clicks):
    button.setEnabled(False)

    assert not click(driver, button)

    assert not clicks
    assert driver.failures == ["can't click QPushButton 'Undo': it is greyed out"]


def test_a_hidden_button_is_a_failure(driver, button, clicks):
    button.hide()

    assert not click(driver, button)

    assert not clicks
    assert driver.failures == ["can't click QPushButton 'Undo': it is hidden"]


def test_a_covered_button_is_a_failure(driver, window, button, clicks):
    cover = QPushButton("Done", window)
    cover.setGeometry(button.geometry())
    cover.show()

    assert not click(driver, button)

    assert not clicks
    assert driver.failures == [
        "can't click QPushButton 'Undo': QPushButton 'Done' is over it"
    ]


def test_a_button_further_down_a_page_is_scrolled_to(driver, delete_after, clicks):
    page = QWidget()
    page.setFixedSize(200, 2000)
    button = QPushButton("Undo", page)
    button.move(QPoint(20, 1900))
    button.clicked.connect(lambda: clicks.append("Undo"))
    area = delete_after(QScrollArea())
    area.resize(250, 200)
    area.setWidget(page)
    area.show()

    assert click(driver, button)

    assert clicks == ["Undo"]
