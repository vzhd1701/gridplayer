"""The List window and the Playlist window's Lists page in the states a run
doesn't reach on its own: made-up lists (a site's, with views and dates; a
TV list in groups; a folder; empty ones) put in the playlist, the window
opened on each, and what it says after each thing done in it.

Called by scenario.py with its window(name, open_it, inspect) and the
rest; the lists are taken out of the playlist again at the end. Nothing is
read from anywhere: the sources are made up, and every made-up list with
one is updated only on Refresh, so the player doesn't go reading it.
"""

import threading
import time
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

from scripts.translations.screenshots.prompts import STAND_IN_HOST, _set

MINUTE_S = 60
HOUR_S = 60 * MINUTE_S
DAY_S = 24 * HOUR_S

SITE_LIST = "Channel uploads"
TV_LIST = "TV channels"
# made up, as no path of this computer may show
STAND_IN_FOLDER = PureWindowsPath(r"C:\Users\Name\Videos\Holidays")
STAND_IN_TV_FILE = PureWindowsPath(r"C:\Users\Name\Videos\channels.m3u")
# a site's videos: how long ago each was put up and how many saw it, one
# for each way that is said
PUT_UP = (
    (30, 0),
    (5 * MINUTE_S, 1),
    (90 * MINUTE_S, 950),
    (5 * HOUR_S, 1_234),
    (30 * HOUR_S, 56_789),
    (3 * DAY_S + HOUR_S, 120_000),
    (8 * DAY_S, 2_345_678),
    (15 * DAY_S, 10_500_000),
    (35 * DAY_S, 1_200_000_000),
    (100 * DAY_S, 42),
    (400 * DAY_S, 7_300),
    (1100 * DAY_S, 88_000),
)
THUMBNAIL_SIZE = (320, 180)
# the moment the window takes it to be, the same each run: what it says
# of when, and the dates under the pointer, stay as they were
NOW = int(datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc).timestamp())
# each list read from its source this long ago (the site's, the TV
# list's, the folder's, the empty linked one's)
READ_AGO_S = 3 * HOUR_S
TV_READ_AGO_S = 2 * DAY_S
FOLDER_READ_AGO_S = 5 * HOUR_S
LINKED_EMPTY_READ_AGO_S = 30
# tall enough for every video of the site's list
SITE_WINDOW_HEIGHT = 1100
# how often it is read again, as its own, and how long until the next
# time: each way each is said
UPDATES = (
    ("minute", MINUTE_S, 30),
    ("minutes", 10 * MINUTE_S, 90),
    ("minutes-left", 30 * MINUTE_S, 20 * MINUTE_S),
    ("hours", 2 * HOUR_S, 90 * MINUTE_S),
    ("hours-left", 12 * HOUR_S, 5 * HOUR_S),
    ("days", 2 * DAY_S, 30 * HOUR_S),
    ("days-left", 7 * DAY_S, 3 * DAY_S),
)
# the TV list: channels in groups, and some in none
TV_CHANNELS = (
    ("News 1", "News"),
    ("News 2", "News"),
    ("Weather", "News"),
    ("Football", "Sports"),
    ("Tennis", "Sports"),
    ("Local channel", None),
    ("Music", None),
)
# Get Info under way and turned away: how far it got
LOOKUP_DONE = 4
# a list this big asks before it is kept in the playlist whole
BIG_LIST_BYTES = 3_400_000


def list_states(d, window, capture, tips, menus_in, item_tip, block, base):
    """Every state below; block a cell for the Playlist window to be
    opened from, base the run's own served address (for the pictures of
    the site's videos, asked of no one else)."""
    from gridplayer.dialogs import media_list_txts as txts_module
    from gridplayer.dialogs import media_list_update_button as update_module

    lists = d.player._managers_inst["lists"]
    registry = lists._registry
    before = {media_list.id for media_list in registry.lists()}

    now = NOW
    clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)

    _thumbnails(d)
    made = _made_up_lists(registry, now, base)
    try:
        with (
            _set(update_module, "time", clock),
            _set(txts_module, "time", clock),
        ):
            _site(d, window, capture, tips, menus_in, lists, made["site"], now)
            _tv(d, window, capture, menus_in, lists, made["tv"])
            _folder(window, capture, menus_in, lists, made["folder"])
            _empty(window, capture, lists, made)
        _playlist_page(d, window, capture, item_tip, block, registry, made)
        _folder_errors(window, lists)
        _current_list(d, capture, lists)
    finally:
        for media_list in registry.lists():
            if media_list.id not in before:
                registry.remove(media_list.id)


