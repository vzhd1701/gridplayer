"""What the List window says of a list, its items and where it came from."""

import time
from collections.abc import Iterable
from pathlib import Path

from PyQt6.QtCore import QLocale

from gridplayer.models.media_list import ItemDetails, ListItem, ListSource, MediaList
from gridplayer.params.static import ListSourceKind, ListView
from gridplayer.utils.errors.video_errors import DetailRows, ShownError, code_rows
from gridplayer.utils.qt import translate
from gridplayer.utils.video.thumbnails import local_thumbnail


def source_kind(source: ListSource) -> tuple[str, str]:
    """What a list was read from, as an icon's name and a title."""

    if source.kind == ListSourceKind.URL:
        #: where the list comes from, shown at the top of the List window
        return "add-url", translate("Dialog - List", "Source: Link")

    if source.kind == ListSourceKind.FILE:
        #: where the list comes from, shown at the top of the List window
        return "add-files", translate("Dialog - List", "Source: Playlist file")

    if source.is_recursive:
        #: where the list comes from, shown at the top of the List window
        return "add-folder", translate(
            "Dialog - List", "Source: Folder, with subfolders"
        )

    #: where the list comes from, shown at the top of the List window
    return "add-folder", translate("Dialog - List", "Source: Folder")


def empty_txt(media_list: MediaList) -> tuple[str, str]:
    """What the list says with nothing on it, and how to put something on
    it."""

    #: shown in place of the items, on an empty list
    nothing = translate("Dialog - List", "Nothing on the list")

    if media_list.is_linked:
        return nothing, translate("Dialog - List", "Press Refresh to load it.")

    return nothing, translate(
        "Dialog - List", "Add files, a folder or links, or drop them here."
    )


def unlink_to_add_txt() -> str:
    return translate("Dialog - List", "Unlink the list to add to it")


def copy_source_txt(source: ListSource) -> str:
    if source.kind == ListSourceKind.URL:
        return translate("Dialog - List", "Copy Link")

    #: menu item: copies the file's path
    return translate("Dialog - List", "Copy Path")


def copy_txt(items: Iterable[ListItem]) -> str:
    """What Copy copies: files' paths, links, or both."""

    are_files = {isinstance(item.uri, Path) for item in items}

    if are_files == {True}:
        #: menu item: copies the file's path
        return translate("Dialog - List", "Copy Path")

    if are_files == {False}:
        return translate("Dialog - List", "Copy Link")

    return translate("Dialog - List", "Copy Paths and Links")


def view_txts(items: Iterable[ListItem]) -> dict[ListView, str]:
    """The views offered, named after what the list has: files, links, or
    both; and its videos' pictures, where it has them."""

    views = _location_view_txts(items)

    if have_thumbnails(items):
        #: a way to show the list: pictures of the videos
        views[ListView.THUMBNAILS] = translate("Dialog - List", "Thumbnails")

    return views


def _location_view_txts(items: Iterable[ListItem]) -> dict[ListView, str]:
    are_files = set()
    for item in items:
        are_files.add(isinstance(item.uri, Path))
        if len(are_files) > 1:
            break

    if are_files == {True}:
        return {
            ListView.TITLES: translate("Dialog - List", "Titles"),
            ListView.TITLES_AND_LOCATIONS: translate(
                "Dialog - List", "Titles and Paths"
            ),
            ListView.LOCATIONS: translate("Dialog - List", "Paths"),
        }

    if are_files == {False}:
        return {
            ListView.TITLES: translate("Dialog - List", "Titles"),
            ListView.TITLES_AND_LOCATIONS: translate(
                "Dialog - List", "Titles and Links"
            ),
            ListView.LOCATIONS: translate("Dialog - List", "Links"),
        }

    return {
        ListView.TITLES: translate("Dialog - List", "Titles"),
        #: a way to show the list: each item's title, and its path or link
        ListView.TITLES_AND_LOCATIONS: translate(
            "Dialog - List", "Titles, Paths and Links"
        ),
        #: a way to show the list: each item's path or link
        ListView.LOCATIONS: translate("Dialog - List", "Paths and Links"),
    }


def have_thumbnails(items: Iterable[ListItem]) -> bool:
    return any(thumbnail_of(item) for item in items)


def thumbnail_of(item: ListItem) -> str | None:
    """What an item's thumbnail is asked for by: what a site said, or a
    picture file's own."""

    if item.details is not None and item.details.thumbnail:
        return item.details.thumbnail

    if isinstance(item.uri, Path):
        return local_thumbnail(item.uri)

    return None


