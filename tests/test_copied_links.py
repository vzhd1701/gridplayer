"""The copied links plugin: what is taken for a link to a video, which of the
players open takes it, and when it's opened."""

import errno
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QMimeData, QObject, Qt, QUrl, pyqtSignal
from PyQt6.QtWidgets import QApplication

from gridplayer.plugins.copied_links import last_used as last_used_module
from gridplayer.plugins.copied_links import manager as manager_module
from gridplayer.plugins.copied_links import paths as paths_module
from gridplayer.plugins.copied_links import reader as reader_module
from gridplayer.plugins.copied_links.last_used import LastUsed
from gridplayer.plugins.copied_links.links import (
    clean_site,
    is_from_site,
    is_site,
    is_to_file,
    link_in,
)
from gridplayer.plugins.copied_links.manager import CopiedLinksManager
from gridplayer.plugins.copied_links.paths import is_on_network, path_in
from gridplayer.settings import Settings, default_value
from gridplayer.utils import held_file
from gridplayer.utils.held_file import HeldFile
from tests.support.managers import app_of
from tests.support.qt import AtOnce

SITES = default_value("copied_links/sites")
VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


class TestWhatIsALink:
    @pytest.mark.parametrize(
        ("text", "link"),
        [
            (VIDEO, VIDEO),
            (f"  {VIDEO}\r\n", VIDEO),
            ("rtsp://camera.local/1", "rtsp://camera.local/1"),
            (f"see {VIDEO}", None),
            (f"{VIDEO}\n{VIDEO}", None),
            ("youtube.com/watch?v=1", None),
            ("file:///C:/clip.mp4", None),
            ("C:\\clip.mp4", None),
            ("javascript:alert(1)", None),
            ("https://", None),
            ("https://[1/clip.mp4", None),
            ("https://example.com/" + "a" * 3000 + ".mp4", None),
            ("", None),
        ],
    )
    def test_only_when_it_is_all_that_was_copied(self, text, link):
        assert link_in(text) == link


class TestVideoFilesAndStreams:
    @pytest.mark.parametrize(
        "link",
        [
            "https://example.com/clip.mp4",
            "https://example.com/clip.MKV?token=1.2",
            "http://example.com/live/index.m3u8",
            "https://example.com/manifest.mpd",
            "rtsp://camera.local/1",
            "rtmp://example.com/live",
        ],
    )
    def test_a_link_to_a_video_or_a_stream_is_taken(self, link):
        assert is_to_file(link)

    @pytest.mark.parametrize(
        "link",
        [
            "https://example.com/",
            "https://example.com/photo.jpg",
            "https://example.com/song.mp3",
            "https://example.com/?file=clip.mp4",
            "https://example.com/main.ts",
            "https://example.com/mp4",
        ],
    )
    def test_any_other_link_is_not_taken(self, link):
        assert not is_to_file(link)


class TestVideoSites:
    @pytest.mark.parametrize(
        "link",
        [
            VIDEO,
            "https://youtu.be/dQw4w9WgXcQ",
            "https://M.YouTube.com/shorts/abc",
            "https://www.twitch.tv/somebody",
            "https://vimeo.com/76979871",
            "https://www.dailymotion.com/video/x8abcde",
            "https://vm.tiktok.com/abc",
            "https://kick.com/somebody",
            "https://www.bilibili.com/video/BV1xx411c7mD",
        ],
    )
    def test_a_link_to_a_video_on_a_site_is_taken(self, link):
        assert is_from_site(link, SITES)

    @pytest.mark.parametrize(
        "link",
        [
            "https://www.youtube.com/",
            "https://www.youtube.com",
            "https://notyoutube.com/watch",
            "https://youtube.com.example.com/watch",
            "https://example.com/youtube.com/watch",
            "https://www.bbc.co.uk/news/articles/c4g0000000eo",
            "https://github.com/vzhd1701/gridplayer/issues/353",
        ],
    )
    def test_any_other_link_of_a_site_is_not_taken(self, link):
        assert not is_from_site(link, SITES)

    @pytest.mark.parametrize(
        "sites",
        [
            "example.com",
            " other.org,Example.com ;",
            "other.org\nexample.com/videos",
            "https://www.example.com/videos/",
        ],
    )
    def test_however_they_are_typed(self, sites):
        assert is_from_site("https://example.com/videos/1", sites)

    @pytest.mark.parametrize("sites", ["", " , ", "https://", "example.com/video"])
    def test_no_such_site(self, sites):
        assert not is_from_site("https://example.com/videos/1", sites)


