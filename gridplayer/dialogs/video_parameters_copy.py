"""What Paste and Apply to All give of one video's settings: groups of them,
pills in a card over the window's buttons, a row of them for each page, the
ones on kept for the next time. Copy takes all of them."""

from typing import cast

from PyQt6.QtCore import QEvent, QObject, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QIcon, QKeyEvent, QPainter, QPaintEvent
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gridplayer.dialogs.video_parameters_controls import CARD_PADDING, card_headings
from gridplayer.params.theme import secondary_text_color
from gridplayer.utils.qt import bold, parent_of, running_app, translate
from gridplayer.utils.stale_events import filter_app_events
from gridplayer.utils.there import there
from gridplayer.widgets.section_links import LINK_SPACING, Pill
from gridplayer.widgets.settings_controls import (
    CARD_RADIUS,
    ToggleChips,
    theme_color,
    tinted,
)
from gridplayer.widgets.tooltip import TIP_SHADOW, paint_shadow

ADJUST = "adjust"
EFFECTS = "effects"
DEINTERLACE = "deinterlace"
VIEW_MODE = "view_mode"
ASPECT = "aspect"
TURN = "turn"
CROP = "crop"
ZOOM = "zoom"
VOLUME = "volume"
DELAY = "delay"
MODE = "mode"
DEVICE = "device"
AUDIO_EFFECTS = "audio_effects"
SPEED = "speed"
FINISHED = "finished"
RANDOM_START = "random_start"
LIST = "list"
NETWORK = "network"
SUBTITLE_DELAY = "subtitle_delay"
SUBTITLE_LOOK = "subtitle_look"
SUBTITLE_EFFECTS = "subtitle_effects"

COPY_GROUPS = (
    SPEED,
    FINISHED,
    RANDOM_START,
    LIST,
    NETWORK,
    VIEW_MODE,
    ASPECT,
    TURN,
    CROP,
    ZOOM,
    ADJUST,
    EFFECTS,
    DEINTERLACE,
    VOLUME,
    DELAY,
    MODE,
    DEVICE,
    AUDIO_EFFECTS,
    SUBTITLE_DELAY,
    SUBTITLE_LOOK,
    SUBTITLE_EFFECTS,
)
# only where asked for: deinterlacing loads the videos again, a delay is one
# file's, its volume and speed often too, and a device where it plays
DEFAULT_COPY_GROUPS = frozenset(COPY_GROUPS) - {
    DEINTERLACE,
    VOLUME,
    DELAY,
    DEVICE,
    SPEED,
    SUBTITLE_DELAY,
}

ICON_SIZE = 14
# between the card and the buttons under it
CARD_GAP = 6


def copy_group_names() -> list[tuple[str, str | None, list[tuple[str, str]]]]:
    """Each page's icon and heading, and its groups with their names, in the
    pages' order."""

    headings = card_headings()

    return [
        (
            "page-player",
            #: a heading: of a video's speed, loop, list and stream, as a tab
            translate("Video Parameters", "Playback"),
            [
                (SPEED, translate("Video Parameters", "Speed")),
                (
                    FINISHED,
                    #: what a video does once it gets to its end: play the next file...
                    translate("Video Parameters", "When finished"),
                ),
                (RANDOM_START, translate("Video Parameters", "Random start")),
                (LIST, translate("Video Parameters", "List")),
                (
                    NETWORK,
                    #: what is done on a network error, and a live stream's reloads
                    translate("Video Parameters", "Network"),
                ),
            ],
        ),
        (
            "params-view",
            headings["view"],
            [
                (
                    VIEW_MODE,
                    #: how a video fits its cell: Fit, Fill or Stretch
                    translate("Video Parameters", "View mode"),
                ),
                (ASPECT, translate("Video Parameters", "Aspect ratio")),
                (
                    TURN,
                    #: heading over how a video is turned and flipped, as the menu's
                    translate("Video Parameters", "Transform"),
                ),
                (CROP, translate("Video Parameters", "Crop")),
            ],
        ),
        (
            "params-zoom",
            None,
            [(ZOOM, headings["zoom"])],
        ),
        (
            "params-picture",
            headings["picture"],
            [
                (ADJUST, headings["picture"]),
                (EFFECTS, headings["effects"]),
                (DEINTERLACE, headings["deinterlace"]),
            ],
        ),
        (
            "page-audio",
            headings["sound"],
            [
                (VOLUME, translate("Video Parameters", "Volume")),
                (
                    DELAY,
                    #: how far a video's sound or subtitles run behind its picture
                    translate("Video Parameters", "Delay"),
                ),
                (
                    MODE,
                    #: how the sound's channels are played: Stereo, Mono, Left...
                    translate("Video Parameters", "Mode", "audio channels"),
                ),
                (
                    DEVICE,
                    #: where a video's sound goes out: speakers, headphones...
                    translate("Video Parameters", "Device"),
                ),
                (AUDIO_EFFECTS, headings["audio_effects"]),
            ],
        ),
        (
            "page-subtitles",
            #: a heading: of a video's subtitle settings, as a tab
            translate("Video Parameters", "Subtitles"),
            [
                (SUBTITLE_DELAY, headings["subtitle_delay"]),
                (SUBTITLE_LOOK, headings["subtitle_look"]),
                (SUBTITLE_EFFECTS, headings["subtitle_effects"]),
            ],
        ),
    ]


