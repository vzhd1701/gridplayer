"""Reading what is added to a list, and a list again from its source, for the
List window."""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Protocol, cast

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from gridplayer.models.media_list import ListItem, ListSource, MediaList
from gridplayer.utils.media_lists.list_errors import ReadError, read_error_of
from gridplayer.utils.media_lists.list_progress import Throttled, reading_txt
from gridplayer.utils.media_lists.list_refresh import (
    Refreshed,
    in_source_order,
    linked,
    refreshed,
    reloaded,
    with_added,
)
from gridplayer.utils.off_thread import OffThread
from gridplayer.utils.qt import count_txt, translate

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path
    from uuid import UUID

    from gridplayer.dialogs.media_list import MediaListDialog
    from gridplayer.dialogs.media_list_lookups import ItemLookups

    # an item each of what was added, what could not be read as (where, why),
    # and the place it goes
    Added = tuple[tuple[ListItem, ...], tuple[tuple[str, str], ...], int | None]

    # the list, what it was read from, what is there now, and the list with
    # it; and when that was read, None where it was kept from before
    Compared = tuple[MediaList, ListSource, tuple[ListItem, ...], Refreshed | MediaList]
    ReadAgain = tuple[
        MediaList,
        ListSource,
        tuple[ListItem, ...],
        Refreshed | MediaList,
        int | None,
    ]

# Reading the list again, or what is added, is shown going on only once it
# has taken this long. A folder on the disk is read again sooner than that,
# and the buttons and the panel would blink.
READING_SHOWN_AFTER_MS = 500


@dataclass
class ListReading:
    """How the window reads what is added to a list, and a list again from
    where it came from; slow, so it does both off the interface thread.

    Each is told how far it has got with a progress of its own, which it
    passes on as list_progress.Throttled is told it, and which raises
    ReadingStopped where it was asked to stop.
    """

    # the items of files, folders, list files and links, and what of them
    # could not be read, as (where, why)
    expand: Callable[
        [list[str], Callable[..., None] | None],
        tuple[tuple[ListItem, ...], tuple[tuple[str, str], ...]],
    ]
    # what is where a list was read from now; raises for what cannot be read
    read_source: Callable[
        [ListSource, Callable[..., None] | None], tuple[ListItem, ...]
    ]
    # what was there the last time it was read, if that is kept; for putting
    # a list back in its source's order without reading it again
    kept_source: Callable[[ListSource], tuple[ListItem, ...] | None] | None = None
    # the kinds of files offered to add
    name_filters: list[str] = field(default_factory=list)
    # a video's picture, by its link; raises for what cannot be had. None
    # for none to be fetched
    fetch_thumbnail: Callable[[str], bytes] | None = None
    # what is known of items, looked up from their files and the sites they
    # are on, for as long as it takes: player/managers/list_info.py's
    # ItemLookups. None for nothing to be looked up
    lookups: ItemLookups | None = None


def _read_when(
    result: Refreshed | MediaList, read_at: int | None
) -> Refreshed | MediaList:
    """The list read again, saying when; as it was, where nothing was read
    for it: put in its source's order from what was kept."""

    if read_at is None:
        return result

    if isinstance(result, Refreshed):
        return dataclasses.replace(
            result,
            media_list=result.media_list.model_copy(update={"read_at": read_at}),
        )

    return result.model_copy(update={"read_at": read_at})


# how the list is told apart from what its source has now, by how it is
# read again
_MERGES = {
    "refresh": refreshed,
    "subfolders": refreshed,
    "reload": reloaded,
    "order": in_source_order,
    "link": linked,
}


class ReadLists(Protocol):
    """What the reader needs of the playlist's lists."""

    def tell_added(self, list_id: UUID, keys: Iterable[int]) -> None: ...

    def stop_reading(self, list_id: UUID) -> None: ...

    def is_being_read(self, list_id: UUID) -> bool: ...

    def read_error(self, list_id: UUID) -> ReadError | None: ...

    def remember_read_error(self, list_id: UUID, error: ReadError) -> None: ...

    def forget_read_error(self, list_id: UUID) -> None: ...