class TestWhichPlayerTakesIt:
    @pytest.fixture
    def players(self, tmp_path):
        players = [LastUsed(tmp_path / "players") for _ in range(2)]
        for player in players:
            player.start()
        yield players
        for player in players:
            player.stop()

    @staticmethod
    def _used_at(player, seconds):
        os.utime(player._file.path, (seconds, seconds))

    def test_the_one_used_last(self, players):
        first, second = players
        self._used_at(first, 100)
        self._used_at(second, 200)
        assert (first.is_this(), second.is_this()) == (False, True)

        first.used()
        assert (first.is_this(), second.is_this()) == (True, False)

    def test_the_other_once_it_is_closed(self, players):
        first, second = players
        self._used_at(first, 100)

        second.stop()

        assert first.is_this()

    def test_one_that_crashed_is_let_go_of(self, players, tmp_path):
        first, second = players
        second.stop()
        left = tmp_path / "players" / "left"
        left.touch()
        self._used_at(first, 100)

        assert first.is_this()
        assert not left.exists()

    def test_the_only_one_where_nothing_can_be_written(self, tmp_path):
        (tmp_path / "players").touch()
        player = LastUsed(tmp_path / "players")
        player.start()

        assert player.is_this()
        player.stop()

    def test_the_one_used_last_on_a_disk_that_takes_no_locks(
        self, tmp_path, monkeypatch
    ):
        def lock(_fd):
            raise OSError(errno.ENOLCK, "No locks available")

        monkeypatch.setattr(held_file, "_lock", lock)
        folder = tmp_path / "players"
        first, second = LastUsed(folder), LastUsed(folder)
        first.start()
        second.start()
        self._used_at(first, 100)
        self._used_at(second, 200)
        assert (first.is_this(), second.is_this()) == (False, True)

        first.used()
        assert (first.is_this(), second.is_this()) == (True, False)

        first.stop()
        assert second.is_this()

        second.stop()
        assert not list(folder.iterdir())

    @pytest.mark.parametrize("is_let_go_in_time", [True, False])
    def test_another_looked_at_its_file_as_it_was_made(
        self, players, tmp_path, monkeypatch, is_let_go_in_time
    ):
        """Held by the other for that moment, and then taken away."""

        monkeypatch.setattr(last_used_module, "HOLD_TIMEOUT_S", 0.3)
        # (made in the same instant as its file, they'd be as late as it)
        for player in players:
            self._used_at(player, 100)
        first, _second = players
        late = LastUsed(tmp_path / "players")
        looking = HeldFile(late._file.path)
        assert looking.try_hold()

        def look_away():
            looking.let_go(remove=True)

        if is_let_go_in_time:
            looking_away = threading.Timer(0.05, look_away)
            looking_away.start()
            late.start()
            looking_away.join()
        else:
            late.start()
            look_away()
            late.used()

        assert late.is_this()
        assert not first.is_this()
        late.stop()

    @pytest.mark.parametrize("error", [FileNotFoundError, PermissionError])
    def test_another_closing_as_it_is_looked_at(self, players, monkeypatch, error):
        """Held still, and its file gone or refused a moment later."""

        first, second = players
        self._used_at(first, 100)
        stat = Path.stat

        def stat_as_it_goes(path, **kwargs):
            if path == second._file.path:
                raise error
            return stat(path, **kwargs)

        monkeypatch.setattr(Path, "stat", stat_as_it_goes)
        monkeypatch.setattr(last_used_module, "is_held_elsewhere", lambda _path: True)

        assert first.is_this()

    def test_switched_off_it_is_not_held_by_being_used(self, players):
        first, second = players
        second.stop()

        second.used()

        assert first.is_this()

    def test_its_file_goes_with_it(self, tmp_path):
        player = LastUsed(tmp_path / "players")
        player.start()
        assert HeldFile(player._file.path).try_hold() is False

        player.stop()

        assert not list((tmp_path / "players").iterdir())


