"""What a check for updates found, told to the user."""

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QMessageBox

from gridplayer.dialogs.messagebox import QCustomMessageBox
from gridplayer.settings import Settings
from gridplayer.utils.network_errors import failure_txt
from gridplayer.utils.qt import translate
from gridplayer.utils.update_check import Release
from gridplayer.version import __app_name__, __version__


def show_update(parent, release: Release) -> None:
    """A newer version: open its page, never tell of it again, or later."""

    if release.version.is_dev:
        #: VERSION is as "0.7.0.dev.1a2b3c4"
        text = translate("Updates", "Development build {VERSION} is out").format(
            VERSION=release.version
        )
    else:
        text = translate("Updates", "GridPlayer {VERSION} is out").format(
            VERSION=release.version
        )

    box = QCustomMessageBox(
        QMessageBox.Icon.Information, __app_name__, text, parent=parent
    )

    box.setInformativeText(
        translate("Updates", "You have {VERSION}.").format(VERSION=__version__)
    )

    download = box.addButton(
        translate("Updates", "Download"), QMessageBox.ButtonRole.AcceptRole
    )
    skip = box.addButton(
        translate("Updates", "Skip This Version"), QMessageBox.ButtonRole.ActionRole
    )
    box.addButton(translate("Updates", "Later"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(download)

    box.exec()

    clicked = box.clickedButton()
    box.deleteLater()

    if clicked is download:
        QDesktopServices.openUrl(QUrl(release.url))
    elif clicked is skip:
        Settings().set("player/update_skipped", str(release.version))


def show_up_to_date(parent) -> None:
    QCustomMessageBox.information(
        parent,
        __app_name__,
        translate("Updates", "You have the latest version"),
        info=translate("Updates", "GridPlayer {VERSION}").format(VERSION=__version__),
    )


def show_check_failed(parent, error: BaseException) -> None:
    QCustomMessageBox.warning(
        parent,
        __app_name__,
        translate("Updates", "Couldn't check for updates"),
        info=failure_txt(error),
    )
