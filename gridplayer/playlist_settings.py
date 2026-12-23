from collections.abc import Callable, Iterable, Sequence

from pydantic import Field

from gridplayer.models.grid_state import GridState
from gridplayer.params.settings_bindings import (
    GRID_STATE_ATTR,
    PLAYLIST_ATTRS,
    VIDEO_DEFAULT_ATTRS,
)
from gridplayer.settings import Settings

_INSTANCE = None

SAVE_ALL_KEY = "playlist/save_all_settings"

# what a playlist can have of its own, the grid's aside: the grid keeps those
PLAYLIST_SETTINGS = (*PLAYLIST_ATTRS, *VIDEO_DEFAULT_ATTRS)

# the settings, and what is called once any of them has changed
Listener = tuple[frozenset[str], Callable[[], object]]


class _PlaylistSettings:
    """The settings as they are in effect: the open playlist's own values,
    and Settings() for the rest. Who listens is told when a value in effect
    has changed, not when it was only set again."""

    def __init__(self):
        self._overrides: dict = {}
        self._listeners: tuple[Listener, ...] = ()
        # each setting listened to or held, as it was when last told: what is
        # in effect till the next time, whatever another player saves meanwhile
        self._told: dict[str, object] = {}

    def get(self, key: str):
        if key in self._told:
            return self._told[key]
        return self._stored(key)

    def _stored(self, key: str):
        if key in self._overrides:
            return self._overrides[key]
        return Settings().get(key)

    def is_overridden(self, key: str) -> bool:
        return key in self._overrides

    def set(self, key: str, value) -> None:
        self._overrides[key] = value
        self.tell_changes([key])

    def set_from_now_on(self, key: str, value) -> None:
        """For this playlist and those after it, as "Don't ask again" says:
        the setting, and the playlist's own value, if it has one."""

        Settings().set(key, value)

        if self.is_overridden(key):
            self._overrides[key] = value

        self.tell_changes([key])

    def reset(self, key: str) -> None:
        self._overrides.pop(key, None)
        self.tell_changes([key])

    def replace(self, overrides: dict) -> None:
        self._overrides = dict(overrides)
        self.tell_changes()

    def revise(self, overrides: dict) -> None:
        """The playlist's own values as changed in its window. The rest stay
        as last told, where another playlist (`replace`) takes the defaults
        as they are by now."""

        before = self._overrides
        self._overrides = dict(overrides)
        self.tell_changes(
            key
            for key in before.keys() | overrides.keys()
            if key not in before
            or key not in overrides
            or before[key] != overrides[key]
        )

    def clear(self) -> None:
        self.replace({})

    def listen(self, listeners: Sequence[Listener], held: Iterable[str] = ()) -> None:
        """Who is told of changes from now on, in this order, in place of
        those before: what the managers declare in `on_settings`. held: those
        to stay as last told as well, though nobody listens to them."""

        self._listeners = tuple(listeners)
        heard = {key for keys, _slot in self._listeners for key in keys}
        self._told = {key: self._stored(key) for key in heard.union(held)}

    def tell_changes(
        self, keys: Iterable[str] | None = None, *, but: Iterable[str] = ()
    ) -> None:
        """Tell of what is no longer as it was last told, of `keys` only if
        given, and not of those in `but`: each listener once, however many of
        its settings changed.

        Not of what a write changed: with two players open, the settings one
        saves turn up in the other's Settings(), which tells nobody."""

        told = self._told.keys() if keys is None else self._told.keys() & set(keys)
        now = {key: self._stored(key) for key in told - set(but)}
        changed = {key for key, value in now.items() if value != self._told[key]}
        self._told.update(now)

        for heard, slot in self._listeners:
            if not changed.isdisjoint(heard):
                slot()

    def as_dict(self) -> dict:
        return dict(self._overrides)

    def is_keeping_all(self) -> bool:
        """Whether the playlist keeps every setting, not only its own."""

        return bool(self.get(SAVE_ALL_KEY))

    def kept(self) -> dict:
        """What a playlist saved now keeps: the values it has of its own,
        or every value, while it keeps all its settings."""

        if not self.is_keeping_all():
            return dict(self._overrides)

        return {key: self.get(key) for key in PLAYLIST_SETTINGS}

    def keep_all(self, live) -> None:
        """Every value the playlist's own, as it is now, the grid's as the
        grid is: what it saved, so that a change of a default reaches it no
        more than it reaches the file."""

        self._overrides = {
            **self.kept(),
            **grid_values_from_state(live),
            **self._overrides,
        }

    def playlist_kwargs(self) -> dict:
        return playlist_kwargs_from_overrides(self.kept())

    def applied_grid_state(self, live):
        """Live values for overridden grid keys, Settings for the rest."""
        update = {}
        for key, attr in GRID_STATE_ATTR.items():
            if self.is_overridden(key):
                update[attr] = getattr(live, attr)
            else:
                update[attr] = Settings().get(key)
        return live.model_copy(update=update)


