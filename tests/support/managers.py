"""The managers in tests: what they name, and stand-ins for the others a
manager made on its own calls."""

from functools import partial
from types import SimpleNamespace

from gridplayer.playlist_settings import PlaylistSettings


def menu_item_names() -> set[str]:
    """Every action the menus offer, by name, submenus' too."""

    from gridplayer.params.menu import SECTIONS

    def items(menu):
        for item in menu:
            if isinstance(item, tuple):
                yield from items(item)
            else:
                yield item

    return {name for section in SECTIONS.values() for name in items(section)}


def named_commands(manager):
    """What a manager gives the actions and the menus, as they name it."""

    return {
        f"{manager.name}.{name}": command
        for named in (manager.does, manager.asks, manager.menus)
        for name, command in named.items()
    }


def command_names(*managers):
    """The names the actions and the menus know the commands of these
    managers by, none of them made."""

    from gridplayer.player.commands_map import named_commands_of

    return {
        name
        for manager in managers
        for name, _ in named_commands_of(manager.name, manager)
    }


def app_of(**managers):
    """The other managers for one made on its own, `app=app_of(...)`: each by
    its name, with what a test has it answer, `closed_videos={"remember": f}`.
    Refused is what the real one hasn't got."""

    from gridplayer.player.app import App
    from gridplayer.player.player import MANAGERS

    classes = {manager.name: manager for manager in MANAGERS}

    app = App()
    for name, answers in managers.items():
        missing = [a for a in answers if not hasattr(classes[name], a)]
        if missing:
            raise AttributeError(f"{name} has no {missing}")
        setattr(app, name, SimpleNamespace(**answers))
    return app


def tell_of_settings(*managers):
    """These managers, made on their own, told of what they declare in
    `on_settings`, as the player has them told."""

    from gridplayer.player.wiring import settings_heard

    PlaylistSettings().listen(
        [
            (frozenset(settings), getattr(manager, slot))
            for manager in managers
            for settings, (_name, slot) in settings_heard({"": type(manager)})
        ]
    )


def nothing_synced():
    """The video blocks' answers of what is synced: nothing, till a test sets
    it in the playlist's settings."""

    from gridplayer.params.static import SeekSyncMode

    off = {
        "seek_sync_mode": ("playlist/seek_sync_mode", SeekSyncMode.DISABLED),
        "is_view_sync": ("playlist/view_sync", False),
        "is_pause_sync": ("playlist/pause_sync", False),
        "is_rate_sync": ("playlist/rate_sync", False),
    }
    for key, value in off.values():
        PlaylistSettings().set(key, value)

    return {
        name: partial(PlaylistSettings().get, key) for name, (key, _) in off.items()
    }


def app_closing_quietly():
    """For the grid on its own: the videos it closes are kept nowhere, and
    nothing is told to close them. None is active, nor shown big."""

    return app_of(
        closed_videos={"remember": lambda _blocks: None},
        video_blocks={"remove_videos": lambda _video_ids: None},
        active_block={"block": None},
        single_mode={"is_on": False},
        playlist={"is_shuffle_on_load": lambda: False},
    )


def video_shown_alone(ctx, big=None):
    """Single Mode's `video_shown_alone`, of these videos: `big` gives the
    one shown big, in it."""

    from gridplayer.player.managers.single_mode import SingleModeManager

    return SingleModeManager.video_shown_alone(
        SimpleNamespace(
            _ctx=ctx, _is_on=big is not None, single_mode_video=big or (lambda: None)
        )
    )