def details_txt(details: ItemDetails, now: float | None = None) -> str:
    """What a site says of a video, the way it says it: its channel, its
    views and how long ago it was put up, "Channel · 1.2K views · 3 years
    ago"; as much of it as it said."""

    parts = []

    if details.channel:
        parts.append(details.channel)

    if details.view_count is not None:
        parts.append(views_txt(details.view_count))

    if details.published is not None:
        parts.append(published_txt(details.published, now))

    return " · ".join(parts)


def views_txt(count: int) -> str:
    if count == 0:
        #: how many times a video was watched, as a site shows it
        return translate("Dialog - List", "No views")

    if count == 1:
        #: how many times a video was watched, as a site shows it
        return translate("Dialog - List", "1 view")

    #: how many times a video was watched, as a site shows it
    return translate("Dialog - List", "{COUNT} views").format(
        COUNT=short_count_txt(count)
    )


def short_count_txt(count: int) -> str:
    """A count the way a site says it: 999, 1.2K, 12K, 1.2M, cut down to
    the figures shown rather than rounded up."""

    units = (
        #: a number of views, short: COUNT is as "1.2"
        (1_000_000_000, translate("Dialog - List", "{COUNT}B", "billions")),
        #: a number of views, short: COUNT is as "1.2"
        (1_000_000, translate("Dialog - List", "{COUNT}M", "millions")),
        #: a number of views, short: COUNT is as "1.2"
        (1_000, translate("Dialog - List", "{COUNT}K", "thousands")),
    )

    locale = QLocale()

    for unit, unit_txt in units:
        if count < unit:
            continue

        tenths = count * 10 // unit

        if tenths >= 100 or tenths % 10 == 0:
            number = locale.toString(tenths // 10)
        else:
            number = locale.toString(tenths / 10, "f", 1)

        return unit_txt.format(COUNT=number)

    return locale.toString(count)


def published_txt(published: int, now: float | None = None) -> str:
    """How long ago something was put up, the way a site says it: "3 years
    ago", "2 weeks ago"."""

    if now is None:
        now = time.time()

    minutes = max(0, int(now - published)) // 60
    hours = minutes // 60
    days = hours // 24

    if days >= 365:
        count = days // 365
        if count == 1:
            #: how long ago, as a site says it: when a video was put up, or when the
            #: list was last read
            return translate("Dialog - List", "1 year ago")
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "{COUNT} years ago").format(COUNT=count)

    if days >= 30:
        count = days // 30
        if count == 1:
            #: how long ago, as a site says it: when a video was put up, or when the
            #: list was last read
            return translate("Dialog - List", "1 month ago")
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "{COUNT} months ago").format(COUNT=count)

    if days >= 7:
        count = days // 7
        if count == 1:
            #: how long ago, as a site says it: when a video was put up, or when the
            #: list was last read
            return translate("Dialog - List", "1 week ago")
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "{COUNT} weeks ago").format(COUNT=count)

    if days >= 1:
        if days == 1:
            #: how long ago, as a site says it: when a video was put up, or when the
            #: list was last read
            return translate("Dialog - List", "1 day ago")
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "{COUNT} days ago").format(COUNT=days)

    if hours >= 1:
        if hours == 1:
            #: how long ago, as a site says it: when a video was put up, or when the
            #: list was last read
            return translate("Dialog - List", "1 hour ago")
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "{COUNT} hours ago").format(COUNT=hours)

    if minutes <= 1:
        #: how long ago, as a site says it: when a video was put up, or when the list
        #: was last read
        return translate("Dialog - List", "1 minute ago")

    #: how long ago, as a site says it: when a video was put up, or when the list was
    #: last read
    return translate("Dialog - List", "{COUNT} minutes ago").format(COUNT=minutes)


def list_error_rows(error: ShownError, media_list: MediaList) -> DetailRows:
    """What the Details window says of the list it could not read."""

    rows = [(translate("Error Details", "List"), media_list.name)]

    source = media_list.source

    if source is not None:
        if source.kind == ListSourceKind.URL:
            label = translate("Error Details", "Link")
        elif source.kind == ListSourceKind.FOLDER:
            label = translate("Error Details", "Folder")
        else:
            label = translate("Error Details", "File")

        rows.append((label, str(source.location)))

    return (*rows, *code_rows(error))
