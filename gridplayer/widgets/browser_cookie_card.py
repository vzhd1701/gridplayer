from collections.abc import Sequence

from PyQt6.QtCore import QDate, QDateTime, QLocale, pyqtSignal
from PyQt6.QtGui import QIcon, QPainter, QPaintEvent
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from gridplayer.models.browser_cookie_source import BrowserCookieSource
from gridplayer.params.theme import set_secondary
from gridplayer.utils.net.browser_cookies import LastRead
from gridplayer.utils.qt import bold, translate
from gridplayer.widgets.settings_controls import (
    ICON_BUTTON_SIZE,
    icon_button,
    paint_card,
    theme_color,
)
from gridplayer.widgets.settings_form import ROW_HEIGHT, ROW_MARGINS

# the rows under the browser's, lower: the page's room is the table's
INFO_ROW_HEIGHT = 32
INFO_ROW_MARGINS = (14, 4, 10, 4)
ROW_SPACING = 8
ICON_PX = 16
# sites named on the card; the rest are counted
SITES_SHOWN = 3


class BrowserCookieCard(QWidget):
    """The browser the cookies of some sites are taken from again, on the
    Cookies page: which one, for which sites, and how its last read went.

    It shows what it is given; the cookie list beside it does the work.
    """

    import_clicked = pyqtSignal()
    read_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._source = BrowserCookieSource()
        self._count = 0
        self._outcome: LastRead | None = None
        self._is_reading = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)

        self.head = self._ui_head()
        self.sites_row = self._ui_sites_row()
        self.read_row = self._ui_read_row()

        lay.addWidget(self.head)
        lay.addWidget(self.sites_row)
        lay.addWidget(self.read_row)

        bold(self.title)
        for label in self.names:
            set_secondary(label)
        set_secondary(self.invite)
        set_secondary(self.error)

        self._render()

    def _ui_head(self) -> QWidget:
        self.icon = QLabel()
        self.icon.setPixmap(QIcon.fromTheme("browser-window").pixmap(ICON_PX))

        # nothing taken from a browser yet
        self.invite = QLabel(
            translate(
                "SettingsDialog - Cookies",
                "Take your logins from a browser and keep them up to date.",
            )
        )
        self.invite.setWordWrap(True)
        self.invite.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        # under "From browser", which says from where
        self.import_button = QPushButton(
            translate("SettingsDialog - Cookies", "Import")
        )
        self.import_button.setAutoDefault(False)
        self.import_button.clicked.connect(self.import_clicked)

        # taken from one
        self.title = QLabel()
        self.read_button = QPushButton(
            QIcon.fromTheme("reload"), translate("SettingsDialog - Cookies", "Read now")
        )
        self.read_button.setAutoDefault(False)
        self.read_button.clicked.connect(self.read_clicked)

        self.change_button = QPushButton(
            translate("SettingsDialog - Cookies", "Change...")
        )
        self.change_button.setAutoDefault(False)
        self.change_button.clicked.connect(self.import_clicked)

        self.stop_button = icon_button(
            "cross", translate("SettingsDialog - Cookies", "Stop reading the browser")
        )
        self.stop_button.clicked.connect(self.stop_clicked)

        self.help_button = icon_button(
            "question", translate("SettingsDialog - Cookies", "How it works")
        )

        for button in (self.import_button, self.read_button, self.change_button):
            button.setFixedHeight(ICON_BUTTON_SIZE.height())

        return _row(
            self.icon,
            self.invite,
            self.title,
            None,
            self.import_button,
            self.change_button,
            self.stop_button,
            self.help_button,
        )

    def _ui_sites_row(self) -> QWidget:
        self.sites_name = QLabel(translate("SettingsDialog - Cookies", "Sites"))
        # the first few, the rest counted, and all of them in the tooltip
        self.sites = QLabel()
        self.sites.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.count = QLabel()

        return _info_row(self.sites_name, self.sites, self.count)

    def _ui_read_row(self) -> QWidget:
        self.read_name = QLabel(translate("SettingsDialog - Cookies", "Last read"))
        self.when = QLabel()
        self.error = QLabel()
        self.error.setWordWrap(True)

        told = QWidget()
        told.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        told_lay = QVBoxLayout(told)
        told_lay.setContentsMargins(0, 0, 0, 0)
        told_lay.setSpacing(2)
        told_lay.addWidget(self.when)
        told_lay.addWidget(self.error)

        return _info_row(self.read_name, told, self.read_button)

    @property
    def names(self) -> tuple[QLabel, ...]:
        return self.sites_name, self.read_name

    def show_source(
        self,
        source: BrowserCookieSource,
        count: int,
        outcome: LastRead | None,
        *,
        is_reading: bool = False,
    ) -> None:
        """What the list has: the source, how many of its cookies are
        stored, how its last read went, and whether one is going on."""

        self._source = source
        self._count = count
        self._outcome = outcome
        self._is_reading = is_reading

        self._render()

    def _render(self) -> None:
        source = self._source
        is_set = source.is_set

        self.invite.setVisible(not is_set)
        self.import_button.setVisible(not is_set)

        for widget in (
            self.title,
            self.change_button,
            self.stop_button,
            self.sites_row,
            self.read_row,
        ):
            widget.setVisible(is_set)

        if not is_set:
            self.update()
            return

        self.title.setText(source.title)
        self.title.setToolTip(source.path)
        self.sites.setText(_sites_text(source.sites))
        self.sites.setToolTip(
            ", ".join(source.sites) if len(source.sites) > SITES_SHOWN else ""
        )
        self.count.setText(
            translate("SettingsDialog - Cookies", "Cookies: {COOKIES}").format(
                COOKIES=self._count
            )
        )

        self.read_button.setEnabled(not self._is_reading)
        self.when.setText(self._when_text())

        outcome = self._outcome
        is_failed = not self._is_reading and outcome is not None and outcome.error
        self.error.setText(outcome.error if is_failed else "")
        self.error.setVisible(bool(is_failed))

        width = max(label.sizeHint().width() for label in self.names)
        for label in self.names:
            label.setFixedWidth(width)

        self.update()

    def _when_text(self) -> str:
        if self._is_reading:
            return translate("SettingsDialog - Cookies", "Reading...")

        outcome = self._outcome

        if outcome is None:
            return translate("SettingsDialog - Cookies", "Not since GridPlayer started")

        when = _moment_text(outcome.at)

        if outcome.error:
            #: in "Last read" on the Cookies page: WHEN is as "Today, 14:02"
            return translate("SettingsDialog - Cookies", "{WHEN}, failed").format(
                WHEN=when
            )

        return when

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = paint_card(self)

        # a line between the rows, as a card of settings has
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(theme_color(self, "window"))
        for row in (self.sites_row, self.read_row):
            if row.isVisible():
                top = row.geometry().top()
                painter.drawLine(1, top, self.width() - 2, top)


