"""The head of the yt-dlp settings page: which yt-dlp is in use, with Update
Now; and, while one is downloaded, a row for the bundled one, with the way
back to it and the downloads' folder."""

from typing import TYPE_CHECKING

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params.theme import set_secondary
from gridplayer.utils.qt import translate
from gridplayer.widgets.settings_controls import NOTE_ICON_PX, Icon, icon_button

if TYPE_CHECKING:
    from gridplayer.utils.ytdlp.ytdlp_update import InUse


VERSION_PX = 16
TAG_PX = 11


class YtdlpInUse(QWidget):
    """yt-dlp VERSION [Updated | Bundled]  Update Now, and a note while a
    restart would change it."""

    update_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.version = QLabel()
        font = self.version.font()
        font.setPixelSize(VERSION_PX)
        font.setBold(True)
        self.version.setFont(font)
        self.version.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        self.tag = QLabel()
        self.tag.setObjectName("ytdlp_tag")
        font = self.tag.font()
        font.setPixelSize(TAG_PX)
        self.tag.setFont(font)
        self.tag.setStyleSheet(
            "QLabel#ytdlp_tag { border: 1px solid palette(mid);"
            " border-radius: 6px; padding: 1px 6px; }"
        )
        set_secondary(self.tag)

        self.update_button = QPushButton()
        self.update_button.setAutoDefault(False)
        self.update_button.clicked.connect(self.update_requested)

        self.restart = _RestartNote()

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.version)
        top.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addStretch(1)
        top.addWidget(self.update_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(10)
        layout.addLayout(top)
        layout.addWidget(self.restart)

    def show_state(
        self, in_use: "InUse", is_updating: bool, is_update_possible: bool
    ) -> None:
        """in_use: an InUse of utils.ytdlp_update."""

        self.version.setText(f"yt-dlp {in_use.version}")

        if in_use.is_downloaded:
            #: a tag beside the yt-dlp version: one newer than GridPlayer's own
            self.tag.setText(translate("SettingsDialog", "Updated"))
        else:
            #: a tag beside the yt-dlp version: the one GridPlayer came with
            self.tag.setText(translate("SettingsDialog", "Bundled"))

        if in_use.after_restart:
            #: VERSION is yt-dlp's, as "2026.12.20"
            text = translate("SettingsDialog", "Restart GridPlayer to use {VERSION}.")
            self.restart.text.setText(text.format(VERSION=in_use.after_restart))
        self.restart.setVisible(bool(in_use.after_restart))

        if is_updating:
            #: on the Update Now button while it downloads
            self.update_button.setText(translate("SettingsDialog", "Updating..."))
        else:
            self.update_button.setText(translate("SettingsDialog", "Update Now"))
        self.update_button.setEnabled(not is_updating)
        self.update_button.setVisible(is_update_possible)


class YtdlpBundled(QWidget):
    """Bundled: VERSION  Reset to Bundled  [folder]: there only while
    something is downloaded."""

    reset_requested = pyqtSignal()
    folder_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.version = QLabel()
        set_secondary(self.version)

        self.reset_button = QPushButton(translate("SettingsDialog", "Reset to Bundled"))
        self.reset_button.setAutoDefault(False)
        self.reset_button.setToolTip(
            translate(
                "SettingsDialog",
                "Delete the downloaded yt-dlp and use the one GridPlayer came with",
            )
        )
        self.reset_button.clicked.connect(self.reset_requested)

        self.folder_button = icon_button(
            "show-in-folder", translate("SettingsDialog", "Open the downloads folder")
        )
        self.folder_button.clicked.connect(self.folder_requested)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.version, 1)
        layout.addWidget(self.reset_button)
        layout.addWidget(self.folder_button)

    def show_state(self, in_use: "InUse", is_updating: bool) -> None:
        #: VERSION is yt-dlp's, as "2026.12.20": the one GridPlayer came with
        text = translate("SettingsDialog", "Bundled: {VERSION}")
        self.version.setText(text.format(VERSION=in_use.bundled))
        self.reset_button.setEnabled(not is_updating)


class _RestartNote(QFrame):
    """A line on its own shade: what a restart would change."""

    def __init__(self) -> None:
        super().__init__()

        self.setObjectName("ytdlp_restart")
        self.setStyleSheet(
            "QFrame#ytdlp_restart { background: palette(window); border-radius: 4px; }"
        )

        self.text = QLabel()
        self.text.setWordWrap(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(8)
        # (drawn as the theme is now, light or dark)
        layout.addWidget(Icon("reload", NOTE_ICON_PX), 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.text, 1)
