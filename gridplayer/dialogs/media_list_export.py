"""A list written to a file for other players."""

from pathlib import Path

from PyQt6.QtWidgets import QFileDialog, QWidget

from gridplayer.models.media_list import MediaList
from gridplayer.utils.media_lists.list_files import m3u_text
from gridplayer.utils.qt import translate
from gridplayer.utils.video.screenshots import sanitize_filename


def export_m3u(
    parent: QWidget | None, media_list: MediaList
) -> tuple[Path | None, str | None]:
    """The list written to an M3U file the viewer picks, for other players:
    where to, or None for nowhere; and why not, where it could not be."""

    name = media_list.name or translate("Dialog - List", "List")

    file_path, chosen_filter = QFileDialog.getSaveFileName(
        parent,
        #: title of the window for saving the list as a file
        translate("Dialog - List", "Export List"),
        str(Path.home() / f"{_file_name(name)}.m3u8"),
        "M3U8 (*.m3u8);;M3U (*.m3u)",
    )

    if not file_path:
        return None, None

    path = Path(file_path)

    if path.suffix.lower() not in {".m3u8", ".m3u"}:
        path = path.with_suffix(".m3u" if "(*.m3u)" in chosen_filter else ".m3u8")

    text = m3u_text(media_list.name, media_list.items, base_dir=path.parent)

    try:
        path.write_text(text, encoding="utf-8")
    except OSError as e:
        return None, str(e)

    return path, None


def _file_name(name: str) -> str:
    """A name fit to be a file's: a list called nothing is a list."""

    return sanitize_filename(name) if name.strip(" .") else "list"
