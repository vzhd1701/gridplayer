"""The pictures of the videos in the List window, fetched as their rows come near."""

import time
from collections.abc import Callable

from PyQt6.QtCore import QObject, QTimer

from gridplayer.dialogs.media_list_model import THUMBNAIL_ROLE, Column, ListItemsModel
from gridplayer.dialogs.media_list_rows import THUMBNAIL_SIZE
from gridplayer.dialogs.media_list_table import ItemList
from gridplayer.utils.video.thumbnails import ThumbnailLoader

# A row's picture is fetched once the row has been near this long: in sight,
# or this many views of rows above or below them, to be there by the time
# they are scrolled to. A list scrolled through quickly fetches none of the
# pictures that went by. Which rows are near is looked at every so often
# while any wait for theirs.
THUMBNAIL_SETTLE_MS = 1000
THUMBNAIL_CHECK_MS = 250
THUMBNAIL_AHEAD_VIEWS = 2


class ListThumbnails(QObject):
    """Has the pictures fetched of the rows in sight in the table, and of those
    near them."""

    def __init__(
        self,
        table: ItemList,
        model: ListItemsModel,
        fetch: Callable[[str], bytes],
        parent: QObject,
    ) -> None:
        super().__init__(parent)

        self._table = table
        self._model = model

        self._is_shown = False
        self._is_stopped = False

        self.loader = ThumbnailLoader(fetch, THUMBNAIL_SIZE * 2, self)
        self.loader.loaded.connect(self._on_loaded)

        # the rows near with their pictures still to be fetched, since when;
        # looked at every so often while there are any. The ones near as the
        # pictures are first shown are fetched at once: nothing was scrolled
        # past to get there
        self._near_since: dict[str, float] = {}
        self._is_first_sight = True
        self._sight_timer = QTimer(self)
        self._sight_timer.setInterval(THUMBNAIL_CHECK_MS)
        self._sight_timer.timeout.connect(self._fetch_near)
        self._first_sight_timer = QTimer(self)
        self._first_sight_timer.setSingleShot(True)
        self._first_sight_timer.setInterval(0)
        self._first_sight_timer.timeout.connect(self._fetch_near)

        table.row_delegate.thumbnails = self.loader
        # what is near changes as the list is scrolled, resized, found in
        table.row_delegate.picture_wanted.connect(self._watch)
        table.verticalScrollBar().valueChanged.connect(self._watch)
        table.verticalScrollBar().rangeChanged.connect(self._watch)
        model.modelReset.connect(self._watch)
        model.layoutChanged.connect(self._watch)

    def set_shown(self, is_shown: bool) -> None:
        """Whether the list is looked at by its pictures."""

        self._is_shown = is_shown

        if is_shown:
            self._is_first_sight = True

    def stop(self) -> None:
        self._is_stopped = True

        self.loader.stop()
        self._sight_timer.stop()
        self._first_sight_timer.stop()

    def _on_loaded(self, _url: str) -> None:
        """A picture came, or will not: its row drawn again, where it is."""

        self._table.viewport().update()

    def _watch(self, *_: object) -> None:
        """The rows near looked at every so often, while their pictures are
        to be shown."""

        if not self._is_shown:
            return

        if not self._sight_timer.isActive():
            self._sight_timer.start()

        if self._is_first_sight:
            self._first_sight_timer.start()

    def _fetch_near(self) -> None:
        """The pictures of the rows near for long enough fetched, the ones
        in sight first; the rest waited for while they stay near, and
        forgotten once they are not."""

        if self._is_stopped or not self._is_shown:
            self._sight_timer.stop()
            return

        # not laid out yet, to tell what is in sight
        if not self._table.isVisible():
            return

        near = self._near()

        self.loader.let_go_except(near)

        now = time.monotonic()
        settle = THUMBNAIL_SETTLE_MS / 1000

        waiting = {}

        for url in near:
            if not self.loader.is_to_fetch(url):
                continue

            since = self._near_since.get(url, now)

            if self._is_first_sight or now - since >= settle:
                self.loader.fetch(url)
            else:
                waiting[url] = since

        self._is_first_sight = False
        self._near_since = waiting

        if not waiting:
            self._sight_timer.stop()

    def _near(self) -> list[str]:
        """The pictures of the rows near: the ones in sight, then the views
        of rows below them, then above, the nearest first."""

        count = self._model.rowCount()

        if not count:
            return []

        table = self._table
        first = table.rowAt(0)
        last = table.rowAt(table.viewport().height() - 1)

        if first < 0:
            return []

        if last < 0:
            last = count - 1

        ahead = (last - first + 1) * THUMBNAIL_AHEAD_VIEWS

        rows = [
            *range(first, last + 1),
            *range(last + 1, min(count, last + 1 + ahead)),
            *range(first - 1, max(-1, first - 1 - ahead), -1),
        ]

        urls = []
        for row in rows:
            url = self._model.data(self._model.index(row, Column.TITLE), THUMBNAIL_ROLE)

            if url is not None:
                urls.append(url)

        return urls
