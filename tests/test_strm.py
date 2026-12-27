""".strm files, one link in a text file (#310): kept as they are, the link
read as the video loads, as Kodi and Jellyfin do. How a cell plays one:
TestOnAStrmFile in test_video_block_lists.py."""

import codecs
from pathlib import Path

import pytest

from gridplayer.models.media_list import ListItem
from gridplayer.models.video import Video
from gridplayer.utils.errors.strm_errors import NoLinkError, UnplayableLinkError
from gridplayer.utils.media_lists.item_info import plan
from gridplayer.utils.media_lists.media_import import expand_inputs, folder_list
from gridplayer.utils.media_lists.next_file import ScanRules, scan_folder
from gridplayer.utils.media_lists.strm import read_strm
from gridplayer.utils.url_resolve.url_resolve import resolve_url

LINK = "https://alist.example.com/d/movies/Some.Movie.mkv"


def _strm(folder, name, text, encoding="utf-8"):
    path = folder / name
    path.write_bytes(text.encode(encoding))
    return path


class TestTheLinkInIt:
    def test_a_link(self, tmp_path):
        assert read_strm(_strm(tmp_path, "a.strm", LINK + "\n")) == LINK

    def test_kodis_properties_are_passed_over(self, tmp_path):
        text = f"#KODIPROP:inputstream=inputstream.adaptive\n\n{LINK}\n"

        assert read_strm(_strm(tmp_path, "a.strm", text)) == LINK

    def test_the_first_of_more(self, tmp_path):
        # as Jellyfin and Emby play it: Kodi plays the others after it
        text = f"{LINK}\nhttps://example.com/other.mkv\n"

        assert read_strm(_strm(tmp_path, "a.strm", text)) == LINK

    def test_written_with_a_bom_and_windows_line_ends(self, tmp_path):
        path = tmp_path / "a.strm"
        path.write_bytes(codecs.BOM_UTF8 + f"{LINK}\r\n".encode())

        assert read_strm(path) == LINK

    def test_a_file(self, tmp_path):
        (tmp_path / "a.mkv").write_bytes(b"")

        assert (
            read_strm(_strm(tmp_path, "a.strm", "a.mkv"))
            == (tmp_path / "a.mkv").resolve()
        )

    def test_a_path_relative_to_it(self, tmp_path):
        (tmp_path / "films").mkdir()
        path = _strm(tmp_path / "films", "a.strm", "../video/a.mkv")

        assert read_strm(path) == (tmp_path / "video" / "a.mkv").resolve()

    @pytest.mark.parametrize("text", ["", "\n\n", "#KODIPROP:x=y\n"])
    def test_nothing_in_it(self, tmp_path, text):
        with pytest.raises(NoLinkError):
            read_strm(_strm(tmp_path, "a.strm", text))

    @pytest.mark.parametrize(
        "link",
        [
            "b.strm",
            "B.STRM",
            "list.m3u",
            "films",
            "https://example.com/tv.m3u",
            "https://www.youtube.com/playlist?list=PL0123456789",
            # Kodi's own, which only its add-ons play
            "plugin://plugin.video.x/?id=1",
        ],
    )
    def test_a_link_to_no_video(self, tmp_path, link):
        # Kodi won't play a list in a list either
        (tmp_path / "films").mkdir()

        with pytest.raises(UnplayableLinkError):
            read_strm(_strm(tmp_path, "a.strm", link))

    def test_gone(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            read_strm(tmp_path / "gone.strm")


class TestAdded:
    def test_as_the_file_unread(self, tmp_path):
        # nothing read until it plays: an empty one too
        path = _strm(tmp_path, "empty.strm", "")

        expanded = expand_inputs([path], ScanRules())

        assert [item.uri for item in expanded.groups] == [path]
        assert expanded.failed == ()

    def test_named_after_it(self, tmp_path):
        path = _strm(tmp_path, "Some Movie (2023).strm", LINK)

        assert ListItem(uri=path).uri_name == "Some Movie (2023)"
        assert Video(uri=path).uri_name == "Some Movie (2023)"


class TestInAFolder:
    @pytest.fixture
    def folder(self, tmp_path):
        (tmp_path / "a.mp4").write_bytes(b"")
        _strm(tmp_path, "b.strm", LINK)
        (tmp_path / "c.txt").write_bytes(b"")
        return tmp_path

    def test_on_its_list_as_themselves(self, folder):
        items = folder_list(folder, ScanRules()).items

        assert [item.uri for item in items] == [folder / "a.mp4", folder / "b.strm"]

    def test_a_cell_stepping_through_it_plays_them(self, folder):
        scan = scan_folder(folder, is_recursive=False)

        assert scan.files == (folder / "a.mp4", folder / "b.strm")


class TestLookedUp:
    """Get Info looks one up as what it links to: the item's own still,
    by its key."""

    def test_its_file_measured(self, tmp_path):
        (tmp_path / "film.mkv").write_bytes(b"")
        item = ListItem(uri=_strm(tmp_path, "film.strm", "film.mkv"))

        (planned,) = plan([item], is_missing_only=False).files

        assert planned.uri == (tmp_path / "film.mkv").resolve()
        assert planned.key == item.key

    def test_its_video_looked_up(self, tmp_path):
        url = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
        item = ListItem(uri=_strm(tmp_path, "film.strm", url))

        (planned,) = plan([item], is_missing_only=False).youtube

        assert planned.uri == url

    def test_not_one_with_nothing_to_play(self, tmp_path):
        item = ListItem(uri=_strm(tmp_path, "empty.strm", ""))

        assert plan([item], is_missing_only=False).count == 0


def test_a_stream_renewed_reads_it_again(tmp_path, mocker):
    # the proxy renews an expired link by the .strm file it came from
    strm = _strm(tmp_path, "film.strm", LINK)
    tried = mocker.patch(
        "gridplayer.utils.url_resolve.url_resolve._pick_resolvers", return_value=[]
    )

    resolve_url(str(strm))

    tried.assert_called_once_with(LINK)


def test_files_dropped_take_them():
    from gridplayer.utils.media_lists.files import _KNOWN_FILE_EXT

    assert Path("a.strm").suffix[1:] in _KNOWN_FILE_EXT