def PlaylistSettings() -> _PlaylistSettings:
    global _INSTANCE

    if _INSTANCE is None:
        _INSTANCE = _PlaylistSettings()

    return _INSTANCE


def session_field(setting_name, validate=False):
    return Field(
        default_factory=lambda: PlaylistSettings().get(setting_name),
        validate_default=validate,
    )


def overrides_from_playlist(playlist) -> dict:
    result = {}
    for key, attr in PLAYLIST_ATTRS.items():
        value = getattr(playlist, attr)
        if value is not None:
            result[key] = value
    video = playlist.video_defaults
    for key, attr in VIDEO_DEFAULT_ATTRS.items():
        value = getattr(video, attr)
        if value is not None:
            result[key] = value
    return result


def playlist_kwargs_from_overrides(overrides: dict) -> dict:
    kwargs = {
        attr: overrides[key] for key, attr in PLAYLIST_ATTRS.items() if key in overrides
    }
    video_kwargs = {
        attr: overrides[key]
        for key, attr in VIDEO_DEFAULT_ATTRS.items()
        if key in overrides
    }
    if video_kwargs:
        # Plain dict: Playlist coerces it into PlaylistVideoDefaults, which
        # keeps this module importable without models.playlist (import cycle).
        kwargs["video_defaults"] = video_kwargs
    return kwargs


def grid_values_from_state(grid_state) -> dict:
    return {key: getattr(grid_state, attr) for key, attr in GRID_STATE_ATTR.items()}


def grid_defaults() -> dict:
    return {key: Settings().get(key) for key in GRID_STATE_ATTR}


def grid_overrides_from_state(grid_state) -> dict:
    """Keys the file actually stored, even when they match today's Settings."""
    live = grid_values_from_state(grid_state)
    explicit = grid_state.model_fields_set
    return {key: live[key] for key, attr in GRID_STATE_ATTR.items() if attr in explicit}


def grid_state_for_dump(live) -> GridState:
    """GridState for the playlist file dump.

    Only session-overridden grid attrs are explicit; inherited attrs are left
    to defaults so the fields_set-based dump omits them. ``cells``,
    ``video_order`` and the weights are always explicit (they are not
    settings).
    """
    session = PlaylistSettings()
    is_all = session.is_keeping_all()
    explicit = {
        attr: getattr(live, attr)
        for key, attr in GRID_STATE_ATTR.items()
        if is_all or session.is_overridden(key)
    }
    return GridState(
        **explicit,
        cells=list(live.cells),
        video_order=list(live.video_order),
        sizes=dict(live.sizes),
        col_weights=list(live.col_weights),
        row_weights=list(live.row_weights),
        line_weights=[list(weights) for weights in live.line_weights],
        strip_share=live.strip_share,
        tiles=[tile.model_copy() for tile in live.tiles],
        page_shape=live.page_shape,
        page_height=live.page_height,
        locked_tiles=list(live.locked_tiles),
        locked_homes=[home.model_copy() for home in live.locked_homes],
    )