CLIP = "C:\\Clips\\a clip.mp4" if sys.platform == "win32" else "/clips/a clip.mp4"


def _data(text=None, files=()):
    data = QMimeData()
    if text is not None:
        data.setText(text)
    if files:
        data.setUrls([QUrl.fromLocalFile(file) for file in files])
    return data


class TestPaths:
    @pytest.mark.parametrize(
        "text", [CLIP, f'"{CLIP}"', f"'{CLIP}'\n", QUrl.fromLocalFile(CLIP).toString()]
    )
    def test_a_path_to_a_video_is_taken(self, text):
        assert path_in(_data(text)) == Path(CLIP)

    @pytest.mark.parametrize(
        "text",
        [
            "a clip.mp4",
            "Clips/clip.mp4",
            f"see {CLIP}",
            f"{CLIP}\n{CLIP}",
            CLIP.replace(".mp4", ".txt"),
            CLIP.replace(".mp4", ".ts"),
            CLIP.replace(".mp4", ""),
            VIDEO,
            '"',
            "",
        ],
    )
    def test_any_other_text_is_no_path(self, text):
        assert path_in(_data(text)) is None

    def test_files_copied_are_left(self):
        """On Linux their paths come as text too, on Windows Qt makes it up."""

        assert path_in(_data(files=[CLIP])) is None

    @pytest.mark.skipif(sys.platform == "win32", reason="no text with them there")
    def test_files_copied_with_their_paths_are_left(self):
        assert path_in(_data(CLIP, files=[CLIP])) is None

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows' own paths")
    @pytest.mark.parametrize(
        ("path", "is_network"),
        [
            ("C:\\clip.mp4", False),
            ("\\\\?\\C:\\clip.mp4", False),
            ("Z:\\clip.mp4", True),
            ("\\\\server\\share\\clip.mp4", True),
            ("//server/share/clip.mp4", True),
            ("\\\\?\\UNC\\server\\share\\clip.mp4", True),
        ],
    )
    def test_on_the_network_on_windows(self, monkeypatch, path, is_network):
        kernel32 = SimpleNamespace(
            GetDriveTypeW=lambda root: {"C:\\": 3, "Z:\\": 4}[root]
        )
        monkeypatch.setattr(
            paths_module.ctypes, "windll", SimpleNamespace(kernel32=kernel32)
        )

        assert is_on_network(Path(path)) is is_network

    @pytest.mark.skipif(sys.platform == "win32", reason="folders, not drives")
    @pytest.mark.parametrize(
        ("path", "is_network"),
        [
            ("/home/me/clip.mp4", False),
            ("/mnt/nas/clips/clip.mp4", True),
            # a disk here, but got to through what is there
            ("/mnt/nas/usb/clip.mp4", True),
            ("/mnt/nas2/clip.mp4", False),
        ],
    )
    def test_on_the_network_by_what_is_mounted(self, monkeypatch, path, is_network):
        kinds = {"/": "ext4", "/mnt/nas": "cifs", "/mnt/nas/usb": "exfat"}
        for name in ("_mounted_linux", "_mounted_macos"):
            monkeypatch.setattr(paths_module, name, lambda: kinds)

        assert is_on_network(Path(path)) is is_network

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows' own paths")
    @pytest.mark.parametrize(
        ("path", "is_network"),
        [
            ("C:\\nas\\clip.mp4", True),
            ("C:\\clips\\..\\nas\\clip.mp4", True),
            # the folder the link is in
            ("C:\\nas\\..\\clip.mp4", False),
            ("C:\\disk\\clip.mp4", False),
            ("C:\\circle\\clip.mp4", True),
        ],
    )
    def test_by_a_link_on_windows(self, monkeypatch, path, is_network):
        links = {
            "C:\\nas": "\\\\?\\UNC\\server\\share",
            "C:\\disk": "\\\\?\\Volume{1b3b1146-4076-11e1-84aa-806e6f6e6963}\\",
            "C:\\circle": "C:\\circle",
        }

        def readlink(at):
            if str(at) not in links:
                raise OSError
            return links[str(at)]

        kernel32 = SimpleNamespace(GetDriveTypeW=lambda _root: 3)
        monkeypatch.setattr(
            paths_module.ctypes, "windll", SimpleNamespace(kernel32=kernel32)
        )
        monkeypatch.setattr(paths_module.os, "readlink", readlink)

        assert is_on_network(Path(path)) is is_network

    @pytest.mark.skipif(sys.platform == "win32", reason="folders, not drives")
    @pytest.mark.parametrize(
        ("path", "is_network"),
        [
            ("here/clip.mp4", False),
            ("here/../nas/clip.mp4", True),
            ("link/clip.mp4", True),
            ("clip.mp4", True),
            ("inner/../clip.mp4", False),
            ("circle/clip.mp4", True),
            ("auto/some.host/share/clip.mp4", True),
        ],
    )
    def test_by_a_link(self, monkeypatch, tmp_path, path, is_network):
        root = tmp_path.resolve()
        for folder in ("here/deep", "nas", "auto"):
            (root / folder).mkdir(parents=True)
        (root / "link").symlink_to("here/../nas")
        (root / "clip.mp4").symlink_to(root / "nas/clip.mp4")
        # over where it leads: here, not the folder it is in
        (root / "inner").symlink_to("here/deep")
        (root / "circle").symlink_to("circle")

        kinds = {"/": "ext4", str(root / "nas"): "cifs", str(root / "auto"): "autofs"}
        for name in ("_mounted_linux", "_mounted_macos"):
            monkeypatch.setattr(paths_module, name, lambda: kinds)

        assert is_on_network(root / path) is is_network

    @pytest.mark.skipif(sys.platform == "win32", reason="nothing is mounted there")
    def test_what_is_mounted_is_read(self):
        kinds = (
            paths_module._mounted_macos()
            if sys.platform == "darwin"
            else paths_module._mounted_linux()
        )

        assert "/" in kinds