class ListReader(QObject):
    """Reads what is added to the window's list, and the list again from
    where it came from, off the interface thread: one thing at a time, the
    list left as it is meanwhile.

    A part of the List window, which it reaches by its public names only
    (`self._window`); what shows on it is told by signals."""

    # reading started or ended, has gone on for long enough to be shown, or
    # what the list could not be read for is another
    changed = pyqtSignal()

    # how far reading has got: what to say, and in percent where that is
    # known, or 0
    progressed = pyqtSignal(str, int)

    # how far reading has got, from the thread reading: which reading it
    # is, and what it says; see list_progress.Throttled
    _told = pyqtSignal(int, str, object, object)

    def __init__(
        self, window: MediaListDialog, registry: ReadLists, reading: ListReading
    ) -> None:
        super().__init__(window)

        self._window = window
        self._registry = registry
        self._list_id = window.list_id
        self._reading = reading

        # closed: what is read after that has no list to go on
        self._is_closed = False

        # each reading by a number of its own, for what an earlier one finds
        # once it was stopped to be let go of, and what to set to stop it
        self._background = OffThread(self)
        self._background.done.connect(self._on_read)
        self._read_serial = 0
        self._read_stop: threading.Event | None = None

        # the reading waited for done elsewhere: a linked list read again
        # from its source as the playlist opens
        self._is_read_elsewhere = False

        # what the list could not be read from its source for, said until it
        # is read or put away; and how it was last read, and from what, for
        # Try Again: the list's own source for None
        self._error: ReadError | None = None
        self._last_read: tuple[str, ListSource | None] = ("refresh", None)

        # shown to be going on, once it has for a while
        self._is_shown = False
        self._shown_timer = QTimer(self)
        self._shown_timer.setSingleShot(True)
        self._shown_timer.setInterval(READING_SHOWN_AFTER_MS)
        self._shown_timer.timeout.connect(self._show)

        self._told.connect(self._on_told)

    @property
    def is_reading(self) -> bool:
        return self._read_stop is not None

    @property
    def is_reading_shown(self) -> bool:
        """Whether it has gone on for long enough to be shown."""

        return self._is_shown

    @property
    def error(self) -> ReadError | None:
        """What the list could not be read from its source for, the last
        time it was read."""

        return self._error

    def open(self) -> None:
        """The window opened on a list still being read again as the
        playlist opened, or that could not be read then."""

        if self._registry.is_being_read(self._list_id):
            self.on_read_elsewhere(self._list_id)
        else:
            self._show_kept_error()

    def close(self) -> None:
        self._is_closed = True

        # a read still going is stopped: what it finds has nowhere to go
        if self._read_stop is not None:
            self._read_stop.set()

    def add(self, uris: Iterable[str | Path], place: int | None = None) -> None:
        """Files, folders, list files and links put on the list: before
        that place on it, or after the rest."""

        tell = self._start()
        self._background.run(
            self._name("add"),
            self._expand_at,
            list(map(str, uris)),
            place,
            tell,
        )

    def read_again(self, how: str, source: ListSource | None = None) -> None:
        """Refreshed, the viewer's changes kept; reloaded, undone; or put in
        the source's order. From source where given rather than the list's
        own, the list's from then on once it is read."""

        media_list = self._window.media_list
        read_from = media_list.source if source is None else source

        if read_from is None or self.is_reading:
            return

        self.show_error(None)
        self._last_read = (how, source)

        tell = self._start()
        self._background.run(
            self._name(how),
            self._read_source,
            read_from,
            media_list,
            tell,
            how,
        )

    def try_again(self) -> None:
        self.read_again(*self._last_read)

    def stop(self) -> None:
        if self._read_stop is None:
            return

        if self._is_read_elsewhere:
            self._is_read_elsewhere = False
            self._registry.stop_reading(self._list_id)
            self._window.take_as_it_was()

        self._read_stop.set()

        # what it finds yet is let go of
        self._read_serial += 1

        self._finish()
        self._window.say(translate("Dialog - List", "Stopped"))

    def show_error(self, error: ReadError | None) -> None:
        self._error = error
        self.changed.emit()

    def forget_error(self) -> None:
        """Put away by the viewer."""

        self._registry.forget_read_error(self._list_id)
        self.show_error(None)

    def on_read_elsewhere(self, list_id: UUID) -> None:
        """The list read again from its source as the playlist opens:
        waited for as for a reading of the window's own, Stop stopping it;
        and what it could not be read for, once it is over."""

        if list_id != self._list_id or self._is_closed:
            return

        is_read = self._registry.is_being_read(list_id)

        if is_read and not self.is_reading:
            self._is_read_elsewhere = True
            self._start()
            return

        if is_read or not self._is_read_elsewhere:
            return

        self._is_read_elsewhere = False
        self._window.take_as_it_was()
        self._finish()
        self._show_kept_error()

    def on_progress_elsewhere(
        self, list_id: UUID, what: str, count: int, of: int | None
    ) -> None:
        if list_id == self._list_id and self._is_read_elsewhere:
            self.progressed.emit(*reading_txt(what, count, of))

    def _show_kept_error(self) -> None:
        """Why the list could not be read again the last time, as the
        playlist opened or from this window: Try Again reads it again."""

        error = self._registry.read_error(self._list_id)

        if error is not None:
            self._last_read = ("refresh", None)

        self.show_error(error)

    def _start(self) -> Throttled:
        """The list left as it is while it is read again, or added to: how
        far reading has got shown instead, once it has taken a while. What
        is to be told it."""

        self._read_serial += 1
        self._read_stop = threading.Event()

        #: while the list is read from its source
        self.progressed.emit(translate("Dialog - List", "Reading…"), 0)
        self.changed.emit()
        self._shown_timer.start()

        serial = self._read_serial

        return Throttled(
            lambda what, count, of=None: self._told.emit(serial, what, count, of),
            stop=self._read_stop,
        )

    def _name(self, what: str) -> str:
        return f"{what}:{self._read_serial}"

    def _show(self) -> None:
        self._is_shown = True
        self.changed.emit()

    def _finish(self) -> None:
        self._shown_timer.stop()
        self._is_shown = False
        self._read_stop = None

        self.changed.emit()

    def _on_told(self, serial: int, what: str, count: int, of: int | None) -> None:
        if serial != self._read_serial or not self.is_reading:
            return

        if what == "comparing":
            self.progressed.emit(
                #: while what was read is compared with the items already on the list
                translate("Dialog - List", "Comparing with the list…"),
                0,
            )
            return

        self.progressed.emit(*reading_txt(what, count, of))

    def _expand_at(
        self, uris: list[str], place: int | None, tell: Callable[..., None]
    ) -> Added:
        items, failed = self._reading.expand(uris, tell)

        return items, failed, place

    def _read_source(
        self,
        source: ListSource,
        media_list: MediaList,
        tell: Callable[..., None],
        how: str,
    ) -> ReadAgain:
        """What is where the list came from, as it is now, and the list with
        it: told apart off the interface thread too, a channel list taking
        a second or so."""

        fresh = None

        # the order it had then is the order it has: a site's list of
        # thousands takes a minute to read again
        if how == "order" and self._reading.kept_source is not None:
            fresh = self._reading.kept_source(source)

        # when it was read, for the list to say; not where nothing was
        read_at = None

        if fresh is None:
            fresh = self._reading.read_source(source, tell)
            read_at = int(time.time())

        return (*self._compared(media_list, source, fresh, tell, how), read_at)

    def _compared_again(
        self,
        media_list: MediaList,
        source: ListSource,
        fresh: tuple[ListItem, ...],
        read_at: int | None,
        how: str,
    ) -> ReadAgain:
        return (
            *self._compared(media_list, source, fresh, lambda *_: None, how),
            read_at,
        )

    def _compared(
        self,
        media_list: MediaList,
        source: ListSource,
        fresh: tuple[ListItem, ...],
        tell: Callable[..., None],
        how: str,
    ) -> Compared:
        tell("comparing", 0)

        merge = _MERGES[how]

        # read from a source other than its own, it has that one now
        read_from = (
            media_list
            if source == media_list.source
            else media_list.model_copy(update={"source": source})
        )

        return media_list, source, fresh, merge(read_from, fresh)

    def _refreshed(self, result: Refreshed) -> None:
        self._window.apply(result.media_list, picked=self._window.picked_keys())

        if result.added or result.gone:
            self._window.say(
                #: status line at the bottom of the List window, after the list is read
                #: again from its source: items new to it, and items no longer in it
                translate("Dialog - List", "New: {ADDED} · Gone: {GONE}").format(
                    ADDED=count_txt(result.added), GONE=count_txt(result.gone)
                )
            )
        else:
            #: status line at the bottom of the List window: the list was read again and
            #: nothing had changed
            self._window.say(translate("Dialog - List", "Nothing new"))

    def _reloaded(self, media_list: MediaList) -> None:
        self._window.apply(media_list, picked=self._window.picked_keys())

        self._window.say(
            #: status line at the bottom of the List window: the list was put back to
            #: what its source has; COUNT is how many items
            translate("Dialog - List", "Reloaded: {COUNT}").format(
                COUNT=count_txt(len(media_list.items))
            )
        )

    def _on_read(self, name: str, result: Any, error: Exception | None) -> None:
        what, _, serial = name.partition(":")

        if self._is_closed or not self.is_reading or int(serial) != self._read_serial:
            return

        if what in _MERGES and error is None:
            media_list, source, fresh, compared, read_at = result

            # changed meanwhile, a cell learning how long an item is: told
            # apart again from the list as it is now
            if self._window.media_list is not media_list:
                self._background.run(
                    name,
                    self._compared_again,
                    self._window.media_list,
                    source,
                    fresh,
                    read_at,
                    what,
                )
                return

            # which of the two goes by how it was read, as what is done with it
            result = cast("Any", _read_when(compared, read_at))

        self._finish()

        if error is not None:
            if what in _MERGES:
                read_error = read_error_of(error, self._window.media_list.source)
                self._registry.remember_read_error(self._list_id, read_error)
                self.show_error(read_error)
            else:
                self._window.say(
                    #: status line at the bottom of the List window; WHAT is the files
                    #: or links that failed, or the error
                    translate("Dialog - List", "Could not be read: {WHAT}").format(
                        WHAT=str(error)
                    )
                )
            return

        if what in _MERGES:
            self._registry.forget_read_error(self._list_id)

        if what in {"refresh", "subfolders"}:
            self._refreshed(result)
        elif what == "link":
            self._window.apply(result.media_list, picked=self._window.picked_keys())
            self._window.say(translate("Dialog - List", "Linked"))
        elif what == "reload":
            self._reloaded(result)
        elif what == "order":
            self._window.apply(result, picked=self._window.picked_keys())
            #: status line at the bottom of the List window: the items were put back in
            #: the order their source has them
            self._window.say(translate("Dialog - List", "In the source's order"))
        else:
            self._added(result)

    def _added(self, result: Added) -> None:
        items, failed, place = result

        media_list = self._window.media_list

        if items:
            media_list, added = with_added(media_list, items, place)

            self._window.apply(media_list, picked=[item.key for item in added])
            self._registry.tell_added(self._list_id, [item.key for item in added])

        if failed:
            self._window.say(
                #: status line at the bottom of the List window; WHAT is the files or
                #: links that failed, or the error
                translate("Dialog - List", "Could not be read: {WHAT}").format(
                    WHAT=", ".join(where for where, _why in failed)
                )
            )
        elif items:
            self._window.say(
                #: status line at the bottom of the List window: how many items were put
                #: on the list
                translate("Dialog - List", "Added: {COUNT}").format(
                    COUNT=count_txt(len(items))
                )
            )
        else:
            #: status line at the bottom of the List window: nothing given could be put
            #: on the list
            self._window.say(translate("Dialog - List", "Nothing to add"))
