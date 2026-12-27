"""What a list could not be read for, in the List window."""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gridplayer.dialogs.list_common import dialog_button
from gridplayer.dialogs.media_list_buttons import corner_button
from gridplayer.params.theme import set_secondary
from gridplayer.utils.media_lists.list_errors import ReadError
from gridplayer.utils.qt import translate
from gridplayer.utils.video.error_txts import error_tag, read_error_txts
from gridplayer.widgets.error_tag import ErrorTag

# the sign before what the list could not be read for, and the ✕ putting
# that away
READ_ERROR_ICON_PX = 16
HIDE_ERROR_ICON_PX = 12


class ReadErrorBox(QWidget):
    """The sign, a few words in bold and a quieter line under them, and
    Details, Try Again and ✕ after."""

    details_wanted = pyqtSignal()
    again_wanted = pyqtSignal()
    hide_wanted = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()

        self._icon = QLabel()
        self._icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        # level with the words' first line
        self._icon.setContentsMargins(0, 2, 0, 0)

        self._title = QLabel()
        font = self._title.font()
        font.setBold(True)
        self._title.setFont(font)

        # where it broke and its code
        self._tag = ErrorTag()

        self._about = QLabel()
        self._about.setWordWrap(True)
        set_secondary(self._about)

        self._again_button = dialog_button(
            "reload", translate("Dialog - List", "Try Again")
        )
        self._again_button.clicked.connect(self.again_wanted)

        self._details_button = dialog_button(
            None,
            #: button on the box saying the list could not be read: shows the full error
            translate("Dialog - List", "Details"),
        )
        self._details_button.clicked.connect(self.details_wanted)

        self._hide_button = corner_button()
        self._hide_button.setIcon(QIcon.fromTheme("cross"))
        self._hide_button.setIconSize(QSize(HIDE_ERROR_ICON_PX, HIDE_ERROR_ICON_PX))
        #: tooltip of the cross button that hides the box saying the list could not be read
        self._hide_button.setToolTip(translate("Dialog - List", "Hide"))
        self._hide_button.clicked.connect(self.hide_wanted)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self._title)
        title_row.addWidget(self._tag, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)

        words = QVBoxLayout()
        words.setSpacing(2)
        words.addLayout(title_row)
        words.addWidget(self._about)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._icon)
        layout.addLayout(words, 1)
        layout.addWidget(self._details_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._again_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self._hide_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.hide()

    def show_error(self, error: ReadError | None) -> None:
        """What the list could not be read for; nothing, for None."""

        self.setVisible(error is not None)

        if error is None:
            return

        title, about = read_error_txts(error)

        self._icon.setPixmap(
            QIcon.fromTheme(error.icon).pixmap(
                QSize(READ_ERROR_ICON_PX, READ_ERROR_ICON_PX)
            )
        )
        self._title.setText(title)
        self._tag.set_tag(*error_tag(error))
        self._about.setText(about)
