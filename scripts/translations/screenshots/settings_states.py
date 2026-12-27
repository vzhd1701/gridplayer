"""The Settings dialog in states a run doesn't reach on its own: link
patterns of each kind and one that doesn't work, mpv.conf checked, yt-dlp
updated and being reset, video drivers that can't run, search, the cache
emptied; then with the open playlist having values of its own. And the
Playlist window's questions on OK, and what the player says at the start
of a library that won't load.

Each through the app's own code, around made-up answers: no file of this
computer is read or written for them but the run's own cache.
"""

from contextlib import ExitStack
from types import SimpleNamespace

from scripts.translations.screenshots.list_window import _first
from scripts.translations.screenshots.prompts import STAND_IN_YTDLP, _set

# yt-dlp: the one GridPlayer came with, and one downloaded since
STAND_IN_BUNDLED = "2026.10.31"
STAND_IN_NEXT = "2026.12.24"
# mpv.conf: options used, and the lines skipped with why
CONF_TAKEN = 9
CONF_SKIPPED = (
    (3, "fullscren", "NOT_AN_OPTION"),
    (5, "--no-such-thing=1", "UNKNOWN"),
    (7, "volume=loud", "BAD_VALUE"),
    (8, "wid=0", "APP_OWN"),
    (10, "vo=gpu-next", "DIRECT_ONLY"),
    (12, "[fast]", "PROFILE"),
)
# the screenshot file name with a %-code that means nothing
BAD_TEMPLATE = "shot %q %t"
# searched for: nothing has it; a choice of a setting has it
SEARCH_NOTHING = "zzzz"
SEARCH_OPTION = "Mosaic"
# room kept round what is scrolled to
SCROLL_MARGIN_PX = 80
# of the open playlist's own values, as many as are marked on a page
OWN_VALUES = 2


def settings_states(d, window, capture, tips, item_tip, block):
    """Every state below; block a cell to open the dialogs from."""
    pages = {}

    def look(dialog):
        said = _first(capture, dialog, "settings-states")
        pages.update({page_id: form.keys() for page_id, form in dialog.forms.items()})

        _patterns(d, dialog, capture, item_tip)
        _mpv_conf(window, dialog)
        _ytdlp(d, window, capture, tips, dialog)
        _drivers(d, capture, dialog)
        _search_and_cache(d, capture, dialog, said)
        _screenshot_name(window, dialog)

    window("settings-states", lambda: d.act(block, "program.settings"), inspect=look)

    _playlist_own(d, window, capture, tips, block, pages)
    _playlist_window(d, window, capture, block)
    _library_problems(d, window)


def _page_of(d, dialog, widget):
    """Shows the page widget is on, scrolled to it."""
    from PyQt6.QtWidgets import QScrollArea

    for page_id, page in dialog.pages.items():
        if page.isAncestorOf(widget):
            dialog.show_page(page_id)
            d.pump(0.3)
            _scrolled_to(d, widget, QScrollArea)
            return page_id
    return None


def _scrolled_to(d, widget, area_class):
    """widget scrolled into sight in the scrolled area it is in."""
    parent = widget.parentWidget()
    while parent is not None and not isinstance(parent, area_class):
        parent = parent.parentWidget()
    if parent is not None:
        parent.ensureWidgetVisible(widget, 0, SCROLL_MARGIN_PX)
        d.pump(0.2)


def _patterns(d, dialog, capture, item_tip):
    """A pattern of each kind, and a regex with a typo in it."""
    from gridplayer.models.resolver_patterns import (
        ResolverPattern,
        ResolverPatterns,
        ResolverPatternType,
    )
    from gridplayer.params.static import URLResolver
    from gridplayer.widgets.resolver_patterns_list import ResolverPatternsList

    patterns = dialog.findChild(ResolverPatternsList)
    if patterns is None or _page_of(d, dialog, patterns) is None:
        d.note("settings-patterns: no patterns list")
        return

    rows = patterns.rows_data()
    patterns.set_rows(
        ResolverPatterns(
            [
                ResolverPattern(
                    pattern=pattern, pattern_type=kind, resolver=URLResolver.YT_DLP
                )
                for pattern, kind in (
                    ("*.youtube.com", ResolverPatternType.WILDCARD_HOST),
                    ("*youtube.com/live/*", ResolverPatternType.WILDCARD_URL),
                    (r"youtube\.com/(live|shorts)/", ResolverPatternType.REGEX),
                    (r"twitch\.tv/(videos", ResolverPatternType.REGEX),
                )
            ]
        )
    )
    patterns.mark_broken()
    d.pump(0.3)
    capture("settings-patterns", dialog)

    table = patterns.table
    broken = table.model().index(table.rowCount() - 1, 0)
    item_tip(dialog, table, broken, "settings-patterns-broken")

    patterns.set_rows(rows)
    patterns.mark_broken()


