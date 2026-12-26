"""How far looking up what is known of a list's items has got, in the List window."""

from collections.abc import Iterable
from typing import Protocol
from uuid import UUID

from PyQt6.QtCore import QSize, Qt, pyqtBoundSignal, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QToolButton, QWidget

from gridplayer.models.media_list import ListItem
from gridplayer.utils.qt import count_txt, translate
from gridplayer.widgets.elided_label import ElidedLabel

# how high a progress bar is in the window
PROGRESS_BAR_HEIGHT_PX = 8

# the sign on the button stopping a lookup, in the line under the list
LOOKUP_ICON_PX = 14


class LookupState(Protocol):
    """How far looking up a list's items has got."""

    @property
    def count(self) -> int: ...

    @property
    def done(self) -> int: ...

    @property
    def is_details(self) -> bool: ...

    @property
    def refused(self) -> str | None: ...


class ItemLookups(Protocol):
    """What the window needs of what looks up lists' items."""

    @property
    def changed(self) -> pyqtBoundSignal: ...

    @property
    def finished(self) -> pyqtBoundSignal: ...

    @property
    def learned(self) -> pyqtBoundSignal: ...

    def look_up(
        self, list_id: UUID, items: Iterable[ListItem], is_missing_only: bool
    ) -> None: ...

    def state(self, list_id: UUID) -> LookupState | None: ...

    def try_again(self, list_id: UUID) -> None: ...

    def stop(self, list_id: UUID) -> None: ...


class LookupLine(QWidget):
    """The line under the list, in place of the count while its items are
    looked up; hidden while they are not."""

    # it came or went
    shown = pyqtSignal(bool)

    # what is to be said once it is gone
    said = pyqtSignal(str)

    def __init__(self, lookups: ItemLookups | None, list_id: UUID) -> None:
        """lookups: see ListReading.lookups."""

        super().__init__()

        self._lookups = lookups
        self._list_id = list_id

        self._label = QLabel()
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(PROGRESS_BAR_HEIGHT_PX)
        # what a site that turned lookups away says, in the bar's place
        self._refused = ElidedLabel()
        self._button = QToolButton()
        self._button.setAutoRaise(True)
        self._button.setIconSize(QSize(LOOKUP_ICON_PX, LOOKUP_ICON_PX))
        self._button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

        lookup = QHBoxLayout(self)
        lookup.setContentsMargins(0, 0, 0, 0)
        lookup.setSpacing(8)
        lookup.addWidget(self._label)
        lookup.addWidget(self._bar, 1)
        lookup.addWidget(self._refused, 1)
        lookup.addWidget(self._button)
        self.hide()

        self._button.clicked.connect(self._on_button)

    def on_changed(self, list_id: UUID) -> None:
        if list_id == self._list_id:
            self.show_state()

    def on_finished(
        self, list_id: UUID, found: int, not_found: int, without_details: int
    ) -> None:
        if list_id != self._list_id:
            return

        self.show_state()

        if not found and not not_found:
            #: status line at the bottom of the List window, after Get Info: every item
            #: already has its titles and details
            self.said.emit(translate("Dialog - List", "Nothing to look up"))
            return

        if not_found:
            #: status line at the bottom of the List window, after Get Info: items whose
            #: details were found, and items that were not
            txt = translate(
                "Dialog - List", "Looked up: {FOUND} · Not found: {MISSING}"
            ).format(FOUND=count_txt(found), MISSING=count_txt(not_found))
        else:
            #: status line at the bottom of the List window, after Get Info: items whose
            #: details were found
            txt = translate("Dialog - List", "Looked up: {COUNT}").format(
                COUNT=count_txt(found)
            )

        # the rest of them known, from YouTube's list of them
        if without_details:
            txt = "{} · {}".format(
                txt,
                #: added to the line above: items found without a view count or a date
                #: put up
                translate("Dialog - List", "No views or dates: {COUNT}").format(
                    COUNT=count_txt(without_details)
                ),
            )

        self.said.emit(txt)

    def show_state(self) -> None:
        """How far looking up the items has got, in the line under the list
        in place of the count; what a site that turned it away says, with
        the button to try again."""

        state = None if self._lookups is None else self._lookups.state(self._list_id)

        self.setVisible(state is not None)
        self.shown.emit(state is not None)

        if state is None:
            return

        button = self._button
        is_refused = state.refused is not None

        self._label.setVisible(not is_refused)
        self._bar.setVisible(not is_refused)
        self._refused.setVisible(is_refused)

        if is_refused:
            self._refused.setText(
                #: Get Info was stopped by the site; SITE is as "YouTube"
                translate(
                    "Dialog - List",
                    "{SITE} is blocking requests. Stopped at {DONE} of {COUNT}.",
                ).format(
                    SITE=state.refused,
                    DONE=count_txt(state.done),
                    COUNT=count_txt(state.count),
                )
            )

            button.setIcon(QIcon.fromTheme("reload"))
            button.setText(translate("Dialog - List", "Try Again"))
            button.setToolTip(
                translate(
                    "Dialog - List",
                    "Try again. Sites usually allow it after a while.",
                )
            )
            return

        if state.is_details:
            #: progress of Get Info
            text = translate(
                "Dialog - List", "Getting views and dates: {DONE} of {COUNT}"
            )
        elif state.count:
            #: progress of Get Info
            text = translate("Dialog - List", "Getting info: {DONE} of {COUNT}")
        else:
            #: progress of Get Info, before it knows how many
            text = translate("Dialog - List", "Getting info…")

        self._label.setText(
            text.format(DONE=count_txt(state.done), COUNT=count_txt(state.count))
        )

        if state.count:
            self._bar.setRange(0, state.count)
            self._bar.setValue(state.done)
        else:
            self._bar.setRange(0, 0)

        button.setIcon(QIcon.fromTheme("close"))
        button.setText(translate("Dialog - List", "Stop"))
        button.setToolTip(translate("Dialog - List", "Stop and keep what was found"))

    def _on_button(self) -> None:
        lookups = self._lookups
        state = None if lookups is None else lookups.state(self._list_id)

        if lookups is None or state is None:
            return

        if state.refused is not None:
            lookups.try_again(self._list_id)
            return

        lookups.stop(self._list_id)
        self.said.emit(translate("Dialog - List", "Stopped"))
