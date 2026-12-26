"""The List window's own kinds of button."""

from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtGui import QPalette, QResizeEvent
from PyQt6.QtWidgets import QApplication, QSizePolicy, QToolButton, QWidget

# the room round the words of a quiet button, on each side
FITTED_PADDING_PX = 4

# the sign of the button in the Linked tag, small for the tag to stay so
UNLINK_ICON_PX = 12

# the signs of the source panel's buttons, and the one of what the source is
SOURCE_ICON_PX = 16


class TagButton(QToolButton):
    """A button in a tag, as tall as the tag has room for and as wide,
    its sign an odd number of pixels where that is and an even one where
    not: in the very middle, rather than half a pixel above it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setIconSize(QSize(UNLINK_ICON_PX, UNLINK_ICON_PX))

    def sizeHint(self) -> QSize:
        size = super().sizeHint()
        return QSize(max(size.width(), self.height()), size.height())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)

        height = self.height()
        icon_px = UNLINK_ICON_PX + (height - UNLINK_ICON_PX) % 2

        if self.iconSize().width() != icon_px:
            self.setIconSize(QSize(icon_px, icon_px))

        if self.width() != height:
            self.setFixedWidth(height)


class FittedButton(QToolButton):
    """Something said one of a few ways, the longest there is room for;
    nothing at all where there is room for none, rather than cut short.
    Quiet, as words beside what they are about; and where it opens a
    menu, a ▾ after it, a ground under the pointer and the words up."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._texts: tuple[str, ...] = ()
        self._is_choosable = False
        self._is_restyling = False

        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)

        self._restyle()

    def set_texts(self, *texts: str) -> None:
        self._texts = texts

        self.updateGeometry()
        self._fit()

    def set_choosable(self, is_choosable: bool) -> None:
        if is_choosable == self._is_choosable:
            return

        self._is_choosable = is_choosable

        self._restyle()
        self.updateGeometry()
        self._fit()

    @property
    def is_choosable(self) -> bool:
        return self._is_choosable

    @property
    def texts(self) -> tuple[str, ...]:
        """The ways it is said, longest first, whatever there is room for."""

        return self._texts

    def sizeHint(self) -> QSize:
        longest = max((self._width_of(text) for text in self._texts), default=0)

        return QSize(longest + 2 * FITTED_PADDING_PX, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def shown_text(self) -> str:
        """What there is room to say now."""

        room = self.width() - 2 * FITTED_PADDING_PX

        return next(
            (self._said(text) for text in self._texts if self._width_of(text) <= room),
            "",
        )

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)

        self._fit()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)

        # the theme's changed; not its own style sheet's doing
        if event.type() == event.Type.PaletteChange and not self._is_restyling:
            self._restyle()

    def _said(self, text: str) -> str:
        return f"{text} ▾" if self._is_choosable else text

    def _width_of(self, text: str) -> int:
        return self.fontMetrics().horizontalAdvance(self._said(text))

    def _fit(self) -> None:
        text = self.shown_text()

        if text != self.text():
            self.setText(text)

    def _restyle(self) -> None:
        # the theme's colours, not its own: its style sheet changes those
        palette = QApplication.palette()
        dim = palette.color(QPalette.ColorRole.PlaceholderText).name()
        text = palette.color(QPalette.ColorRole.Text).name()

        style = (
            f"QToolButton {{ color: {dim}; border: none; border-radius: 3px;"
            f" padding: 1px {FITTED_PADDING_PX}px; }}"
            " QToolButton::menu-indicator { image: none; width: 0px; }"
        )

        if self._is_choosable:
            style += (
                " QToolButton:hover, QToolButton:pressed"
                f" {{ background: palette(window); color: {text}; }}"
            )

        if style == self.styleSheet():
            return

        self._is_restyling = True
        try:
            self.setStyleSheet(style)
        finally:
            self._is_restyling = False


def corner_button() -> QToolButton:
    """One of the source panel's own: flat, an icon alone, the frame only
    under the pointer."""

    button = QToolButton()
    button.setAutoRaise(True)
    button.setIconSize(QSize(SOURCE_ICON_PX, SOURCE_ICON_PX))
    button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

    return button
