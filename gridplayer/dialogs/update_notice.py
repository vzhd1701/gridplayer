"""What a check for updates found, told to the user."""

from typing import TYPE_CHECKING

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QMessageBox, QWidget

from gridplayer.settings import Settings
from gridplayer.utils.errors.network_errors import failure_txt
from gridplayer.utils.net.update_check import Release
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.version import __app_name__, __version__
from gridplayer.widgets.messagebox import QCustomMessageBox

if TYPE_CHECKING:
    from gridplayer.utils.ytdlp.ytdlp_update import Result


def show_update(parent: QWidget | None, release: Release) -> None:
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


def show_up_to_date(parent: QWidget | None) -> None:
    QCustomMessageBox.information(
        parent,
        __app_name__,
        translate("Updates", "You have the latest version"),
        info=translate("Updates", "GridPlayer {VERSION}").format(VERSION=__version__),
    )


def show_check_failed(parent: QWidget | None, error: BaseException) -> None:
    QCustomMessageBox.warning(
        parent,
        __app_name__,
        translate("Updates", "Couldn't check for updates"),
        info=failure_txt(error),
    )


def show_ytdlp_ready(
    parent: QWidget | None, version: str, needs_restart: bool = True
) -> None:
    """A newer yt-dlp was downloaded: with the one loaded in use, it waits
    for a restart."""

    QCustomMessageBox.information(
        parent,
        __app_name__,
        #: VERSION is yt-dlp's, as "2026.12.20"
        translate("Updates", "yt-dlp {VERSION} is ready").format(VERSION=version),
        info=(
            translate("Updates", "Restart GridPlayer to use it.")
            if needs_restart
            else ""
        ),
    )


def show_ytdlp_result(
    parent: QWidget | None, result: "Result | None", error: BaseException | None
) -> None:
    """What Update Now found."""

    from gridplayer.utils.ytdlp.ytdlp_runtime import is_loaded, loaded_version
    from gridplayer.utils.ytdlp.ytdlp_update import Outcome

    if error is not None:
        QCustomMessageBox.warning(
            parent,
            __app_name__,
            translate("Updates", "Couldn't update yt-dlp"),
            info=failure_txt(error),
        )
        return

    result = there(result, "yt-dlp's update has come to nothing")

    if result.outcome is Outcome.UPDATED:
        # (back to the stable one this session runs: nothing to restart for)
        needs_restart = is_loaded() and loaded_version() != result.version
        show_ytdlp_ready(parent, result.version, needs_restart=needs_restart)
    elif result.outcome is Outcome.UP_TO_DATE:
        QCustomMessageBox.information(
            parent,
            __app_name__,
            translate("Updates", "You have the latest yt-dlp"),
            #: VERSION is yt-dlp's, as "2026.12.20"
            info=translate("Updates", "yt-dlp {VERSION}").format(
                VERSION=result.version
            ),
        )
    elif result.outcome is Outcome.NEEDS_GRIDPLAYER:
        from gridplayer.utils.ytdlp.ytdlp_update import is_own_package

        if is_own_package():
            text = translate("Updates", "The newest yt-dlp needs a newer GridPlayer")
        else:
            text = translate(
                "Updates", "The newest yt-dlp needs a newer Python or newer packages"
            )

        QCustomMessageBox.information(parent, __app_name__, text, info=result.details)
    else:
        QCustomMessageBox.warning(
            parent,
            __app_name__,
            #: VERSION is yt-dlp's, as "2026.12.20"
            translate(
                "Updates", "yt-dlp {VERSION} didn't work with this GridPlayer"
            ).format(VERSION=result.version),
            info=result.details,
        )