class TestTheListOfSites:
    @pytest.mark.parametrize(
        ("typed", "kept"),
        [
            ("Example.com", "example.com"),
            ("www.example.com/", "example.com"),
            ("example.com/Videos/", "example.com/Videos"),
            ("example.com:8080", "example.com"),
            ("https://www.youtube.com/watch?v=1", "youtube.com"),
            ("https://example.com/videos/1", "example.com"),
            ("example.com?a=b", "example.com"),
            ("youtube", "youtube"),
            ("https://", ""),
        ],
    )
    def test_kept_as_the_site_itself(self, typed, kept):
        assert clean_site(typed) == kept

    @pytest.mark.parametrize("site", ["example.com", "a.b-c.co.uk/videos", "пример.рф"])
    def test_right(self, site):
        assert is_site(site)

    @pytest.mark.parametrize("site", ["youtube", "example.", "a b.com", "/videos"])
    def test_wrong(self, site):
        assert not is_site(site)

    def test_the_first_ones_are_right(self):
        assert all(is_site(s) and clean_site(s) == s for s in SITES.split(", "))


def _come_back():
    QApplication.instance().applicationStateChanged.emit(
        Qt.ApplicationState.ApplicationActive
    )


class _Clipboard(QObject):
    dataChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.data = QMimeData()
        self.is_own = False
        self.reads_held = 0
        # what is there meanwhile
        self.held = QMimeData()

    def copy(self, text):
        self.data = QMimeData()
        if text is not None:
            self.data.setText(text)
        self.dataChanged.emit()

    def mimeData(self):
        if self.reads_held:
            self.reads_held -= 1
            return self.held
        return self.data

    def ownsClipboard(self):
        return self.is_own


