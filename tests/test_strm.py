""".strm files, one link in a text file, opened as the link in them (#310)."""

import codecs

import pytest

from gridplayer.utils.media_import import expand_inputs, folder_list
from gridplayer.utils.next_file import ScanRules, scan_folder
from gridplayer.utils.strm import strm_link

LINK = "https://alist.example.com/d/movies/Some.Movie.mkv"


def _seen(items):
    # each item has a key of its own besides
    return [(item.uri, item.title) for item in items]


def _strm(folder, name, text, encoding="utf-8"):
    path = folder / name
    path.write_bytes(text.encode(encoding))
    return path


class TestTheLinkInIt:
    def test_a_link(self, tmp_path):
        assert strm_link(_strm(tmp_path, "a.strm", LINK + "\n")) == LINK

    def test_kodis_properties_are_passed_over(self, tmp_path):
        text = f"#KODIPROP:inputstream=inputstream.adaptive\n\n{LINK}\n"

        assert strm_link(_strm(tmp_path, "a.strm", text)) == LINK

    def test_written_with_a_bom_and_windows_line_ends(self, tmp_path):
        path = tmp_path / "a.strm"
        path.write_bytes(codecs.BOM_UTF8 + f"{LINK}\r\n".encode())

        assert strm_link(path) == LINK

    def test_a_path_relative_to_it(self, tmp_path):
        (tmp_path / "films").mkdir()
        path = _strm(tmp_path / "films", "a.strm", "../video/a.mkv")

        assert strm_link(path) == (tmp_path / "video" / "a.mkv").resolve()

    @pytest.mark.parametrize(
        "text", ["", "\n\n", "#KODIPROP:x=y\n", "plugin://plugin.video.x/?id=1"]
    )
    def test_nothing_there_is_playing(self, tmp_path, text):
        assert strm_link(_strm(tmp_path, "a.strm", text)) is None


class TestOpened:
    def test_as_the_link_named_after_the_file(self, tmp_path):
        path = _strm(tmp_path, "Some Movie (2023).strm", LINK)

        expanded = expand_inputs([path], ScanRules())

        assert _seen(expanded.groups) == [(LINK, "Some Movie (2023)")]
        assert expanded.failed == ()

    def test_one_with_no_link_is_said_to_have_failed(self, tmp_path):
        path = _strm(tmp_path, "empty.strm", "")

        expanded = expand_inputs([path], ScanRules())

        assert expanded.groups == ()
        assert [where for where, _ in expanded.failed] == [str(path)]

    def test_any_case_of_the_extension(self, tmp_path):
        path = _strm(tmp_path, "A.STRM", LINK)

        assert expand_inputs([path], ScanRules()).groups[0].uri == LINK


class TestInAFolder:
    @pytest.fixture
    def folder(self, tmp_path):
        (tmp_path / "a.mp4").write_bytes(b"")
        _strm(tmp_path, "b.strm", LINK)
        _strm(tmp_path, "c.strm", "")
        return tmp_path

    def test_read_as_a_list_they_are_their_links(self, folder):
        items = folder_list(folder, ScanRules()).items

        assert _seen(items) == [
            (folder / "a.mp4", None),
            (LINK, "b"),
            # none in it: on the list, to be passed over
            (folder / "c.strm", None),
        ]

    def test_a_cell_stepping_through_the_folder_passes_them_over(self, folder):
        scan = scan_folder(folder, is_recursive=False)

        assert scan.files == (folder / "a.mp4",)


class TestALinkToAList:
    def test_read_as_the_list(self, tmp_path):
        (tmp_path / "a.mp4").write_bytes(b"")
        (tmp_path / "b.mp4").write_bytes(b"")
        (tmp_path / "two.m3u").write_bytes(b"a.mp4\nb.mp4\n")
        path = _strm(tmp_path, "list.strm", "two.m3u")

        (group,) = expand_inputs([path], ScanRules()).groups

        assert [item.uri for item in group.items] == [
            (tmp_path / "a.mp4").resolve(),
            (tmp_path / "b.mp4").resolve(),
        ]

    def test_a_folder_read_as_the_folder(self, tmp_path):
        (tmp_path / "films").mkdir()
        (tmp_path / "films" / "a.mp4").write_bytes(b"")
        path = _strm(tmp_path, "films.strm", "films")

        (group,) = expand_inputs([path], ScanRules()).groups

        assert [item.uri.name for item in group.items] == ["a.mp4"]


def test_one_that_cannot_be_read_says_why(tmp_path):
    # a folder named as one: opening it fails as an unreadable file does
    path = tmp_path / "locked.strm"
    path.mkdir()

    from gridplayer.utils.media_import import _expand_strm

    class _Expanding:
        groups = []
        failed = []

    expanding = _Expanding()
    _expand_strm(path, ScanRules(), None, None, expanding)

    ((where, why),) = expanding.failed
    assert where == str(path)
    assert why != "no link in it"


def test_reading_a_folders_strm_files_can_be_stopped(tmp_path):
    from gridplayer.utils.list_progress import ReadingEnough
    from gridplayer.utils.media_import import STRM_PROGRESS_EVERY

    for n in range(STRM_PROGRESS_EVERY * 3):
        _strm(tmp_path, f"{n:03}.strm", LINK)

    told = []

    def progress(what, count, *_):
        told.append(what)
        if what == "items":
            raise ReadingEnough

    items = folder_list(tmp_path, ScanRules(), progress=progress).items

    assert len(items) == STRM_PROGRESS_EVERY
    assert "items" in told


def test_the_videos_of_a_folder_kept_when_its_strm_files_stop_being_read(tmp_path):
    # they take no reading: only the .strm files left are left out
    from gridplayer.utils.list_progress import ReadingEnough
    from gridplayer.utils.media_import import STRM_PROGRESS_EVERY

    for n in range(STRM_PROGRESS_EVERY * 2):
        _strm(tmp_path, f"a{n:03}.strm", LINK)
    (tmp_path / "b.mp4").write_bytes(b"")

    def progress(what, *_):
        if what == "items":
            raise ReadingEnough

    items = folder_list(tmp_path, ScanRules(), progress=progress).items

    assert len(items) == STRM_PROGRESS_EVERY + 1
    assert items[-1].uri == tmp_path / "b.mp4"


class TestALinkToAnotherStrm:
    def test_opened_said_why_it_fails(self, tmp_path):
        _strm(tmp_path, "b.strm", LINK)
        path = _strm(tmp_path, "a.strm", "b.strm")

        expanded = expand_inputs([path], ScanRules())

        assert expanded.groups == ()
        assert expanded.failed == ((str(path), "it links to another .strm file"),)

    def test_in_a_folder_left_a_file_to_be_passed_over(self, tmp_path):
        _strm(tmp_path, "b.strm", LINK)
        _strm(tmp_path, "a.strm", "b.strm")

        items = folder_list(tmp_path, ScanRules()).items

        assert _seen(items) == [(tmp_path / "a.strm", None), (LINK, "b")]
