"""A folder the user picks, in the Snap through the desktop's own folder
chooser.

The Snap leaves Qt's platform themes out (the app draws with Fusion), the
portal's among them, so Qt's folder dialog there is its own and sees only
the sandbox: no hidden folder, no other snap's. The desktop's, asked through
the file chooser portal, sees every folder, and hands the one picked to the
Snap for good: a folder of the document portal, /run/user/UID/doc/ID/NAME,
that stays the same from one run to the next.

Not in the Flatpak: it sees the whole home already, and what it doesn't
(other apps' ~/.var/app) the portal doesn't hand it either, taking it for
seen, and gives back the folder's own path.
"""

from PyQt6.QtWidgets import QFileDialog, QWidget

from gridplayer.params import env


def choose_folder(parent: QWidget | None, title: str) -> str:
    """The folder the user picked, "" for none."""

    if env.IS_SNAP:
        folder = _choose_by_portal(parent, title)

        if folder is not None:
            return folder

    return QFileDialog.getExistingDirectory(parent, title)


def _choose_by_portal(parent: QWidget | None, title: str) -> str | None:
    # D-Bus is Linux's alone, and left out of the other packages
    from gridplayer.utils.system.portal_folder_linux import choose_by_portal

    return choose_by_portal(parent, title)
