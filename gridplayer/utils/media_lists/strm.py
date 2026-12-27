"""A .strm file: one link in a text file, nothing else.

Kodi made them up, and Jellyfin, Emby and Plex took them on: put in a
library folder as a film, one plays from the link in it, a stream or a file
on a cloud drive that the library can't scan. A whole library may be made
of them.

A cell keeps the .strm file, as Kodi's and Jellyfin's libraries do, and
reads the link in it each time it loads the video: a library rewrites
them as links change, and a link of a cloud drive expires. The saved
playlist, the recent list and a list of a folder have the file too.

As in Jellyfin and Emby, the first link is the one played: Kodi plays any
others after it, as a list.
"""

from pathlib import Path
from typing import TypeGuard

from gridplayer.models.media_list import is_strm_file_name
from gridplayer.utils.media_lists.list_files import (
    decode_list_text,
    entry_uri,
    is_list_path,
)
from gridplayer.utils.media_lists.media_import import is_list_url
from gridplayer.utils.media_lists.web_lists import is_web_list_url

# far more than a link takes: a file larger than that is read only so far
MAX_STRM_BYTES = 64 * 1024


class StrmError(Exception):
    """A .strm file read, with nothing in it to play."""


class NoLinkError(StrmError):
    """Nothing but blank lines and comments in it."""


class UnplayableLinkError(StrmError):
    """A link to a list, a folder or another .strm file, which Kodi doesn't
    play either, or of a kind no player takes, as Kodi's plugin:// is."""


def is_strm_file(uri: Path | str) -> TypeGuard[Path]:
    return isinstance(uri, Path) and is_strm_file_name(uri.name)


def _first_line(path: Path) -> str | None:
    """The first line of a .strm file that is not blank or a comment
    (Kodi's #KODIPROP lines): its link. Raises OSError where it cannot be
    read."""

    with path.open("rb") as strm_file:
        data = strm_file.read(MAX_STRM_BYTES)

    for line in decode_list_text(data, is_utf8=True).splitlines():
        line = line.strip()

        if line and not line.startswith("#"):
            return line

    return None


def read_strm(path: Path) -> Path | str:
    """The video to play for a .strm file, read as it is loaded: on a
    network share, off the interface thread. A path in it written
    relative to the file is where the file is.

    Raises OSError where it cannot be read, NoLinkError or
    UnplayableLinkError where it has nothing to play.
    """

    line = _first_line(path)

    if line is None:
        raise NoLinkError(f"No link in {path}")

    link = entry_uri(line, path.parent)

    if link is None or not _is_a_video(link):
        raise UnplayableLinkError(f"{path} links to {line}")

    return link


def _is_a_video(link: Path | str) -> bool:
    if isinstance(link, str):
        return not (is_list_url(link) or is_web_list_url(link))

    return not (is_strm_file_name(link.name) or is_list_path(link))
