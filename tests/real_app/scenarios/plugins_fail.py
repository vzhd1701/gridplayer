"""A plugin that fails is off, said once, and the video plays on: one for each
place a plugin can fail in, all at once, and one that works beside them."""

from gridplayer.utils import plugin_guard
from tests.broken_plugins import ANSWERS, BY_ITSELF, SETTING, WHEN_ASKED, broken

PLACES = ("register", *BY_ITSELF, *WHEN_ASKED, "stop", None)

MAY_PLUGINS_FAIL = True
SETTINGS = {f"plugins/broken_{place}": True for place in PLACES}

_told = []
_made = {}


def plugins():
    """Made once the app is up, and the box that says one failed answered."""

    from gridplayer.widgets.messagebox import QCustomMessageBox

    QCustomMessageBox.warning = classmethod(
        lambda _cls, _parent, _title, text, **_kwargs: _told.append(text)
    )

    _made.update({place: broken(place) for place in PLACES})
    return tuple(_made.values())


def _off():
    return {g.id.removeprefix("broken_") for g in plugin_guard.failed()}


def _menu(d, b):
    """The whole menu made, as a right click has it."""

    d.make_active(b)
    menu = d.managers.menu.make_menu()
    titles = [action.text() for action in menu.actions()]
    menu.deleteLater()
    return titles


def _is_playing_on(d, b):
    before = b.time
    return d.wait_until(lambda: b.time > before + 200, "it plays on", timeout=5)


def scenario(d):
    from gridplayer.playlist_settings import PlaylistSettings

    d.check("not one of it is there", not hasattr(d.managers, "broken_register"))

    d.open(d.media.feature)
    b = d.wait_for_cell("feature.mkv")
    d.wait_until(lambda: set(BY_ITSELF) <= _off(), "those that fail by themselves")
    d.check("and no others", _off() == {"register", *BY_ITSELF}, _off())
    _is_playing_on(d, b)

    for place, do in {
        "setting": lambda: PlaylistSettings().set(SETTING, 9),
        "command": lambda: d.act(b, "broken_command.go"),
        "command_lambda": lambda: d.act(b, "broken_command_lambda.go_lambda"),
        "part_command": lambda: d.act(b, "broken_part_command.go_part"),
        "asked": lambda: _menu(d, b),
        "seeking": lambda: d.act(b, "seek.to_percent.50"),
    }.items():
        do()
        d.check_soon(
            f"{place} is off", lambda place=place: place in _off(), lambda: _off()
        )

    d.check(
        "so is one asked with it",
        {"menu", "menu_answer", "menu_name", "part_asked", "part_setting"} <= _off(),
        _off(),
    )

    d.check("the menu opens still", len(_menu(d, b)) > 10)
    if b.video_params.is_paused:
        d.act(b, "playback.play_pause")
    _is_playing_on(d, b)

    # another beside it, once every one has failed: it loads, plays and closes
    d.open(d.media.feature)
    d.wait_until(lambda: len(d.cells) == 2 and d.cells[1].is_playable, "a second")
    d.act(d.cells[1], "video.close")
    d.wait_until(lambda: len(d.cells) == 1, "closed")
    d.check("those at a close are off", {*BY_ITSELF, *WHEN_ASKED} <= _off(), _off())

    works = _made[None]
    d.check("the one that works is on", "None" not in _off())
    d.check(
        "and was called everywhere",
        {*BY_ITSELF, *WHEN_ASKED}
        - {"command", "command_lambda", "part_command", *ANSWERS}
        <= set(works.SEEN),
        set(works.SEEN),
    )
    _is_playing_on(d, b)

    d.stays(
        "each said once",
        lambda: len(_told) == len(set(_told)) == len(_off()),
        0.2,
        _told,
    )
