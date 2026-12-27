"""When a list was last read from its source, and how often it is read again,
in the List window."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import QDateTime, QLocale, QTimer
from PyQt6.QtGui import QIcon

from gridplayer.dialogs.media_list_buttons import FittedButton
from gridplayer.dialogs.media_list_txts import published_txt
from gridplayer.dialogs.update_every import UpdateEveryDialog, every_txt, in_txt
from gridplayer.models.media_list import MediaList
from gridplayer.params.settings_fields.choices import list_update_txts
from gridplayer.params.static import ListSourceKind, ListUpdate
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.media_lists.list_update import (
    INTERVALS_S,
    interval_of,
    is_short,
    next_update_at,
    update_of,
)
from gridplayer.utils.qt import translate
from gridplayer.widgets.custom_menu import CustomMenu, checked_icon

if TYPE_CHECKING:
    from collections.abc import Callable

    from PyQt6.QtWidgets import QMenu

    from gridplayer.dialogs.media_list import MediaListDialog


# how often how long ago the list was read is said again
UPDATED_REFRESH_MS = 30_000

# what Custom… starts from, for a list read only as the playlist loads
DEFAULT_CUSTOM_UPDATE_S = 3600


class UpdateButton(FittedButton):
    """Says how long ago the list was read; for a linked list, how often it
    is read again is picked from it."""

    def __init__(self, window: MediaListDialog) -> None:
        super().__init__()

        self._window = window

        self._menu = CustomMenu(parent=self)
        self._menu.aboutToShow.connect(lambda: self.fill_menu(self._menu))

        # how long ago it was read said again every so often
        self._timer = QTimer(self)
        self._timer.setInterval(UPDATED_REFRESH_MS)
        self._timer.timeout.connect(self.show_state)
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def show_state(self) -> None:
        """When the list was last read from its source, how long ago, and
        under the pointer the date and time of it and when it is read
        next; for a linked list, a button to pick how often it is read
        again."""

        media_list = self._window.media_list
        source = media_list.source
        read_at = media_list.read_at if source is not None else None

        is_choosable = source is not None and media_list.is_linked
        self.set_choosable(is_choosable)
        self.setMenu(self._menu if is_choosable else None)

        if read_at is None:
            # not known when it was read: still how often it is to be
            update_txt = translate("Dialog - List", "Update")
            self.set_texts(*([update_txt] if is_choosable else []))
            self.setToolTip("")
            return

        if time.time() - read_at < 60:
            #: on the Refresh button: when the list was last read from its source
            text = translate("Dialog - List", "Updated just now")
            #: the same, short, where the Refresh button has no room for more
            short = translate("Dialog - List", "just now")
        else:
            short = published_txt(read_at)
            #: on the Refresh button; WHEN is as "3 days ago"
            text = translate("Dialog - List", "Updated {WHEN}").format(WHEN=short)

        when = QLocale().toString(
            QDateTime.fromSecsSinceEpoch(read_at), QLocale.FormatType.ShortFormat
        )
        lines = [translate("Dialog - List", "Last updated: {DATE}").format(DATE=when)]

        if is_choosable:
            lines.append(self._next_update_txt(media_list))

        # how long ago alone where there is no room for more
        self.set_texts(text, short)
        self.setToolTip("\n".join(lines))

    def _next_update_txt(self, media_list: MediaList) -> str:
        playlist_update = PlaylistSettings().get("playlist/list_update")
        update = update_of(media_list, playlist_update)

        if update == ListUpdate.MANUAL:
            #: tooltip of the Refresh button: the list is read again only when it is
            #: pressed
            return translate("Dialog - List", "Updates only on Refresh")

        next_at = next_update_at(media_list, playlist_update)

        if next_at is None:
            #: tooltip of the Refresh button
            return translate("Dialog - List", "Next update: when the playlist opens")

        #: tooltip of the Refresh button; WHEN is as "in 5 minutes", or "soon"
        return translate("Dialog - List", "Next update: {WHEN}").format(
            WHEN=in_txt(next_at - time.time())
        )

    def fill_menu(self, menu: QMenu) -> None:
        """How often the list is read again, as the playlist says or its
        own: the one it is checked; those more often than a site may like,
        for a list from a link, with the warning sign."""

        menu.clear()

        media_list = self._window.media_list
        source = media_list.source
        playlist_update = PlaylistSettings().get("playlist/list_update")
        names = list_update_txts()
        is_free = not self._window.is_reading

        blank = QIcon.fromTheme("empty")
        choice = checked_icon(blank, is_choice=True)
        warned = checked_icon(QIcon.fromTheme("warning"), is_choice=True)

        def add(
            title: str,
            interval_s: int | None,
            is_checked: bool,
            slot: Callable[[], object],
        ) -> None:
            icon = warned if is_short(interval_s, source) else choice
            action = menu.addAction(icon, title, slot)
            action.setCheckable(True)
            action.setChecked(is_checked)
            action.setEnabled(is_free)

        add(
            translate("Dialog - List", "Playlist default ({UPDATE})").format(
                UPDATE=names[playlist_update]
            ),
            INTERVALS_S.get(playlist_update),
            media_list.update is None,
            lambda: self._set_update(None),
        )

        menu.addSeparator()

        for update in (
            ListUpdate.ON_LOAD,
            ListUpdate.FIVE_MINUTES,
            ListUpdate.FIFTEEN_MINUTES,
            ListUpdate.HOURLY,
            ListUpdate.SIX_HOURS,
            ListUpdate.DAILY,
        ):
            add(
                names[update],
                INTERVALS_S.get(update),
                media_list.update == update,
                lambda update=update: self._set_update(update),
            )

        # one of the viewer's own, said as it is, and Custom… to set another
        if media_list.update == ListUpdate.CUSTOM and media_list.update_every_s:
            add(
                every_txt(media_list.update_every_s),
                media_list.update_every_s,
                True,
                lambda: None,
            )

        menu.addAction(
            blank, translate("Dialog - List", "Custom…"), self._choose_update
        ).setEnabled(is_free)

        menu.addSeparator()

        add(
            names[ListUpdate.MANUAL],
            None,
            media_list.update == ListUpdate.MANUAL,
            lambda: self._set_update(ListUpdate.MANUAL),
        )

    def _set_update(
        self, update: ListUpdate | None, every_s: int | None = None
    ) -> None:
        """How often the list is read again from now on: its own, or as
        the playlist says for None."""

        if self._window.is_reading:
            return

        self._window.apply(
            self._window.media_list.model_copy(
                update={"update": update, "update_every_s": every_s}
            )
        )
        self.show_state()

    def _choose_update(self) -> None:
        """How often, as the viewer says: every so many minutes, hours or
        days."""

        media_list = self._window.media_list
        playlist_update = PlaylistSettings().get("playlist/list_update")

        every_s = self._ask_update_every(
            interval_of(media_list, playlist_update) or DEFAULT_CUSTOM_UPDATE_S,
            media_list.source is not None
            and media_list.source.kind == ListSourceKind.URL,
        )

        if every_s is not None:
            self._set_update(ListUpdate.CUSTOM, every_s)

    def _ask_update_every(self, every_s: int, is_from_site: bool) -> int | None:
        return UpdateEveryDialog.ask(every_s, is_from_site, parent=self._window)
