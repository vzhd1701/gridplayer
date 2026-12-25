"""The app's name, as Qt is told it: where the settings are kept goes by it, so
each process says it before it reads any."""

from PyQt6.QtWidgets import QApplication

from gridplayer.version import (
    __app_name__,
    __author_name__,
    __display_name__,
    __version__,
)


def init_app_env_id() -> None:
    QApplication.setApplicationName(__app_name__)
    QApplication.setApplicationDisplayName(__display_name__)
    QApplication.setOrganizationName(__author_name__)
    QApplication.setApplicationVersion(__version__)
