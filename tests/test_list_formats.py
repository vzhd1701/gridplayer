"""The kinds of list file, by registry: which one a list is read as."""

from pathlib import Path

import pytest

from gridplayer.params.extensions import SUPPORTED_LIST_EXT
from gridplayer.utils.media_lists import list_formats
from gridplayer.utils.media_lists.files import _is_known_file_name
from gridplayer.utils.media_lists.list_files import (
    ReadList,
    is_list_file_name,
    looks_like_list,
    parse_list,
    read_list_file,
)

PLS = "[playlist]\nFile1=http://h/1\n"
XSPF = '<?xml version="1.0"?><playlist><trackList/></playlist>'
M3U = "#EXTM3U\nhttp://h/1\n"


@pytest.fixture
def registry(monkeypatch):
    """The registry, put back as it was once the test is done."""

    monkeypatch.setattr(list_formats, "_registry", dict(list_formats._registry))

    return list_formats


def _read_as(name):
    def parse(text, base_dir, progress=None):
        return ReadList(name=name, items=())

    return parse


class TestTheBuiltIns:
    def test_their_extensions_are_the_ones_known(self):
        assert list_formats.extensions() == SUPPORTED_LIST_EXT

    def test_in_the_order_their_starts_are_looked_at(self):
        assert [f.id for f in list_formats.registered()] == ["pls", "xspf", "m3u"]

    @pytest.mark.parametrize(
        ("extension", "kind"),
        [("pls", "pls"), ("xspf", "xspf"), ("m3u", "m3u"), ("m3u8", "m3u")],
    )
    def test_the_extension_says_first(self, extension, kind):
        # a PLS's start, in a file named otherwise
        assert list_formats.format_of(PLS, extension).id == kind

    @pytest.mark.parametrize(
        ("text", "kind"), [(PLS, "pls"), (XSPF, "xspf"), (M3U, "m3u")]
    )
    def test_without_a_known_extension_its_start_says(self, text, kind):
        assert list_formats.format_of("\n  " + text.upper(), "").id == kind

    def test_with_nothing_to_tell_it_by_it_is_a_plain_m3u(self):
        assert list_formats.format_of("a.mp4\nb.mkv\n", "txt").id == "m3u"
        assert list_formats.sniffed("a.mp4\nb.mkv\n") is None

    def test_a_start_further_than_it_is_told_by_is_not_looked_at(self):
        text = " " * 10 + "x" * list_formats.SNIFF_CHARS + "[playlist]"

        assert list_formats.sniffed(text) is None

    def test_which_say_their_text_is_utf8(self):
        assert list_formats.utf8_extensions() == {"m3u8", "xspf"}

    def test_each_read_by_its_own(self):
        assert parse_list(PLS, "", None).items[0].uri == "http://h/1"
        assert parse_list(M3U, "", None).items[0].uri == "http://h/1"
        assert parse_list(XSPF, "", None).items == ()


class TestOneMore:
    def test_read_by_its_extension(self, registry):
        registry.register("x", {"xls"}, lambda head: False, _read_as("X"), order=5)

        assert parse_list(M3U, "xls", None).name == "X"
        assert parse_list(M3U, "m3u", None).name is None

    def test_read_by_its_start(self, registry):
        registry.register(
            "x", {"xls"}, lambda head: head.startswith("#x"), _read_as("X"), order=5
        )

        assert parse_list("#X\n", "", None).name == "X"
        assert looks_like_list("#X\n")

    def test_a_start_two_kinds_take_goes_to_the_earlier(self, registry):
        registry.register(
            "early",
            {"a"},
            lambda head: head.startswith("<?xml"),
            _read_as("E"),
            order=5,
        )
        registry.register(
            "late",
            {"b"},
            lambda head: head.startswith("<?xml"),
            _read_as("L"),
            order=50,
        )

        assert parse_list(XSPF, "", None).name == "E"

    def test_its_files_are_taken(self, registry):
        assert not is_list_file_name("a.xls")
        assert not _is_known_file_name("a.xls")

        registry.register("x", {"xls"}, lambda head: False, _read_as("X"), order=5)

        assert is_list_file_name("a.XLS")
        assert _is_known_file_name("a.xls")

    def test_read_from_a_file_as_utf8_where_it_says(self, registry, tmp_path):
        seen = []

        def parse(text, base_dir, progress=None):
            seen.append(text)
            return ReadList(name=None, items=())

        registry.register(
            "x", {"xls"}, lambda head: False, parse, order=5, utf8_extensions={"xls"}
        )

        path = Path(tmp_path, "a.xls")
        # not UTF-8 throughout: read as it anyway, the bad byte replaced
        path.write_bytes("é".encode() + b"\xff")

        read_list_file(path)

        assert seen == ["é�"]

    def test_not_twice_by_one_id(self, registry):
        with pytest.raises(ValueError, match="registered already"):
            registry.register(
                "m3u", {"m3u"}, lambda head: False, _read_as("X"), order=1
            )
