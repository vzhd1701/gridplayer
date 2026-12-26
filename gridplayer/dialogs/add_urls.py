from collections.abc import Iterable, Mapping
from itertools import starmap
from typing import Any

from PyQt6.QtCore import Qt, QTimerEvent
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLayout,
    QLineEdit,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from gridplayer.utils.qt import translate

DIALOG_WIDTH = 500
MULTILINE_HEIGHT = 300
CLIPBOARD_CHECK_TIMER_MS = 50


class QAddURLsDialog(QDialog):
    def __init__(
        self,
        supported_schemas: Iterable[str],
        supported_urls: Mapping[str, str],
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)

        self._input_single = QLineEdit(self)
        self._input_multiline = QTextEdit(self)

        self._supported_info = self._init_info(supported_schemas, supported_urls)

        self._buttons = self._init_buttons()

        self._expand_button = self._buttons.addButton(
            "+", QDialogButtonBox.ButtonRole.ResetRole
        )
        self._paste_button = self._buttons.addButton(
            translate("Dialog - Add URLs", "Paste"),
            QDialogButtonBox.ButtonRole.ResetRole,
        )
        self._expand_button.clicked.connect(self._switch_multiline)
        self._paste_button.clicked.connect(self._paste)

        self._is_expanded = False

        self.startTimer(CLIPBOARD_CHECK_TIMER_MS)

        self._ui_setup()

    @property
    def urls(self) -> list[str]:
        if self._is_expanded:
            return [
                url.strip()
                for url in self._input_multiline.toPlainText().splitlines()
                if url.strip()
            ]

        url = self._input_single.text().strip()
        return [url] if url else []

    @classmethod
    def get_urls(
        cls,
        parent: QWidget | None,
        title: str,
        supported_schemas: Iterable[str],
        supported_urls: Mapping[str, str],
    ) -> list[str]:
        dialog = cls(
            parent=parent,
            supported_schemas=supported_schemas,
            supported_urls=supported_urls,
        )

        dialog.setWindowTitle(title)

        if dialog.exec():
            return dialog.urls

        return []

    def timerEvent(self, event: QTimerEvent) -> None:
        is_clipboard_empty = QApplication.clipboard().text().strip() == ""
        self._paste_button.setEnabled(not is_clipboard_empty)

    def _init_info(
        self, schemas: Iterable[str], supported_urls: Mapping[str, str]
    ) -> QLabel:
        supported_info = QLabel(self)

        info_txt = _init_info_txt(schemas, supported_urls)

        supported_info.setText(info_txt)

        return supported_info

    def _init_buttons(self) -> QDialogButtonBox:
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            Qt.Orientation.Horizontal,
            self,
        )

        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        return buttons

    def _ui_setup(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)

        self._supported_info.setOpenExternalLinks(True)

        self._input_single.setMinimumWidth(DIALOG_WIDTH)

        self._input_multiline.setMinimumSize(DIALOG_WIDTH, MULTILINE_HEIGHT)
        self._input_multiline.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self._input_multiline.setAcceptRichText(False)
        self._input_multiline.hide()

        main_layout_stack = [
            self._input_single,
            self._input_multiline,
            self._supported_info,
            self._buttons,
        ]

        for widget in main_layout_stack:
            main_layout.addWidget(widget)

    def _switch_multiline(self) -> None:
        url = self.urls[0] if self.urls else ""

        if self._is_expanded:
            self._input_single.setText(url)

            self._input_single.show()
            self._input_multiline.hide()
            self._expand_button.setText("+")
        else:
            self._input_multiline.setText(url)

            self._input_single.hide()
            self._input_multiline.show()
            self._expand_button.setText("-")

        self._is_expanded = not self._is_expanded

    def _paste(self) -> None:
        paste_text = QApplication.clipboard().text().strip()

        is_multiline_paste = paste_text.count("\n") > 0

        switch_conditions = (
            (is_multiline_paste and not self._is_expanded),
            (not is_multiline_paste and self._is_expanded),
        )

        if any(switch_conditions):
            self._switch_multiline()

        if is_multiline_paste:
            self._input_multiline.setText(paste_text)
        else:
            self._input_single.setText(paste_text)


def _init_info_txt(schemas: Iterable[str], supported_urls: Mapping[str, str]) -> str:
    supported_info_template = "<br>".join(
        (
            translate("Dialog - Add URLs", "Supported URL schemas: {SCHEMAS}"),
            #: SERVICES is site names, as "YouTube, Twitch"
            translate("Dialog - Add URLs", "Supported sites: {SERVICES}"),
        )
    )

    tokens = {
        "{SCHEMAS}": ", ".join(sorted(schemas)),
        "{SERVICES}": ", ".join(_convert_urls(supported_urls)),
    }

    for token, token_value in tokens.items():
        supported_info_template = supported_info_template.replace(token, token_value)

    return supported_info_template


def _convert_urls(urls: Mapping[str, str]) -> Iterable[str]:
    url_template = "<a href='{1}'>{0}</a>"
    return starmap(url_template.format, urls.items())
