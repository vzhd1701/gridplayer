from typing import Any, cast

from PyQt6.QtCore import Qt, QTime
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from gridplayer.params.static import MAX_FIXED_SIZE
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there

# a language list is short, but a one-word-wide box invites a one-word answer
TEXT_INPUT_MIN_WIDTH = 260


class QCustomSpinboxInput(QDialog):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.spinbox = QSpinBox(self)
        self.spinbox.setRange(0, 1000)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        main_layout.addWidget(self.spinbox)
        main_layout.addWidget(self.buttons)

    @classmethod
    def get_int(
        cls,
        parent: QWidget | None,
        title: str,
        special_text: str | None = None,
        initial_value: int = 0,
        _min: int = -2147483647,
        _max: int = 2147483647,
        step: int = 1,
    ) -> int | None:
        """The number chosen, None on Cancel."""

        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)
        dialog.spinbox.setRange(_min, _max)
        dialog.spinbox.setValue(initial_value)
        dialog.spinbox.setSingleStep(step)

        if special_text:
            dialog.spinbox.setSpecialValueText(special_text)

        if dialog.exec():
            return dialog.spinbox.value()

        return None


class QCustomTextInput(QDialog):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.line_edit = QLineEdit(self)
        self.line_edit.setMinimumWidth(TEXT_INPUT_MIN_WIDTH)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        main_layout.addWidget(self.line_edit)
        main_layout.addWidget(self.buttons)

    @classmethod
    def get_text(
        cls,
        parent: QWidget | None,
        title: str,
        initial_value: str = "",
        placeholder: str | None = None,
    ) -> str | None:
        """The text as typed, None on Cancel."""

        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)
        dialog.line_edit.setText(initial_value)
        dialog.line_edit.selectAll()

        if placeholder:
            dialog.line_edit.setPlaceholderText(placeholder)

        if dialog.exec():
            return dialog.line_edit.text()

        return None

    @classmethod
    def get_name(
        cls, parent: QWidget | None, title: str, initial_value: str = ""
    ) -> str | None:
        """A name typed in, without the spaces round it; None for Cancel.
        OK is grayed out while there is no name."""

        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)
        dialog.line_edit.setText(initial_value)
        dialog.line_edit.selectAll()

        ok = there(
            dialog.buttons.button(QDialogButtonBox.StandardButton.Ok),
            "The window has no OK",
        )
        ok.setEnabled(bool(initial_value.strip()))
        dialog.line_edit.textChanged.connect(
            lambda text: ok.setEnabled(bool(text.strip()))
        )

        if dialog.exec():
            return dialog.line_edit.text().strip()

        return None


class QFixedGridSizeDialog(QDialog):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.setWindowTitle(
            translate("Dialog - Set grid size", "Set grid size", "Header")
        )

        self.rows = QSpinBox(self)
        self.rows.setRange(1, MAX_FIXED_SIZE)
        self.cols = QSpinBox(self)
        self.cols.setRange(1, MAX_FIXED_SIZE)
        self.preallocate = QCheckBox(
            translate("Grid Size", "Show all cells even when empty"), self
        )

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        form = QFormLayout()
        form.addRow(self.tr("Rows"), self.rows)
        form.addRow(self.tr("Columns"), self.cols)
        form.addRow(self.preallocate)

        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        main_layout.addLayout(form)
        main_layout.addWidget(self.buttons)

    @classmethod
    def get_size(
        cls,
        parent: QWidget | None,
        rows: int,
        cols: int,
        preallocate: bool,
        include_preallocate: bool,
    ) -> tuple[int, int, bool] | None:
        dialog = cls(parent=parent)
        dialog.rows.setValue(max(1, rows))
        dialog.cols.setValue(max(1, cols))
        dialog.preallocate.setChecked(preallocate)
        if not include_preallocate:
            dialog.preallocate.hide()

        if dialog.exec():
            return (
                dialog.rows.value(),
                dialog.cols.value(),
                dialog.preallocate.isChecked(),
            )

        return None


class QCustomSpinboxTimeInput(QDialog):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.timebox = QTimeEdit(self)
        self.timebox.setDisplayFormat("hh:mm:ss.zzz")

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        main_layout.addWidget(self.timebox)
        main_layout.addWidget(self.buttons)

    @classmethod
    def get_time_ms_int(cls, parent: QWidget | None, title: str) -> int | None:
        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)

        if dialog.exec():
            return abs(dialog.timebox.time().msecsTo(QTime(0, 0, 0)))

        return None

    @classmethod
    def get_seconds(
        cls, parent: QWidget | None, title: str, seconds: int, hint: str
    ) -> int | None:
        """How long, in whole seconds, None on Cancel. The hint under it says
        what 0 is: named in the field itself, as a number's is, it couldn't be
        typed over."""

        dialog = cls(parent=parent)
        dialog.setWindowTitle(title)

        dialog.timebox.setDisplayFormat("hh:mm:ss")
        dialog.timebox.setTime(QTime(0, 0).addSecs(seconds))

        layout = cast("QVBoxLayout", dialog.layout())
        layout.insertWidget(1, QLabel(hint, dialog))

        if dialog.exec():
            return QTime(0, 0).secsTo(dialog.timebox.time())

        return None