def _thumbnails(d):
    """The pictures of the site's videos, served with the rest: plain
    colours, one for each."""
    from PyQt6.QtGui import QColor, QImage

    root = (d.out / "served").resolve()
    for n in range(1, len(PUT_UP) + 1):
        picture = QImage(*THUMBNAIL_SIZE, QImage.Format.Format_RGB32)
        picture.fill(QColor.fromHsv(n * 360 // (len(PUT_UP) + 1), 90, 170))
        picture.save(str(root / f"thumbnail-{n}.jpg"))


def _made_up_lists(registry, now, base):
    from gridplayer.models.media_list import (
        ItemDetails,
        ListItem,
        ListSource,
        MediaList,
    )
    from gridplayer.params.static import ListSourceKind, ListUpdate

    site = MediaList(
        name=SITE_LIST,
        items=tuple(
            ListItem(
                uri=f"https://{STAND_IN_HOST}/watch?v={n}",
                title=f"Video {n}",
                details=ItemDetails(
                    channel="Channel",
                    view_count=views,
                    published=int(now - ago_s),
                    thumbnail=f"{base}/thumbnail-{n}.jpg",
                ),
            )
            for n, (ago_s, views) in enumerate(PUT_UP, 1)
        ),
        source=ListSource(
            kind=ListSourceKind.URL,
            location=f"https://{STAND_IN_HOST}/playlist?list=uploads",
        ),
        is_linked=True,
        read_at=int(now - READ_AGO_S),
        update=ListUpdate.MANUAL,
    )

    channels = []
    for n, (title, group) in enumerate(TV_CHANNELS, 1):
        # one of them a file of this computer's, the rest links
        uri = (
            Path(str(STAND_IN_FOLDER / "local.ts"))
            if group is None and n == len(TV_CHANNELS)
            else f"https://{STAND_IN_HOST}/live/{n}.m3u8"
        )
        channels.append(ListItem(uri=uri, title=title, group=group))
    tv = MediaList(
        name=TV_LIST,
        items=tuple(channels),
        source=ListSource(kind=ListSourceKind.FILE, location=str(STAND_IN_TV_FILE)),
        read_at=now - TV_READ_AGO_S,
    )

    folder = MediaList(
        name=STAND_IN_FOLDER.name,
        items=tuple(
            ListItem(uri=Path(str(STAND_IN_FOLDER / name)))
            for name in ("beach.mp4", "hills.mp4", "town.mp4")
        ),
        source=ListSource(
            kind=ListSourceKind.FOLDER,
            location=str(STAND_IN_FOLDER),
            is_recursive=True,
        ),
        read_at=now - FOLDER_READ_AGO_S,
    )

    # one with nothing on it, made by hand; one linked to a site that had
    # nothing on it; both without a name
    empty = MediaList()
    linked_empty = MediaList(
        source=ListSource(
            kind=ListSourceKind.URL,
            location=f"https://{STAND_IN_HOST}/playlist?list=new",
        ),
        is_linked=True,
        read_at=now - LINKED_EMPTY_READ_AGO_S,
        update=ListUpdate.MANUAL,
    )

    return {
        name: registry.add(media_list)
        for name, media_list in (
            ("site", site),
            ("tv", tv),
            ("folder", folder),
            ("empty", empty),
            ("linked-empty", linked_empty),
        )
    }


def _opened(lists, media_list):
    """Opens the List window on media_list, as the Playlist window does:
    over the player, waiting."""
    return lambda: lists.open_list_window(media_list.id, parent=lists.parent())


def _first(capture, dialog, name):
    """The window's first screen, every text tagged; and a function
    shooting it again, only what changed since tagged: what it says after
    something was done in it."""
    seen = set()

    def tagged(text):
        seen.add(text)
        return True

    capture(name, dialog, only=tagged)

    def said(again):
        capture(f"{name}-{again}", dialog, only=lambda text: text not in seen)

    return said


def _site(d, window, capture, tips, menus_in, lists, media_list, now):
    """A list read from a site: its videos' views and dates, how often it
    is read again, Get Info under way and turned away, a site that can't be
    found, unlinking it."""
    from gridplayer.dialogs.unlink_list import UnlinkListDialog
    from gridplayer.dialogs.update_every import UpdateEveryDialog
    from gridplayer.params.static import ListSourceKind, ListUpdate
    from gridplayer.utils.media_lists.list_errors import ReadError, ReadErrorKind

    def look(dialog):
        dialog.resize(dialog.width(), SITE_WINDOW_HEIGHT)
        d.pump(0.3)
        said = _first(capture, dialog, "list-site")
        tips("list-site", dialog)
        menus_in("list-site", dialog)

        # how often it is read again, and when next
        for name, every_s, left_s in UPDATES:
            dialog.apply(
                dialog.media_list.model_copy(
                    update={
                        "update": ListUpdate.CUSTOM,
                        "update_every_s": every_s,
                        "read_at": int(now - (every_s - left_s)),
                    }
                )
            )
            dialog._source_panel._update_button.show_state()
            tips(f"list-site-update-{name}", dialog)
            if not name.endswith("-left"):
                menus_in(f"list-site-update-{name}", dialog)

        # Get Info: views and dates, then any, then not yet knowing how
        # many; turned away
        count = len(media_list.items)
        for name, state in (
            ("details", _lookup(LOOKUP_DONE, count, is_details=True)),
            ("info", _lookup(LOOKUP_DONE, count)),
            ("starting", _lookup(0, 0)),
            ("refused", _lookup(LOOKUP_DONE, count, refused="YouTube")),
        ):
            stand_in = SimpleNamespace(state=lambda _list_id, state=state: state)
            with _set(dialog._lookup_line, "_lookups", stand_in):
                dialog._lookup_line.show_state()
                said(f"lookup-{name}")
                tips(f"list-site-lookup-{name}", dialog)
        dialog._lookup_line.show_state()

        for name, found, not_found, without in (
            ("found", count, 0, 0),
            ("not-found", count - 3, 3, 2),
            ("nothing", 0, 0, 0),
        ):
            dialog._lookup_line.on_finished(media_list.id, found, not_found, without)
            said(f"looked-up-{name}")

        # the site not found
        dialog._reader.show_error(
            ReadError(
                kind=ReadErrorKind.DNS,
                raw="",
                source_kind=ListSourceKind.URL,
                host=STAND_IN_HOST,
            )
        )
        said("not-found")
        tips("list-site-not-found", dialog)
        dialog._reader.show_error(None)

        # asked as the window is closed from its cell, edited
        window("list-keep-changes", lambda: lists._ask_keep_changes(dialog))

        # how often, as the viewer says: a site warned of for every minute
        for name, every_s in (
            ("minutes", MINUTE_S),
            ("hours", 2 * HOUR_S),
            ("days", 2 * DAY_S),
        ):
            window(
                f"list-update-every-{name}",
                lambda every_s=every_s: UpdateEveryDialog.ask(every_s, True, dialog),
            )

        window(
            "list-unlink-big",
            lambda: UnlinkListDialog.ask("", BIG_LIST_BYTES, dialog),
        )
        with _set(
            dialog._source_panel, "_is_unlink_confirmed", lambda _media_list: True
        ):
            dialog._source_panel.unlink()
        said("unlinked")

    window("list-site", _opened(lists, media_list), inspect=look)


def _lookup(done, count, is_details=False, refused=None):
    return SimpleNamespace(
        done=done, count=count, is_details=is_details, refused=refused
    )


def _tv(d, window, capture, menus_in, lists, media_list):
    """A TV list from a playlist file, in groups, links and a file: its
    rows' menus, one group shown, the cells playing it, and the status
    line after each thing done."""
    from PyQt6.QtWidgets import QApplication

    from gridplayer.dialogs import media_list as media_list_module
    from gridplayer.models.media_list import ListItem

    def look(dialog):
        said = _first(capture, dialog, "list-tv")

        # its rows' menus: all of them picked, then the file alone
        keys = [item.key for item in media_list.items]
        dialog._pick_keys(keys, current_key=keys[0])
        menus_in("list-tv-all", dialog)
        dialog._pick_keys([keys[-1]], current_key=keys[-1])
        menus_in("list-tv-file", dialog)

        # those in no group
        combo = dialog._group_combo
        combo.setCurrentIndex(combo.count() - 1)
        d.pump(0.3)
        said("no-group")
        combo.setCurrentIndex(0)
        d.pump(0.3)

        # the cells playing it: from the Playlist window, and from a cell
        cells = [_playing(media_list) for _ in range(3)]
        with _set(dialog, "_cells", lambda: cells):
            dialog._show_shared()
            said("playing")
            for name, others in (("other", 1), ("others", 2)):
                with _set(dialog, "_block", cells[others]):
                    with _set(
                        dialog, "_cells", lambda others=others: cells[: others + 1]
                    ):
                        dialog._show_shared()
                        said(f"also-{name}")
        dialog._show_shared()

        # the status line after each thing done
        picked = keys[:3]
        dialog._pick_keys(picked, current_key=picked[0])
        clipboard = QApplication.clipboard()
        steps = (
            ("refreshed", lambda: dialog._reader._refreshed(_refreshed(dialog, 3, 1))),
            (
                "nothing-new",
                lambda: dialog._reader._refreshed(_refreshed(dialog, 0, 0)),
            ),
            ("reloaded", lambda: dialog._reader._reloaded(dialog.media_list)),
            (
                "added",
                lambda: dialog._reader._added(
                    (
                        [
                            ListItem(
                                uri=f"https://{STAND_IN_HOST}/live/new.m3u8",
                                title="New channel",
                            )
                        ],
                        [],
                        None,
                    )
                ),
            ),
            ("not-read", lambda: dialog._reader._added(([], [("clip.xyz", "")], None))),
            ("copied", dialog.copy),
            ("source-copied", dialog._source_panel.copy_source),
            ("opened-as-list", lambda: _open_as_new_list(dialog)),
            ("removed", dialog.remove),
        )
        for name, do in steps:
            do()
            said(name)

        # put back in the order its source has them, read again for it
        with _set(dialog._reader, "_read_stop", threading.Event()):
            again = dialog.media_list
            dialog._reader._on_read(
                f"order:{dialog._reader._read_serial}",
                (again, again.source, None, again, NOW),
                None,
            )
        said("in-source-order")

        # nothing on the clipboard to paste
        clipboard.setText(" ")
        dialog.paste()
        said("nothing-to-paste")
        clipboard.setText("GridPlayer")

        # exported, and not
        exported = Path(f"{TV_LIST}.m3u8")
        for name, result in (
            ("exported", (exported, None)),
            ("not-exported", (None, "Permission denied")),
        ):
            with _set(media_list_module, "export_m3u", lambda *_, r=result: r):
                dialog._export()
            said(name)

    window("list-tv", _opened(lists, media_list), inspect=look)


def _playing(media_list):
    """A cell playing media_list, as far as the window asks."""
    return SimpleNamespace(video_params=SimpleNamespace(list_id=media_list.id))


def _refreshed(dialog, added, gone):
    """The list read again, so many items new and gone."""
    return SimpleNamespace(media_list=dialog.media_list, added=added, gone=gone)


def _open_as_new_list(dialog):
    """The items picked opened as a list of their own, in no new cell; the
    list taken away again."""
    registry = dialog._registry
    before = {media_list.id for media_list in registry.lists()}
    with _set(dialog, "_open_in_new_cell", lambda *_: None):
        dialog.open_as_new_list()
    for media_list in registry.lists():
        if media_list.id not in before:
            registry.remove(media_list.id)


def _folder(window, capture, menus_in, lists, media_list):
    """A folder's list, with and without its subfolders: the folder gone."""
    from gridplayer.params.static import ListSourceKind
    from gridplayer.utils.media_lists.list_errors import ReadError, ReadErrorKind

    def look(dialog):
        said = _first(capture, dialog, "list-folder")
        keys = [item.key for item in media_list.items]
        dialog._pick_keys(keys[:1], current_key=keys[0])
        menus_in("list-folder", dialog)

        source = dialog.media_list.source.model_copy(update={"is_recursive": False})
        dialog.apply(dialog.media_list.model_copy(update={"source": source}))
        dialog._source_panel.show_state()
        dialog._reader.show_error(
            ReadError(
                kind=ReadErrorKind.MISSING,
                raw="",
                source_kind=ListSourceKind.FOLDER,
            )
        )
        said("gone")
        dialog._reader.show_error(None)

    window("list-folder", _opened(lists, media_list), inspect=look)


def _empty(window, capture, lists, made):
    """Lists with nothing on them: one made by hand, things being added to
    it; one linked to a site and never read."""

    def look(dialog):
        said = _first(capture, dialog, "list-empty")

        # files being added and gone through
        with (
            _set(dialog._reader, "_read_stop", threading.Event()),
            _set(dialog._reader, "_is_shown", True),
        ):
            dialog._source_panel.show_state()
            dialog._reader._on_told(dialog._reader._read_serial, "comparing", 0, 0)
            said("adding")
        dialog._source_panel.show_state()

        window("list-keep-changes-unnamed", lambda: lists._ask_keep_changes(dialog))

    window("list-empty", _opened(lists, made["empty"]), inspect=look)
    window("list-linked-empty", _opened(lists, made["linked-empty"]))


def _playlist_page(d, window, capture, item_tip, block, registry, made):
    """The Playlist window's Lists page with the made-up lists: those no
    cell plays, one duplicated, some removed, none left."""
    from gridplayer.dialogs.playlist_lists import Column, PlaylistListsPage

    # one played and left since: it goes once the playlist is saved
    registry.take_up(made["folder"].id)

    def look(dialog):
        page = dialog.findChild(PlaylistListsPage)
        if page is None:
            d.note("playlist-lists-made-up: no Lists page")
            return
        said = _first(capture, dialog, "playlist-lists-made-up")

        # the "none" of the lists no cell plays, and why
        model = page._model
        for media_list in (made["folder"], made["tv"]):
            row = page._row_of(media_list.id)
            index = model.index(row, Column.CELLS)
            item_tip(dialog, page._list, index, f"playlist-lists-none-{row}")

        page._pick(made["site"].id)
        page._duplicate()
        said("duplicated")

        page._take_away([made["empty"], made["linked-empty"]])
        said("removed")

        none = SimpleNamespace(
            lists=list, get=lambda _list_id: None, is_taken_up=lambda _list_id: False
        )
        with _set(page, "_registry", none):
            page._reload()
            said("none")
        page._reload()

    window(
        "playlist-lists-made-up",
        lambda: d.act(block, "lists.in_playlist"),
        inspect=look,
    )


def _folder_errors(window, lists):
    """A cell made to play its video's folder as a list: the folder with
    nothing to play, and one that could not be read."""
    cell = SimpleNamespace(is_closing=False, video_params=object(), media_list=None)

    for name, error in (
        ("list-folder-nothing", None),
        ("list-folder-unreadable", PermissionError(13, "Permission denied")),
    ):

        def read(error=error):
            lists._reading_for = cell
            lists._folder_read("folder", None, error)

        window(name, read)


def _current_list(d, capture, lists):
    """The list cell with its List window open: the tag saying so."""
    try:
        cell = d.cell("list.m3u")
    except LookupError:
        d.note("list-current: no list cell")
        return

    lists.open_list_window(cell.video_params.list_id, cell)
    d.pump(0.3)
    cell.overlay_control.show()
    d.pump(0.3)
    capture("list-current", cell)
    lists.close_list_window()
    d.pump(0.3)
