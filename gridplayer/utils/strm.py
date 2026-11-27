"""A .strm file: one link in a text file, nothing else.

Kodi made them up, and Jellyfin, Emby and Plex took them on: put in a
library folder as a film, one plays from the link in it, a stream or a file
on a cloud drive that the library can't scan. A whole library may be made
of them.

One opened, dropped or found in a folder is taken as the link in it, and
named after the file.
"""

import logging
from pathlib import Path

from gridplayer.models.media_list import ListItem
from gridplayer.params.extensions import SUPPORTED_STRM_EXT
from gridplayer.utils.list_files import decode_list_text, entry_uri

_log = logging.getLogger(__name__)

# far more than a link takes: a file larger than that is read only so far
MAX_STRM_BYTES = 64 * 1024


def is_strm_file_name(name: str) -> bool:
    _, dot, extension = name.rpartition(".")

    return bool(dot) and extension.lower() in SUPPORTED_STRM_EXT


def strm_link(path: Path) -> Path | str | None:
    """The link a .strm file holds: its first line that is not blank or a
    comment (Kodi's #KODIPROP lines). A path in it written relative to the
    file is where the file is. None where it holds nothing there is playing.

    Raises OSError where it cannot be read.
    """

    with path.open("rb") as strm_file:
        data = strm_file.read(MAX_STRM_BYTES)

    for line in decode_list_text(data, is_utf8=True).splitlines():
        line = line.strip()

        if line and not line.startswith("#"):
            return entry_uri(line, path.parent)

    return None


def is_strm_link(link: Path | str) -> bool:
    """A link to another .strm file, which no player can play: Kodi
    doesn't follow one either."""

    return isinstance(link, Path) and is_strm_file_name(link.name)


def strm_item(path: Path) -> ListItem | None:
    """What a .strm file is played as: the link in it, named after the file.
    None where it cannot be read or holds no link to play."""

    try:
        link = strm_link(path)
    except OSError as e:
        _log.error(f"Failed to read {path}: {e}")
        return None

    if link is None or is_strm_link(link):
        return None

    return ListItem(uri=link, title=path.stem)
