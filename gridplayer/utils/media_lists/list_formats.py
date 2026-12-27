"""The kinds of list file read, by id: M3U, PLS and XSPF.

A list is read as the kind its extension names, else as the kind its start
looks like, else as a plain M3U, a list of lines. Each kind says what its
start looks like by the first 512 characters of its text, stripped of space
and in lower case.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from gridplayer.params.extensions import (
    SUPPORTED_M3U_EXT,
    SUPPORTED_PLS_EXT,
    SUPPORTED_XSPF_EXT,
)

if TYPE_CHECKING:
    from pathlib import Path

    from gridplayer.utils.media_lists.list_files import ReadList

# how much of the start a kind is told by
SNIFF_CHARS = 512

# where neither the extension nor the start tells
_FALLBACK = "m3u"


@dataclass(frozen=True)
class ListFormat:
    id: str
    extensions: frozenset[str]
    # whether a list's start, as above, is this kind's
    sniff: Callable[[str], bool]
    # (text, the folder the list is in or None, progress) -> ReadList
    parse: Callable[..., "ReadList"]
    # the order the starts are looked at in
    order: int
    # extensions that say the text is UTF-8, whatever else it could be
    utf8_extensions: frozenset[str] = frozenset()


_registry: dict[str, ListFormat] = {}


def register(
    format_id: str,
    extensions: Iterable[str],
    sniff: Callable[[str], bool],
    parse: Callable[..., "ReadList"],
    *,
    order: int,
    utf8_extensions: Iterable[str] = (),
) -> None:
    if format_id in _registry:
        raise ValueError(f"A list format {format_id!r} is registered already")

    _registry[format_id] = ListFormat(
        format_id,
        frozenset(extensions),
        sniff,
        parse,
        order,
        frozenset(utf8_extensions),
    )


def registered() -> list[ListFormat]:
    return sorted(_registry.values(), key=lambda list_format: list_format.order)


def extensions() -> frozenset[str]:
    """Every extension a list file is known by."""

    return frozenset().union(*(f.extensions for f in _registry.values()))


def utf8_extensions() -> frozenset[str]:
    return frozenset().union(*(f.utf8_extensions for f in _registry.values()))


def head_of(text: str) -> str:
    return text.lstrip()[:SNIFF_CHARS].lower()


def sniffed(text: str) -> ListFormat | None:
    """The kind a list's start looks like, if any."""

    head = head_of(text)

    for list_format in registered():
        if list_format.sniff(head):
            return list_format

    return None


def format_of(text: str, extension: str) -> ListFormat:
    for list_format in registered():
        if extension in list_format.extensions:
            return list_format

    return sniffed(text) or _registry[_FALLBACK]


def _parse_m3u(
    text: str, base_dir: "Path | None", progress: Callable[..., None] | None = None
) -> "ReadList":
    from gridplayer.utils.media_lists.list_files import parse_m3u

    return parse_m3u(text, base_dir, progress)


def _parse_pls(
    text: str, base_dir: "Path | None", progress: Callable[..., None] | None = None
) -> "ReadList":
    from gridplayer.utils.media_lists.list_files import parse_pls

    return parse_pls(text, base_dir)


def _parse_xspf(
    text: str, base_dir: "Path | None", progress: Callable[..., None] | None = None
) -> "ReadList":
    from gridplayer.utils.media_lists.list_files import parse_xspf

    return parse_xspf(text, base_dir)


register(
    "pls",
    SUPPORTED_PLS_EXT,
    lambda head: head.startswith("[playlist]"),
    _parse_pls,
    order=10,
)
register(
    "xspf",
    SUPPORTED_XSPF_EXT,
    lambda head: head.startswith(("<?xml", "<playlist")),
    _parse_xspf,
    order=20,
    utf8_extensions={"xspf"},
)
register(
    "m3u",
    SUPPORTED_M3U_EXT,
    lambda head: head.startswith("#extm3u"),
    _parse_m3u,
    order=30,
    utf8_extensions={"m3u8"},
)
