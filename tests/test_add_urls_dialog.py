"""The window links are added in: one line, or many."""

import pytest
from PyQt6.QtWidgets import QApplication, QDialogButtonBox

from gridplayer.dialogs.add_urls import QAddURLsDialog
from tests.support.qt import wait_until

A, B = "http://example.com/a.mp4", "http://example.com/b.mp4"

SITES = {"YouTube": "https://youtube.com", "Twitch": "https://twitch.tv"}


@pytest.fixture
def clipboard():
    clipboard = QApplication.clipboard()
    clipboard.clear()

    yield clipboard

    clipboard.clear()


@pytest.fixture
def dialog(clipboard, delete_after):
    return delete_after(QAddURLsDialog(("https", "http"), SITES))


@pytest.mark.parametrize(("typed", "urls"), [(f"  {A} ", [A]), ("", []), ("   ", [])])
def test_one_line_gives_its_link(dialog, typed, urls):
    dialog._input_single.setText(typed)

    assert dialog.urls == urls


def test_many_lines_give_each_its_link(dialog):
    dialog._expand_button.click()
    dialog._input_multiline.setText(f"{A}\n\n   \n  {B}  \n")

    assert dialog.urls == [A, B]


def test_the_link_typed_goes_along_to_many_lines_and_the_first_back(dialog):
    dialog._input_single.setText(A)

    dialog._expand_button.click()

    assert dialog._input_multiline.toPlainText() == A
    assert dialog._input_single.isHidden()
    assert not dialog._input_multiline.isHidden()

    dialog._input_multiline.setText(f"{B}\n{A}")
    dialog._expand_button.click()

    assert dialog.urls == [B]
    assert not dialog._input_single.isHidden()
    assert dialog._input_multiline.isHidden()


def test_many_links_pasted_open_the_many_lines(dialog, clipboard):
    clipboard.setText(f"{A}\n{B}\n")

    dialog._paste()

    assert dialog.urls == [A, B]
    assert not dialog._input_multiline.isHidden()


def test_one_link_pasted_goes_back_to_the_one_line(dialog, clipboard):
    dialog._expand_button.click()
    dialog._input_multiline.setText(f"{A}\n{A}")
    clipboard.setText(f"{B}\n")

    dialog._paste()

    assert dialog.urls == [B]
    assert not dialog._input_single.isHidden()


def test_nothing_to_paste_greys_the_button(dialog, clipboard):
    wait_until(lambda: not dialog._paste_button.isEnabled())

    clipboard.setText(A)

    wait_until(dialog._paste_button.isEnabled)


def test_it_says_what_it_takes(dialog):
    text = dialog._supported_info.text()

    assert "http, https" in text
    assert "<a href='https://youtube.com'>YouTube</a>" in text


@pytest.mark.parametrize(
    ("button", "urls"),
    [
        (QDialogButtonBox.StandardButton.Ok, [A]),
        (QDialogButtonBox.StandardButton.Cancel, []),
    ],
)
def test_asked_for_them_cancel_gives_none(clipboard, mocker, button, urls):
    def answer(dialog):
        dialog._input_single.setText(A)
        dialog._buttons.button(button).click()
        dialog.deleteLater()
        return dialog.result()

    mocker.patch.object(QAddURLsDialog, "exec", answer)

    assert QAddURLsDialog.get_urls(None, "Add", ("http",), SITES) == urls