class _Link(QAbstractButton):
    """Underlined text that does something, as a link would."""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def sizeHint(self) -> QSize:
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(width + 4, self.fontMetrics().height() + 2)

    def paintEvent(self, event: QPaintEvent) -> None:
        font = QFont(self.font())
        font.setUnderline(True)

        painter = QPainter(self)
        painter.setFont(font)
        painter.setPen(theme_color(self, "text"))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
        if self.hasFocus():
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


class _PageIcon(QWidget):
    """A page's icon, in the colour of secondary text, before its row."""

    def __init__(
        self, icon: str, name: str | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._icon = QIcon.fromTheme(icon)
        self.setFixedSize(ICON_SIZE + 4, Pill.box_height)
        if name is not None:
            self.setToolTip(name)
            self.setAccessibleName(name)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        top = round((self.height() - ICON_SIZE) / 2)
        painter.drawPixmap(
            2, top, tinted(self, self._icon, ICON_SIZE, secondary_text_color())
        )


class GroupsCard(QWidget):
    """The groups to give, in a card over the window, just above the
    button that opens it: open while that is down, one card at a time;
    closed by a click anywhere else, Esc, the button greyed out or giving
    them."""

    chosen = pyqtSignal(object)

    def __init__(self, button_text: str, anchor: QPushButton) -> None:
        super().__init__(anchor.window())
        self.hide()
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.anchor = anchor
        anchor.setCheckable(True)
        anchor.clicked.connect(self.toggle)

        self.title = QLabel(self)
        bold(self.title)

        #: a link over the groups to paste: turns them all on
        all_link = _Link(translate("Video Parameters", "All"), self)
        all_link.clicked.connect(lambda: self.set_groups(frozenset(COPY_GROUPS)))
        #: a link over the groups to paste: turns them all off
        none_link = _Link(translate("Video Parameters", "None"), self)
        none_link.clicked.connect(lambda: self.set_groups(frozenset()))

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(self.title, 1)
        header.addWidget(all_link)
        header.addWidget(none_link)

        margin = TIP_SHADOW + CARD_PADDING
        root = QVBoxLayout(self)
        root.setContentsMargins(margin, margin, margin, margin)
        root.setSpacing(10)
        root.addLayout(header)

        self.boxes: dict[str, Pill] = {}
        for icon, heading, groups in copy_group_names():
            pills = ToggleChips(self, Pill, LINK_SPACING)
            pills.set_choices(dict(groups))
            pills.changed.connect(self._sync_button)
            self.boxes |= pills.chips

            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(_PageIcon(icon, heading, self), 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(pills, 1)
            root.addLayout(row)

        self.button = QPushButton(button_text, self)
        self.button.setAutoDefault(False)
        self.button.setDefault(True)
        self.button.clicked.connect(self.give)

        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self.button)
        root.addLayout(footer)

    def set_title(self, title: str) -> None:
        self.title.setText(title)
        self.setAccessibleName(title)

    def set_groups(self, groups: frozenset[str]) -> None:
        for key, pill in self.boxes.items():
            pill.setChecked(key in groups)
        self._sync_button()

    def groups(self) -> frozenset[str]:
        return frozenset(key for key, pill in self.boxes.items() if pill.isChecked())

    def give(self) -> None:
        groups = self.groups()
        if groups:
            self.close_card()
            self.chosen.emit(groups)

    def toggle(self) -> None:
        if self.isVisible():
            self.close_card()
        else:
            self.open_card()

    def open_card(self) -> None:
        for other in parent_of(self).findChildren(GroupsCard):
            if other is not self:
                other.close_card()

        self.place()
        self.raise_()
        self.show()
        self.setFocus(Qt.FocusReason.PopupFocusReason)
        self.anchor.setChecked(True)
        filter_app_events(self)

    def close_card(self) -> None:
        if self.isHidden():
            return

        running_app().removeEventFilter(self)
        focus = QApplication.focusWidget()
        had_focus = focus is self or self.isAncestorOf(focus)
        self.hide()
        self.anchor.setChecked(False)
        if had_focus:
            self.anchor.setFocus(Qt.FocusReason.PopupFocusReason)

    def place(self) -> None:
        """Across the window, its bottom just above the button."""

        window = parent_of(self)
        # as far from either edge: the window's right margin holds its scroll
        # bar, and isn't its layout's
        margins = there(window.layout(), "The window has no layout").contentsMargins()
        width = window.width() - 2 * margins.left() + 2 * TIP_SHADOW
        height = self.heightForWidth(width)
        bottom = self.anchor.mapTo(window, self.anchor.rect().topLeft()).y()
        top = max(0, bottom - CARD_GAP + TIP_SHADOW - height)
        self.setGeometry(margins.left() - TIP_SHADOW, top, width, height)

    def eventFilter(self, watched: QObject | None, event: QEvent) -> bool:
        """The app's events while it is open."""

        kind = event.type()
        if watched is self.parentWidget() and kind == QEvent.Type.Resize:
            self.place()
        elif kind == QEvent.Type.KeyPress and self._is_esc_here(
            watched, cast("QKeyEvent", event)
        ):
            # not the window's Esc, which would close it
            self.close_card()
            return True
        elif (
            (watched is self.parentWidget() and kind == QEvent.Type.Hide)
            or (
                watched is self.anchor
                and kind == QEvent.Type.EnabledChange
                and not self.anchor.isEnabled()
            )
            or (kind == QEvent.Type.MouseButtonPress and not self._is_ours(watched))
        ):
            self.close_card()
        return False

    def _is_ours(self, watched: QObject | None) -> bool:
        """Inside the card, or its button, whose click closes it."""

        if not isinstance(watched, QWidget):
            return True
        return any(
            widget is watched or widget.isAncestorOf(watched)
            for widget in (self, self.anchor)
        )

    def _is_esc_here(self, watched: QObject | None, event: QKeyEvent) -> bool:
        return (
            event.key() == Qt.Key.Key_Escape
            and isinstance(watched, QWidget)
            and watched.window() is self.window()
        )

    def keyPressEvent(self, event: QKeyEvent) -> None:
        # Enter gives, as the button would
        if event.key() in {Qt.Key.Key_Return, Qt.Key.Key_Enter}:
            self.give()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        edge = TIP_SHADOW + 0.5
        box = QRectF(self.rect()).adjusted(edge, edge, -edge, -edge)
        paint_shadow(painter, box, CARD_RADIUS)
        painter.setPen(theme_color(self, "highlight"))
        painter.setBrush(theme_color(self, "base"))
        painter.drawRoundedRect(box, CARD_RADIUS, CARD_RADIUS)

    def _sync_button(self) -> None:
        self.button.setEnabled(bool(self.groups()))