def _mpv_conf(window, dialog):
    """mpv.conf not there yet, not made, MPV not starting to check it,
    every option taken, some lines skipped."""
    from gridplayer.dialogs import settings as settings_module
    from gridplayer.mpv_player import conf

    def refused(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    def failing(*_args, **_kwargs):
        raise OSError("no libmpv")

    missing = SimpleNamespace(
        exists=lambda: False,
        parent=SimpleNamespace(mkdir=refused),
        write_text=refused,
    )
    there = SimpleNamespace(exists=lambda: True)
    skipped = [
        conf.Skipped(number, text, conf.Skip[why]) for number, text, why in CONF_SKIPPED
    ]

    with _set(settings_module, "load_mpv", lambda: None):
        with _set(conf, "conf_path", lambda: missing):
            window("settings-mpv-conf-none", dialog.check_mpv_conf)
            window("settings-mpv-conf-not-made", dialog.open_mpv_conf)

        with _set(conf, "conf_path", lambda: there):
            for name, check in (
                ("no-mpv", failing),
                ("all-taken", lambda *_: (CONF_TAKEN, [])),
                ("skipped", lambda *_: (CONF_TAKEN, skipped)),
            ):
                with _set(conf, "check_conf", check):
                    window(f"settings-mpv-conf-{name}", dialog.check_mpv_conf)


def _ytdlp(d, window, capture, tips, dialog):
    """yt-dlp updated and to be another after a restart, updating; reset
    failing, and done."""
    from gridplayer.utils.ytdlp import ytdlp_runtime, ytdlp_update

    in_use = ytdlp_update.InUse(
        version=STAND_IN_YTDLP,
        is_downloaded=True,
        bundled=STAND_IN_BUNDLED,
        after_restart=STAND_IN_NEXT,
        has_downloads=True,
    )

    with (
        _set(ytdlp_update, "which_in_use", lambda *_: in_use),
        _set(ytdlp_update, "is_update_possible", lambda: True),
    ):
        dialog.show_page("ytdlp")
        dialog._show_ytdlp(is_updating=True)
        d.pump(0.3)
        capture("settings-ytdlp-updating", dialog)
        tips("settings-ytdlp-updating", dialog)
    dialog._show_ytdlp()

    window(
        "settings-ytdlp-reset-failed",
        lambda: dialog._ytdlp_reset(PermissionError(13, "Permission denied")),
    )
    with _set(ytdlp_runtime, "imported_from", lambda: STAND_IN_YTDLP):
        window("settings-ytdlp-reset-done", lambda: dialog._ytdlp_reset(None))


def _drivers(d, capture, dialog):
    """What the Video Decoder page says of the players it can't run: a
    library missing, too old or not loading; VLC Hardware with no
    compositor, no X11, on Wayland; another player standing in for the one
    picked."""
    from gridplayer.params import env
    from gridplayer.params.settings_fields import advanced
    from gridplayer.params.static import VideoDriver
    from gridplayer.utils.players import media_libs
    from gridplayer.utils.players.media_libs import LibProblem, MediaLib

    if not hasattr(dialog, "driverNotice"):
        d.note("settings-drivers: no notice")
        return
    _page_of(d, dialog, dialog.driverNotice)
    said = _first(capture, dialog, "settings-drivers")

    value = dialog.value
    stored = dialog.value("player/video_driver")

    def notice(
        name,
        problems=None,
        compositor=True,
        hw_video=True,
        x_server=True,
        picked_platform=True,
        stored_driver=None,
        running=None,
    ):
        problems = problems or {}
        stored_driver = stored if stored_driver is None else stored_driver
        shown = stored_driver if running is None else running

        settings = SimpleNamespace(
            get=lambda key: (
                stored_driver if key == "player/video_driver" else _settings().get(key)
            )
        )
        with ExitStack() as stack:
            for obj, attr, stand_in in (
                (media_libs, "lib_problem", lambda lib: problems.get(lib)),
                (advanced, "is_compositor_running", lambda: compositor),
                (advanced, "is_hw_video_available", lambda: hw_video),
                (advanced, "session_video_driver", lambda _stored: shown),
                (env, "has_x_server", lambda: x_server),
                (env, "IS_QT_PLATFORM_PICKED", picked_platform),
                (_settings_module(), "Settings", lambda: settings),
                (
                    dialog,
                    "value",
                    lambda key: shown if key == "player/video_driver" else value(key),
                ),
            ):
                stack.enter_context(_set(obj, attr, stand_in))
            dialog.video_driver_selected()
            d.pump(0.2)
            said(name)

    notice("libs", {MediaLib.VLC: LibProblem.MISSING, MediaLib.MPV: LibProblem.TOO_OLD})
    notice(
        "wont-load",
        {MediaLib.VLC: LibProblem.WONT_LOAD, MediaLib.MPV: LibProblem.WONT_LOAD},
        compositor=False,
    )
    notice("no-x", hw_video=False, x_server=False)
    notice("wayland", hw_video=False, picked_platform=False)
    notice("restart", hw_video=False, stored_driver=VideoDriver.VLC_HW)
    notice(
        "standing-in-vlc-sw",
        {MediaLib.VLC: LibProblem.WONT_LOAD},
        stored_driver=VideoDriver.VLC_HW,
        running=VideoDriver.VLC_SW,
    )
    notice(
        "standing-in-vlc",
        {MediaLib.MPV: LibProblem.WONT_LOAD},
        stored_driver=VideoDriver.MPV_SW,
        running=VideoDriver.VLC_SW,
    )
    notice(
        "standing-in-mpv",
        {MediaLib.VLC: LibProblem.MISSING},
        stored_driver=VideoDriver.VLC_SW,
        running=VideoDriver.MPV_SW,
    )
    dialog.video_driver_selected()


def _settings_module():
    from gridplayer.dialogs import settings as settings_module

    return settings_module


def _settings():
    from gridplayer.settings import Settings

    return Settings()


def _search_and_cache(d, capture, dialog, said):
    """Search finding nothing, and a setting by one of its choices; the
    cache being emptied, and empty (the run's own)."""
    from PyQt6.QtWidgets import QLabel, QScrollArea

    dialog.search(SEARCH_NOTHING)
    d.pump(0.3)
    said("search-nothing")
    dialog.search(SEARCH_OPTION)
    d.pump(0.3)
    # the row found by one of its choices, the choice said under it
    hints = [
        label
        for label in dialog.findChildren(QLabel)
        if label.isVisible() and SEARCH_OPTION in label.text()
    ]
    if hints:
        _scrolled_to(d, hints[0], QScrollArea)
    said("search-option")
    dialog.search("")
    d.pump(0.3)

    if not hasattr(dialog, "cacheSize"):
        return
    _page_of(d, dialog, dialog.cacheSize)
    dialog.clear_cache()
    capture("settings-cache-clearing", dialog)
    for _ in range(50):
        if dialog.cacheClear.isEnabled() or "..." not in dialog.cacheSize.text():
            break
        d.pump(0.1)
    capture("settings-cache-empty", dialog)

    if hasattr(dialog, "updateCheckButton"):
        _page_of(d, dialog, dialog.updateCheckButton)
        dialog._set_checking(True)
        capture("settings-update-checking", dialog)
        dialog._set_checking(False)


def _screenshot_name(window, dialog):
    """A screenshot file name with a %-code that means nothing, as OK
    finds it."""
    template = dialog.widget("screenshots/filename_template")
    text = template.text()
    template.setText(BAD_TEMPLATE)
    window("settings-screenshot-name-bad", dialog.is_screenshot_template_valid)
    template.setText(text)


def _playlist_own(d, window, capture, tips, block, pages):
    """The open playlist with values of its own: a few on one page, marked
    with what each is, and all of another's."""
    from gridplayer.playlist_settings import PlaylistSettings

    session = PlaylistSettings()
    some = [key for key in pages.get("playlist", ()) if _settings().get(key)]
    every = list(pages.get("video", ()))
    if not some or not every:
        d.note("settings-playlist-own: no pages to mark")
        return

    overrides = {key: _settings().get(key) for key in [*some[:OWN_VALUES], *every]}

    def look(dialog):
        for page_id in ("playlist", "video"):
            dialog.show_page(page_id)
            d.pump(0.3)
            capture(f"settings-playlist-own-{page_id}", dialog)
            tips(f"settings-playlist-own-{page_id}", dialog)

    with _set(session, "_overrides", overrides):
        window(
            "settings-playlist-own",
            lambda: d.act(block, "program.settings"),
            inspect=look,
        )


def _playlist_window(d, window, capture, block):
    """The Playlist window keeping all its settings, and asking on OK
    whether the videos here change too."""

    def look(dialog):
        dialog.show_page("playlist")
        d.pump(0.3)
        said = _first(capture, dialog, "playlist-states")
        with _set(dialog, "_is_keeping_all", lambda: True):
            dialog._follow_playlist()
            d.pump(0.3)
            said("keeps-all")
        dialog._follow_playlist()

        changes = dialog._video_form.keys()[:2]
        window("playlist-videos-here", lambda: dialog._ask_for_videos_here(changes))

    window(
        "playlist-states",
        lambda: d.act(block, "playlist.settings"),
        inspect=look,
    )


def _library_problems(d, window):
    """What the player says at the start of a library that won't load:
    another playing for it, or none."""
    from gridplayer.utils.players import media_libs
    from gridplayer.utils.players.media_libs import LibProblem, MediaLib

    manager = d.player._managers_inst["video_driver"]

    for name, problems, picked, stand_in in (
        ("vlc-mpv", {MediaLib.VLC: LibProblem.WONT_LOAD}, MediaLib.VLC, MediaLib.MPV),
        ("mpv-vlc", {MediaLib.MPV: LibProblem.WONT_LOAD}, MediaLib.MPV, MediaLib.VLC),
        ("none", {MediaLib.VLC: LibProblem.MISSING}, MediaLib.VLC, None),
    ):

        def tell(problems=problems, picked=picked, stand_in=stand_in):
            with (
                _set(media_libs, "lib_problem", lambda lib: problems.get(lib)),
                _set(manager, "_told_about", set()),
            ):
                manager._tell_library_problem(picked, stand_in)

        window(f"library-problem-{name}", tell)
