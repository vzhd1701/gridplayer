"""A file shown in the system's file manager, the way each system does it."""

import pytest

from gridplayer.utils.system import show_in_folder
from gridplayer.utils.system.show_in_folder import FolderRevealer, existing_place
from tests.support.files import touch
from tests.support.qt import AtOnce


@pytest.fixture
def system(mocker):
    """Be on one of them."""

    mocker.patch.object(show_in_folder, "OffThread", AtOnce)

    def _be(name):
        for one in ("WINDOWS", "MACOS", "LINUX", "SNAP"):
            mocker.patch.object(show_in_folder.env, f"IS_{one}", one == name)

    return _be


@pytest.fixture
def started(mocker):
    return mocker.patch.object(show_in_folder.QProcess, "startDetached")


@pytest.fixture
def opened(mocker):
    return mocker.patch.object(show_in_folder.QDesktopServices, "openUrl")


@pytest.fixture
def file(tmp_path):
    (file,) = touch(tmp_path, "clip.mp4")
    return file


class TestWhatIsLeft:
    def test_the_file(self, file):
        assert existing_place(file) == file

    def test_without_the_file_the_nearest_folder_there_is(self, tmp_path):
        assert existing_place(tmp_path / "gone" / "too" / "a.mp4") == tmp_path

    def test_a_disk_that_fails_has_nothing(self, file, mocker):
        mocker.patch("pathlib.Path.is_file", side_effect=OSError("gone away"))

        assert existing_place(file) is None


class TestOnMacOS:
    def test_the_file_is_picked_out(self, system, started, file):
        system("MACOS")

        FolderRevealer().show(file)

        started.assert_called_once_with("open", ["-R", str(file)])

    def test_the_folder_of_one_gone_is_opened(self, system, started, tmp_path):
        system("MACOS")

        FolderRevealer().show(tmp_path / "gone.mp4")

        started.assert_called_once_with("open", [str(tmp_path)])


class TestOnWindows:
    @pytest.mark.parametrize("is_there", [True, False])
    def test_the_shell_is_asked(self, system, mocker, file, is_there):
        system("WINDOWS")
        shell = mocker.patch.object(show_in_folder, "_show_windows")

        FolderRevealer().show(file if is_there else file.with_name("gone.mp4"))

        shell.assert_called_once_with(
            file if is_there else file.parent, is_file=is_there
        )

    def test_a_shell_that_fails_is_only_told_of(self, system, mocker, file, caplog):
        system("WINDOWS")
        mocker.patch.object(show_in_folder, "_show_windows", side_effect=OSError("no"))

        FolderRevealer().show(file)

        assert "Could not show a file" in caplog.text


class _Bus:
    """The session's bus, with a file manager on it or none."""

    def __init__(self, is_connected=True, has_file_manager=True):
        self.is_connected = is_connected
        self.has_file_manager = has_file_manager
        self.asked = []

    def isConnected(self):
        return self.is_connected

    def asyncCall(self, message):
        self.asked.append(message)
        return self


@pytest.fixture
def linux(system, mocker, opened):
    """Linux, its bus answering at once."""

    QtDBus = pytest.importorskip("PyQt6.QtDBus")
    system("LINUX")

    def _on(bus):
        class Watcher:
            def __init__(self, _call, _parent):
                self.finished = self
                self.deleteLater = mocker.Mock()

            def connect(self, slot):
                slot(self)

        class Reply:
            def __init__(self, _watcher):
                self.isError = lambda: not bus.has_file_manager
                self.error = mocker.Mock()

        mocker.patch.object(QtDBus, "QDBusPendingCallWatcher", Watcher)
        mocker.patch.object(QtDBus, "QDBusPendingReply", Reply)
        mocker.patch.object(QtDBus.QDBusConnection, "sessionBus", return_value=bus)
        return bus

    return _on


class TestOnLinux:
    @pytest.mark.parametrize("is_there", [True, False])
    def test_the_file_manager_is_asked(self, linux, opened, file, is_there):
        bus = linux(_Bus())

        FolderRevealer().show(file if is_there else file.with_name("gone.mp4"))

        (message,) = bus.asked
        assert message.service() == "org.freedesktop.FileManager1"
        assert message.member() == ("ShowItems" if is_there else "ShowFolders")
        opened.assert_not_called()

    @pytest.mark.parametrize(
        "bus", [_Bus(is_connected=False), _Bus(has_file_manager=False)]
    )
    def test_with_none_its_folder_is_opened(self, linux, opened, file, bus):
        linux(bus)

        FolderRevealer().show(file)

        (url,) = opened.call_args.args
        assert url.toLocalFile() == file.parent.as_posix()


def test_in_a_snap_a_folder_goes_through_xdg_open(system, started, opened, tmp_path):
    system("SNAP")

    show_in_folder.open_folder(tmp_path)

    started.assert_called_once_with("xdg-open", [str(tmp_path)])
    opened.assert_not_called()
