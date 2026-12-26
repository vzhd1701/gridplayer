from typing import Any

from PyQt6 import QtWidgets
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.widgets.color_palette import QColorPalette


class QVideoRenameDialog(QtWidgets.QDialog):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.original_title = ""

        self.title = QtWidgets.QLineEdit(self)

        self.title_reset_button = QtWidgets.QPushButton(
            translate("Dialog - Rename video", "Reset"), self
        )
        self.title_reset_button.clicked.connect(self.reset_title)

        self.colors = QColorPalette(parent=self)

        self.buttons = self.init_buttons()

        self.ui_setup()

    def init_buttons(self) -> QtWidgets.QDialogButtonBox:
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        return buttons

    def ui_setup(self) -> None:
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setSizeConstraint(QtWidgets.QLayout.SizeConstraint.SetFixedSize)

        input_line = QtWidgets.QHBoxLayout()
        input_line.addWidget(self.title)
        input_line.addWidget(self.title_reset_button)

        main_layout.addLayout(input_line)
        main_layout.addWidget(self.colors)
        main_layout.addWidget(self.buttons)

    def reset_title(self) -> None:
        self.title.setText(self.original_title)

    @classmethod
    def get_edits(
        cls,
        parent: QtWidgets.QWidget | None,
        title: str,
        orig_title: str,
        cur_title: str,
        cur_color: tuple[int, int, int],
    ) -> tuple[str, str] | None:
        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)

        dialog.original_title = orig_title
        dialog.title.setText(cur_title)
        dialog.colors.color = cur_color

        if dialog.exec():
            new_title = dialog.title.text().strip() or cur_title
            color = there(dialog.colors.color, "No color is picked")
            new_color = color.name(QColor.NameFormat.HexRgb)
            return new_title, new_color

        return None