class TestTheManager:
    @pytest.fixture
    def platform(self, monkeypatch):
        def on(name):
            monkeypatch.setattr(
                manager_module.QApplication, "platformName", staticmethod(lambda: name)
            )

        on("windows")
        return on

    @pytest.fixture
    def opened(self):
        return []

    @pytest.fixture
    def manager(self, tmp_path, monkeypatch, platform, opened):
        monkeypatch.setenv("GP_USER_DATA_DIR", str(tmp_path))
        monkeypatch.setattr(manager_module, "OffThread", AtOnce)
        ctx = SimpleNamespace(video_blocks=SimpleNamespace(videos=[]))
        manager = CopiedLinksManager(
            context=ctx, app=app_of(add_videos={"add_media": opened.extend})
        )
        manager._reader._clipboard = _Clipboard()
        manager.start()
        yield manager
        manager.stop()

    def test_its_file_is_let_go_of_where_it_failed_as_it_started(
        self, manager, monkeypatch
    ):
        ctx = SimpleNamespace(video_blocks=SimpleNamespace(videos=[]))
        failed = CopiedLinksManager(context=ctx, app=app_of())
        monkeypatch.setattr(failed._reader, "start", lambda: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            failed.start()
        assert failed._last_used._file.is_held

        # the reader has nothing to disconnect; the plugin guard takes the error
        with pytest.raises(TypeError):
            failed.stop()

        assert not failed._last_used._file.is_held
        assert not failed._last_used._file.path.exists()

    @staticmethod
    def _copy(manager, text):
        """Copied, and the wait to read it over."""

        manager._reader._clipboard.copy(text)
        TestTheManager._read_it(manager)

    @staticmethod
    def _read_it(manager):
        reader = manager._reader
        while reader._timer.isActive():
            reader._timer.stop()
            reader._timer.timeout.emit()

    def test_a_link_copied_is_opened(self, manager, opened):
        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_copied_in_a_few_goes_it_is_opened_once(self, manager, opened):
        manager._reader._clipboard.copy(VIDEO)
        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_a_link_copied_as_a_link(self, manager, opened):
        manager._reader._clipboard.data.setUrls([QUrl(VIDEO)])
        manager._reader._heard()
        manager._reader._read()

        assert opened == [VIDEO]

    def test_what_is_no_video_is_left(self, manager, opened):
        self._copy(manager, "https://example.com/news")
        self._copy(manager, "some text")

        assert opened == []

    def test_one_open_already_is_left(self, manager, opened):
        manager._ctx.video_blocks.videos = [SimpleNamespace(uri=VIDEO)]

        self._copy(manager, VIDEO)

        assert opened == []

    def test_one_copied_here_is_left(self, manager, opened):
        manager._reader._clipboard.is_own = True

        self._copy(manager, VIDEO)

        assert opened == []

    def test_one_for_a_dialog_is_left(self, manager, opened, monkeypatch):
        monkeypatch.setattr(
            manager_module.QApplication, "activeModalWidget", staticmethod(object)
        )

        self._copy(manager, VIDEO)

        assert opened == []

    def test_left_to_the_player_used_last_unread(self, manager, opened, monkeypatch):
        monkeypatch.setattr(manager._last_used, "is_this", lambda: False)
        manager._reader._clipboard.reads_held = 1

        self._copy(manager, VIDEO)

        assert opened == []
        assert manager._reader._clipboard.reads_held == 1

    def test_read_again_while_another_program_holds_it(self, manager, opened):
        manager._reader._clipboard.reads_held = 2

        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_read_again_while_its_text_is_held(self, manager, opened):
        manager._reader._clipboard.held.setText("")
        manager._reader._clipboard.reads_held = 2

        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_text_held_for_good_is_given_up_on(self, manager, opened):
        manager._reader._clipboard.reads_held = 100

        self._copy(manager, VIDEO)

        assert opened == []
        assert manager._reader._clipboard.reads_held == 100 - reader_module.READS

    def test_not_while_it_is_unticked_in_the_menu(self, manager, opened):
        manager.toggle_watching()
        assert not manager.is_watching()
        self._copy(manager, VIDEO)

        manager.toggle_watching()
        assert opened == []
        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_unticked_it_leaves_them_to_another_player(self, manager, tmp_path):
        other = LastUsed(tmp_path / "copied_links")
        other.start()
        os.utime(other._file.path, (1, 1))
        assert not other.is_this()

        manager.toggle_watching()
        # come back to, it is still none of its business
        _come_back()
        assert other.is_this()

        manager.toggle_watching()
        assert not other.is_this()
        other.stop()

    @pytest.mark.parametrize(
        "link", [f"{VIDEO}&list=PL1&index=2", "https://youtu.be/dQw4w9WgXcQ?list=PL1"]
    )
    def test_one_in_a_playlist_is_opened_by_itself(self, manager, opened, link):
        """With no question, which would hold up those copied after it."""

        self._copy(manager, link)

        assert opened == [VIDEO]

    def test_a_playlist_is_opened_as_one(self, manager, opened):
        link = "https://www.youtube.com/playlist?list=PL1"

        self._copy(manager, link)

        assert opened == [link]

    @pytest.mark.parametrize(
        ("setting", "left", "taken"),
        [
            ("copied_links/files", "https://example.com/clip.mp4", VIDEO),
            ("copied_links/from_sites", VIDEO, "https://example.com/clip.mp4"),
        ],
    )
    def test_each_kind_can_be_switched_off(self, manager, opened, setting, left, taken):
        Settings().set(setting, False)

        self._copy(manager, left)
        self._copy(manager, taken)

        assert opened == [taken]

    @pytest.fixture
    def clip(self, tmp_path):
        clip = tmp_path / "a clip.mp4"
        clip.touch()
        return clip

    def test_a_path_only_once_it_is_switched_on(self, manager, opened, clip):
        self._copy(manager, str(clip))
        assert opened == []

        Settings().set("copied_links/paths", True)
        self._copy(manager, f'"{clip}"')
        assert opened == [clip]

    def test_a_path_to_nothing_is_left(self, manager, opened, clip):
        Settings().set("copied_links/paths", True)

        self._copy(manager, str(clip.with_name("other.mp4")))

        assert opened == []

    @pytest.mark.parametrize("is_network_too", [False, True])
    def test_a_path_on_the_network(
        self, manager, opened, clip, monkeypatch, is_network_too
    ):
        monkeypatch.setattr(manager_module, "is_on_network", lambda path: True)
        Settings().set("copied_links/paths", True)
        Settings().set("copied_links/network_paths", is_network_too)

        self._copy(manager, str(clip))

        assert opened == ([clip] if is_network_too else [])

    def test_a_path_found_after_something_else_was_copied(self, manager, opened, clip):
        Settings().set("copied_links/paths", True)

        manager._look_for(clip)
        assert opened == [clip]

        manager._looked_for = clip
        manager._reader._clipboard.copy("text")
        manager._open_found("copied path", clip, None)

        assert opened == [clip]

    def test_a_path_that_cannot_be_looked_at_is_left(
        self, manager, opened, clip, monkeypatch
    ):
        monkeypatch.setattr(manager_module, "is_on_network", lambda path: 1 / 0)
        Settings().set("copied_links/paths", True)

        self._copy(manager, str(clip))

        assert opened == []

    def test_a_path_open_already(self, manager, opened, clip):
        Settings().set("copied_links/paths", True)
        manager._ctx.video_blocks.videos = [SimpleNamespace(uri=clip)]

        self._copy(manager, str(clip))

        assert opened == []

    def test_a_site_added(self, manager, opened):
        Settings().set("copied_links/sites", "example.com")

        self._copy(manager, "https://example.com/news")
        self._copy(manager, VIDEO)

        assert opened == ["https://example.com/news"]

    def test_on_wayland_only_what_is_new_since_it_was_told(
        self, manager, opened, platform
    ):
        """It is told of what is there each time the player is come back to."""

        platform("wayland")
        # there before the player was started
        self._copy(manager, "https://example.com/old.mp4")
        assert opened == []

        self._copy(manager, VIDEO)
        self._copy(manager, VIDEO)
        assert opened == [VIDEO]

    def test_on_wayland_the_first_one_too_if_nothing_was_there(
        self, manager, opened, platform
    ):
        """Nothing being there isn't told of, for all that is known."""

        platform("wayland")
        _come_back()
        self._read_it(manager)

        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_on_wayland_one_opened_is_left_after_nothing_was_there(
        self, manager, opened, platform
    ):
        """A clipboard manager puts it back once the browser is closed."""

        platform("wayland")
        self._copy(manager, "text")
        self._copy(manager, VIDEO)

        self._copy(manager, None)
        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    @pytest.mark.parametrize("before", ["text", None])
    def test_on_wayland_one_that_did_not_come_is_opened_the_next_time(
        self, manager, opened, platform, before
    ):
        """The program it was copied in didn't answer: Qt gives an empty text."""

        platform("wayland")
        self._copy(manager, before)

        self._copy(manager, "")
        assert opened == []
        self._copy(manager, VIDEO)
        assert opened == [VIDEO]

    def test_on_wayland_what_was_there_did_not_come_at_first(
        self, manager, opened, platform
    ):
        platform("wayland")
        self._copy(manager, "")

        self._copy(manager, VIDEO)

        assert opened == []

    def test_on_wayland_one_opened_is_left_after_it_did_not_come(
        self, manager, opened, platform
    ):
        platform("wayland")
        self._copy(manager, "text")
        self._copy(manager, VIDEO)

        self._copy(manager, "")
        self._copy(manager, VIDEO)

        assert opened == [VIDEO]

    def test_on_wayland_it_is_read_once(self, manager, opened, platform):
        platform("wayland")
        manager._reader._clipboard.reads_held = 100

        self._copy(manager, VIDEO)

        assert manager._reader._clipboard.reads_held == 99

    def test_on_wayland_one_for_a_dialog_is_left_for_good(
        self, manager, opened, platform, monkeypatch
    ):
        platform("wayland")
        self._copy(manager, "text")
        with monkeypatch.context() as patch:
            patch.setattr(
                manager_module.QApplication, "activeModalWidget", staticmethod(object)
            )
            self._copy(manager, VIDEO)

        self._copy(manager, VIDEO)

        assert opened == []

    def test_on_macos_only_as_it_is_come_back_to(self, manager, opened, platform):
        """Told of one while in the player, it was copied there."""

        platform("cocoa")
        self._copy(manager, VIDEO)
        assert opened == []

        _come_back()
        self._copy(manager, VIDEO)
        assert opened == [VIDEO]

    @pytest.fixture
    def clock(self, monkeypatch):
        clock = SimpleNamespace(now=1000.0)
        monkeypatch.setattr(
            reader_module, "time", SimpleNamespace(monotonic=lambda: clock.now)
        )
        return clock

    def test_on_macos_read_late_it_is_still_one_copied_elsewhere(
        self, manager, opened, platform, clock
    ):
        """The player was busy as it was come back to."""

        platform("cocoa")
        # in the order macOS has them come
        manager._reader._clipboard.copy(VIDEO)
        _come_back()

        clock.now += 5
        self._read_it(manager)

        assert opened == [VIDEO]

    def test_on_macos_copied_here_soon_after_coming_back_it_is_left(
        self, manager, opened, platform, clock
    ):
        platform("cocoa")
        _come_back()

        clock.now += 0.5
        self._copy(manager, VIDEO)

        assert opened == []

    def test_on_wayland_a_path_is_looked_for_still_if_come_back_to_again(
        self, manager, opened, platform, clip
    ):
        platform("wayland")
        self._copy(manager, "text")
        self._copy(manager, str(clip))
        manager._looked_for = clip

        _come_back()
        self._copy(manager, str(clip))
        manager._open_found("copied path", clip, None)

        assert opened == [clip]

    def test_on_wayland_a_path_found_after_something_else_was_copied(
        self, manager, opened, platform, clip
    ):
        platform("wayland")
        self._copy(manager, str(clip))
        manager._looked_for = clip

        self._copy(manager, "text")
        manager._open_found("copied path", clip, None)

        assert opened == []

    def test_on_wayland_one_copied_again_after_a_picture_is_opened(
        self, manager, opened, platform
    ):
        platform("wayland")
        self._copy(manager, "text")
        self._copy(manager, VIDEO)

        manager._reader._clipboard.data = QMimeData()
        manager._reader._clipboard.data.setData("image/png", b"png")
        manager._reader._clipboard.dataChanged.emit()
        self._read_it(manager)
        self._copy(manager, VIDEO)

        assert opened == [VIDEO, VIDEO]

    def test_come_back_to_it_is_the_one_used_last(self, manager, tmp_path):
        other = LastUsed(tmp_path / "copied_links")
        other.start()
        os.utime(manager._last_used._file.path, (1, 1))
        assert not manager._last_used.is_this()

        _come_back()

        assert manager._last_used.is_this()
        other.stop()