def _info_row(*widgets: QWidget | None) -> QWidget:
    return _row(*widgets, height=INFO_ROW_HEIGHT, margins=INFO_ROW_MARGINS)


def _row(
    *widgets: QWidget | None,
    height: int = ROW_HEIGHT,
    margins: tuple[int, int, int, int] = ROW_MARGINS,
) -> QWidget:
    """A row of the card; None is the room that pushes the rest right."""

    row = QWidget()
    row.setMinimumHeight(height)

    lay = QHBoxLayout(row)
    lay.setContentsMargins(*margins)
    lay.setSpacing(ROW_SPACING)

    for widget in widgets:
        if widget is None:
            lay.addStretch()
        else:
            lay.addWidget(widget)

    return row


def _sites_text(sites: Sequence[str]) -> str:
    shown = ", ".join(sites[:SITES_SHOWN])
    others = len(sites) - SITES_SHOWN

    if others <= 0:
        return shown

    #: the sites read from the browser: SITES is as "youtube.com, google.com,
    #: x.com", COUNT the number of the other sites
    return translate("SettingsDialog - Cookies", "{SITES} + {COUNT} more").format(
        SITES=shown, COUNT=others
    )


def _moment_text(at: float) -> str:
    moment = QDateTime.fromSecsSinceEpoch(int(at))
    locale = QLocale()

    if moment.date() == QDate.currentDate():
        #: when the cookies were last read: TIME is as "14:02"
        return translate("SettingsDialog - Cookies", "Today, {TIME}").format(
            TIME=locale.toString(moment.time(), QLocale.FormatType.ShortFormat)
        )

    return locale.toString(moment, QLocale.FormatType.ShortFormat)
