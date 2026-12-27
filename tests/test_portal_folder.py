"""A folder picked through the desktop's chooser in the Snap, Qt's dialog
elsewhere or where no portal answers."""

import pytest

from gridplayer.utils.system import portal_folder


@pytest.fixture
def qt_dialog(monkeypatch):
    asked = []

    def get_existing_directory(parent, title):
        asked.append(title)
        return "/picked/by/qt"

    monkeypatch.setattr(
        portal_folder.QFileDialog, "getExistingDirectory", get_existing_directory
    )

    return asked


def _sandbox(monkeypatch, is_flatpak=False, is_snap=False):
    monkeypatch.setattr(portal_folder.env, "IS_FLATPAK", is_flatpak)
    monkeypatch.setattr(portal_folder.env, "IS_SNAP", is_snap)


@pytest.mark.parametrize("is_flatpak", [False, True])
def test_qt_dialog_outside_the_snap(monkeypatch, qt_dialog, is_flatpak):
    _sandbox(monkeypatch, is_flatpak=is_flatpak)
    monkeypatch.setattr(
        portal_folder, "_choose_by_portal", lambda *args: pytest.fail("portal")
    )

    assert portal_folder.choose_folder(None, "Pick") == "/picked/by/qt"
    assert qt_dialog == ["Pick"]


@pytest.mark.parametrize("picked", ["/run/user/1000/doc/ab12/profile", ""])
def test_the_desktops_chooser_in_the_snap(monkeypatch, qt_dialog, picked):
    _sandbox(monkeypatch, is_snap=True)
    monkeypatch.setattr(portal_folder, "_choose_by_portal", lambda *args: picked)

    assert portal_folder.choose_folder(None, "Pick") == picked
    assert qt_dialog == []


def test_qt_dialog_where_no_portal_answers(monkeypatch, qt_dialog):
    _sandbox(monkeypatch, is_snap=True)
    monkeypatch.setattr(portal_folder, "_choose_by_portal", lambda *args: None)

    assert portal_folder.choose_folder(None, "Pick") == "/picked/by/qt"


class _Message:
    def __init__(self, *arguments):
        self._arguments = list(arguments)

    def arguments(self):
        return self._arguments


def test_given_up_once_the_portal_goes():
    from gridplayer.utils.system import portal_folder_linux

    answer = portal_folder_linux._Answer()

    answer.give_up(portal_folder_linux._PORTAL_SERVICE)
    answer.wait()

    assert answer.folder == ""


def test_listened_where_the_portal_says_it_answers():
    from PyQt6.QtDBus import QDBusObjectPath

    from gridplayer.utils.system import portal_folder_linux

    handle = "/org/freedesktop/portal/desktop/request/1_42/t"

    assert portal_folder_linux._handle_of(_Message(QDBusObjectPath(handle))) == handle
    assert portal_folder_linux._handle_of(_Message()) == ""


@pytest.mark.parametrize(
    ("response", "results", "folder"),
    [
        (
            0,
            {"uris": ["file:///run/user/1000/doc/ab12/x.default%20release"]},
            "/run/user/1000/doc/ab12/x.default release",
        ),
        (1, {}, ""),
        (2, {}, ""),
        (0, {"uris": []}, ""),
        (0, {"uris": ["https://example.com/x"]}, ""),
    ],
)
def test_the_portals_answer(response, results, folder):
    from gridplayer.utils.system import portal_folder_linux

    answer = portal_folder_linux._Answer()

    answer.respond(_Message(response, results))
    # answered before waiting: no wait at all
    answer.wait()

    assert answer.folder == folder
