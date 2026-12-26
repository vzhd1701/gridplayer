"""The offset of a video in seeks synced by the time, typed in: how much
later, or sooner, the same moment comes in its file (see SyncControl)."""

from typing import cast

from PyQt6.QtCore import QTime
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gridplayer.dialogs.input_dialog import QCustomSpinboxTimeInput
from gridplayer.params.static import MAX_OFFSET_MS
from gridplayer.utils.qt import translate


class SetSyncOffsetDialog(QCustomSpinboxTimeInput):
    """The time to go to's dialog, with a sign before the time."""

    def __init__(self, offset_ms: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent)

        self.setWindowTitle(
            translate("Dialog - Set sync offset", "Set sync offset", "Header")
        )
        self.setModal(True)

        self.sign = QComboBox(self)
        self.sign.addItems(["+", "-"])
        self.sign.setCurrentIndex(1 if offset_ms < 0 else 0)

        self.timebox.setTime(QTime(0, 0).addMSecs(min(abs(offset_ms), MAX_OFFSET_MS)))

        hint = QLabel(
            translate(
                "Dialog - Set sync offset", "+ = things happen later in this video"
            ),
            self,
        )

        # laid out so by the window for a time, which this one adds to
        layout = cast("QVBoxLayout", self.layout())
        layout.removeWidget(self.timebox)
        row = QHBoxLayout()
        row.addWidget(self.sign)
        row.addWidget(self.timebox, 1)
        layout.insertLayout(0, row)
        layout.insertWidget(1, hint)

    def offset_ms(self) -> int:
        whole_ms = QTime(0, 0).msecsTo(self.timebox.time())

        return -whole_ms if self.sign.currentIndex() == 1 else whole_ms

    @classmethod
    def get_offset_ms(
        cls, offset_ms: int = 0, parent: QWidget | None = None
    ) -> int | None:
        """The offset typed in, or None on Cancel."""

        dialog = cls(offset_ms, parent=parent)

        return dialog.offset_ms() if dialog.exec() else None
