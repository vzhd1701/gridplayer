"""What a playlist keeps of a linked list's items: the list is read again from
its source as the playlist opens."""

import threading
import weakref
from collections.abc import Set

from gridplayer.models.media_list import ListItem, MediaList, uri_key

# what of an item read from the source a linked list keeps in the playlist
# besides where it is: what it is told by, and what it is fetched and shown
# with to be played before the source is read. Not what changes from one reading
# to the next, its views, nor what a cell found out by playing it: the
# playlist would be changed each time it opens.
_LINKED_DROPPED = {"duration_ms": None, "details": None}

# What each linked list keeps, by the list's id, as last found. The window
# title asks whether the playlist changed twice a second, and going through
# a channel list for it took tens of milliseconds each time. Good for as
# long as the list it was found for is alive and has the same items, held
# weakly: a channel list's items are a hundred megabytes.
_kept_found: dict = {}
_kept_found_lock = threading.Lock()


def linked_items(
    media_list: MediaList, playing: Set[str] = frozenset()
) -> tuple[ListItem, ...]:
    """What a linked list keeps in the playlist of its items: those the
    viewer renamed, and those cells play, by uri_key in playing, for them
    to go on with as the playlist opens, before the source is read again.
    Of each, what it is told by and fetched with only.

    Nothing is added to a linked list by hand; one that has an item added
    all the same, in a playlist written by hand, has it kept whole,
    nowhere else to read it from.
    """

    playing = frozenset(playing)

    with _kept_found_lock:
        found = _kept_found.get(media_list.id)

    if found is not None:
        found_for, found_playing, kept = found
        was = found_for()

        if (
            was is not None
            and was.items is media_list.items
            and was.is_reversed == media_list.is_reversed
            and found_playing == playing
        ):
            return kept

    kept = _linked_items(media_list, playing)

    with _kept_found_lock:
        _kept_found[media_list.id] = (weakref.ref(media_list), playing, kept)

    return kept


def _linked_items(media_list: MediaList, playing: Set[str]) -> tuple[ListItem, ...]:
    kept = []

    for item in media_list.items:
        if item.is_added:
            kept.append(item)
        elif item.is_renamed or (playing and uri_key(item.uri) in playing):
            kept.append(item.model_copy(update=_LINKED_DROPPED))

    return tuple(kept)
