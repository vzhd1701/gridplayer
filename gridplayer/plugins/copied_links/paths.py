"""Which of what is copied is the path of a video file, and whether that is on
the network."""

import ctypes
import os
import re
import subprocess
from functools import partial
from pathlib import Path

from PyQt6.QtCore import QMimeData, QUrl

from gridplayer.params import env
from gridplayer.params.extensions import has_extension
from gridplayer.plugins.copied_links.links import VIDEO_EXT

DRIVE_REMOTE = 4

# as the system names those that are on another computer; what a file manager
# opens there is under gvfs on GNOME, kio-fuse on KDE. Looking into a folder of
# autofs mounts what is there, which can be anywhere
NETWORK_FS = re.compile(
    r"autofs|nfs\d?|cifs|smb\w*|afpfs|afs|webdav|davfs2?|9p|ceph|glusterfs"
    r"|fuse\.(gvfsd-fuse|kio-fuse|sshfs|rclone|davfs2?|smbnetfs|glusterfs|s3fs)"
)

# as many folders and links as are gone through: links can lead in a circle
MAX_STEPS = 1000

# with the mount point, then what is mounted there
MOUNT_MACOS = re.compile(r"^.* on (?P<folder>/.*) \((?P<kind>\w+)[,)]")


def path_in(data: QMimeData) -> Path | None:
    """The path copied, if a full one is all that was: by "Copy as path", or
    from a box it was in. Files copied themselves, to be pasted elsewhere, come
    with paths as well on some systems: not those."""

    if _is_files(data):
        return None

    text = data.text().strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]

    if text.lower().startswith("file://"):
        text = QUrl(text).toLocalFile()

    if "\n" in text or not has_extension(text, VIDEO_EXT):
        return None

    path = Path(text)
    return path if path.is_absolute() else None


def is_on_network(path: Path) -> bool:
    """Told with nothing asked of the other computer, which could take long, or
    be given the viewer's login: folder by folder, each looked at only once it's
    known to be here, as any of them can be a link to there."""

    if env.IS_WINDOWS:
        is_remote = _is_remote_windows
    else:
        kinds = _mounted_macos() if env.IS_MACOS else _mounted_linux()
        is_remote = partial(_is_mounted_from_network, kinds)

    at, to_come = _split(path)

    for _ in range(MAX_STEPS):
        if is_remote(at):
            return True

        target = _link_target(at)
        if target is not None:
            at, rest = _split(target)
            to_come += rest
        elif not to_come:
            return False
        else:
            name = to_come.pop()
            at = at.parent if name == ".." else at / name

    return True


def _split(path: Path) -> tuple[Path, list[str]]:
    """Its drive or root, and the names after it, the last one first."""

    if env.IS_WINDOWS:
        # it takes "link\\.." for the folder the link is in, others for the one
        # over where it leads
        path = Path(os.path.normpath(path))

    return Path(path.anchor), list(reversed(path.parts[1:]))


def _link_target(path: Path) -> Path | None:
    try:
        return path.parent / os.readlink(path)  # noqa: PTH115 - junctions too
    except OSError:
        return None


def _is_mounted_from_network(kinds: dict[str, str], path: Path) -> bool:
    # what is mounted there, or at the innermost of the folders it is in
    folders = (path, *path.parents)
    kind = next((kinds[str(f)] for f in folders if str(f) in kinds), "")

    return NETWORK_FS.fullmatch(kind) is not None


def _is_files(data: QMimeData) -> bool:
    if env.IS_WINDOWS:
        # Explorer gives no text with them, but Qt makes some up
        return not data.hasFormat("text/plain")

    return any(url.isLocalFile() for url in data.urls())


def _is_remote_windows(path: Path) -> bool:
    drive = path.drive
    # \\?\C: is a drive too, written the long way
    drive = drive.removeprefix("\\\\?\\")

    # a disk with a folder in place of a letter
    if re.fullmatch(r"Volume\{[\w-]+\}", drive):
        return False

    if not re.fullmatch(r"[A-Za-z]:", drive):
        return True

    return ctypes.windll.kernel32.GetDriveTypeW(f"{drive}\\") == DRIVE_REMOTE


def _mounted_linux() -> dict[str, str]:
    """What kind of file system is mounted at each folder."""

    mounts = Path("/proc/self/mounts").read_text("utf-8", errors="replace")
    parts = [line.split(" ") for line in mounts.splitlines()]

    # a space in a name is written \040
    return {
        re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), folder): kind
        for _what, folder, kind, *_ in parts
    }


def _mounted_macos() -> dict[str, str]:
    listed = subprocess.run(
        ["/sbin/mount"],
        capture_output=True,
        check=True,
        env={**os.environ, "LC_ALL": "C"},
        timeout=10,
    ).stdout.decode("utf-8", errors="replace")

    found = [MOUNT_MACOS.match(line) for line in listed.splitlines()]
    return {m["folder"]: m["kind"] for m in found if m is not None}
