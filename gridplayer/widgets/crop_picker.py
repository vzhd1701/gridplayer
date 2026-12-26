from PyQt6.QtCore import QEvent, QPointF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPixmap, QPolygonF
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params.static import VideoCrop
from gridplayer.utils.qt import translate

_DIMENSION_FALLBACK = 9999
_ZERO_CROP = VideoCrop(0, 0, 0, 0)


class SetCropDialog(QDialog):
    """Edits a crop value: the margins new videos are cut by, in the
    settings. A video's own crop is set in the Parameters window's View tab
    (dialogs/video_parameters_view.py)."""

    def __init__(
        self, crop: VideoCrop = _ZERO_CROP, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)

        self.setWindowTitle(translate("Dialog - Set Crop", "Set Crop"))
        self.setModal(True)
        self.setMinimumWidth(450)

        crop_box = QGroupBox(translate("Dialog - Set Crop", "Crop Margins (px)"))
        grid = QGridLayout(crop_box)

        self._spins: dict[str, QSpinBox] = {}
        for row, col, name, name_title in (
            (0, 0, "left", translate("Dialog - Set Crop", "Left")),
            (0, 1, "right", translate("Dialog - Set Crop", "Right")),
            (1, 0, "top", translate("Dialog - Set Crop", "Top")),
            (1, 1, "bottom", translate("Dialog - Set Crop", "Bottom")),
        ):
            label = QLabel(name_title)
            spin = QSpinBox()
            spin.setRange(0, _DIMENSION_FALLBACK)
            spin.setValue(getattr(crop, name.capitalize()))
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)

            grid.addWidget(label, row, col * 2)
            grid.addWidget(spin, row, col * 2 + 1)

            self._spins[name] = spin

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        reset = QPushButton(translate("Dialog - Set Crop", "Reset"))
        reset.clicked.connect(self._on_reset)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        bottom = QHBoxLayout()
        bottom.addWidget(reset)
        bottom.addStretch(1)
        bottom.addWidget(buttons)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.addWidget(crop_box)
        root.addLayout(bottom)

        self.setFixedSize(self.sizeHint())

    @classmethod
    def get_crop(
        cls, crop: VideoCrop = _ZERO_CROP, parent: QWidget | None = None
    ) -> VideoCrop | None:
        """The crop edited, or None on cancel."""
        dialog = cls(crop=crop, parent=parent)
        return dialog._spin_crop() if dialog.exec() else None

    def _on_reset(self) -> None:
        for spin in self._spins.values():
            spin.setValue(0)

    def _spin_crop(self) -> VideoCrop:
        return VideoCrop(
            self._spins["left"].value(),
            self._spins["top"].value(),
            self._spins["right"].value(),
            self._spins["bottom"].value(),
        )


class QCompactCropPicker(QWidget):
    """Compact crop readout that opens SetCropDialog for editing."""

    value_changed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = VideoCrop(0, 0, 0, 0)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._icon_labels: dict[str, QLabel] = {}
        self._readout_labels: dict[str, QLabel] = {}
        for direction in ("left", "right", "up", "down"):
            icon_label = QLabel()
            icon_label.setFixedSize(QSize(10, 10))
            layout.addWidget(icon_label)
            self._icon_labels[direction] = icon_label

            value_label = QLabel()
            layout.addWidget(value_label)
            self._readout_labels[direction] = value_label

        edit_button = QToolButton()
        edit_button.setText("…")
        edit_button.setFixedSize(20, 20)
        edit_button.clicked.connect(self._open_dialog)
        layout.addWidget(edit_button)
        layout.addStretch(1)

        self._update_arrow_icons()
        self._update_readout()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:
            self._update_arrow_icons()

    def _update_arrow_icons(self) -> None:
        for direction, label in self._icon_labels.items():
            label.setPixmap(self._arrow_pixmap(direction))

    def _arrow_pixmap(self, direction: str, size: int = 10) -> QPixmap:
        color = QColor(self.palette().color(self.foregroundRole()))

        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)

        if direction == "left":
            points = [
                QPointF(size * 0.8, 0),
                QPointF(size * 0.8, size),
                QPointF(0, size / 2),
            ]
        elif direction == "right":
            points = [
                QPointF(size * 0.2, 0),
                QPointF(size * 0.2, size),
                QPointF(size, size / 2),
            ]
        elif direction == "up":
            points = [
                QPointF(0, size * 0.8),
                QPointF(size, size * 0.8),
                QPointF(size / 2, 0),
            ]
        else:  # down
            points = [
                QPointF(0, size * 0.2),
                QPointF(size, size * 0.2),
                QPointF(size / 2, size),
            ]

        painter.drawPolygon(QPolygonF(points))
        painter.end()
        return pixmap

    @property
    def value(self) -> VideoCrop:
        return self._value

    @value.setter
    def value(self, crop: VideoCrop) -> None:
        if crop == self._value:
            return
        self._value = crop
        self._update_readout()
        self.value_changed.emit()

    def _update_readout(self) -> None:
        self._readout_labels["left"].setText(str(self._value.Left))
        self._readout_labels["right"].setText(str(self._value.Right))
        self._readout_labels["up"].setText(str(self._value.Top))
        self._readout_labels["down"].setText(str(self._value.Bottom))

    def _open_dialog(self) -> None:
        crop = SetCropDialog.get_crop(self._value, parent=self.window())
        if crop is not None:
            self.value = crop
