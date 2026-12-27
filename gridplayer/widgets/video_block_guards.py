"""Commands of a VideoBlock that only make sense for some videos, left
undone, quietly, for the rest; and those that work while one loads."""

from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Any, ClassVar, ParamSpec, TypeVar

if TYPE_CHECKING:
    from gridplayer.models.seek_mark import SeekMark
    from gridplayer.widgets.video_block import VideoBlock


P = ParamSpec("P")
R = TypeVar("R")
FuncT = TypeVar("FuncT", bound=Callable[..., object])


class VideoBlockPart:
    """A part of a VideoBlock taken out into an object of its own, its
    commands reached as "part.command" (see ActiveBlockManager.cmd_active).

    The guards below ask the block it belongs to.
    """

    # The settings to be told of, and the method to call, as a manager's
    # `on_settings`: called on the part of every video open.
    on_settings: ClassVar[tuple[tuple[str | tuple[str, ...], str], ...]] = ()

    def __init__(self, block: "VideoBlock") -> None:
        self._block = block

    def seek_marks(self) -> "tuple[SeekMark, ...]":
        """What the part marks on the seek bar, SeekMarks; nothing unless it
        says otherwise. Told again with the block's update_seek_marks."""

        return ()

    def due_after(self, after_ms: int) -> int | None:
        """The next time, played on to from this one, that the part is to be
        told of as it is reached (`played_to`), not up to half a second later
        with the player's next report; None for none coming. Asked many times
        a second."""

        return None

    # The moments the block tells every part of. Told in the order the parts
    # are listed in, but none may count on another's having run: where the
    # order matters, the block calls the one by name.

    def load_started(self) -> None:
        """A load begins, of the same video or another: what was found for
        the last one is let go of. What the block found out itself is in its
        `load`, made anew already."""

    def link_read(self) -> None:
        """The site has said what a link is: its title is the block's now,
        its streams, YouTube ID and length are the `load`'s, and its player is
        still to come. Not for a local file."""

    def loaded(self) -> None:
        """The video is up, its player asked and told anything from now on;
        its settings (volume, loop, rate...) are sent right after."""

    def time_reported(self, time_ms: int) -> None:
        """The player says where it is, the block's time still the last one.
        Many times a second: nothing slow."""

    def played_to(self) -> bool:
        """The video has played on, inside its loop, with no seek under way,
        and the block's time is where it is. True if the part has taken it
        elsewhere: the parts after it are not told then."""

        return False

    def seeking(self, seek_ms: int, is_viewers: bool) -> None:
        """A seek is made, by the viewer or by the player itself, the block's
        time still where it was."""

    def player_gone(self) -> None:
        """Its player is let go of, asked nothing any more, or there was
        none. The seek bar's marks are told again after, by the block."""

    def cleaning_up(self) -> None:
        """The video failed, or its cell closed; player_gone comes after. One
        that failed stays, and may be loaded again."""

    def closing(self) -> None:
        """The cell is closed for good; cleaning_up comes after."""


def _block_of(obj: Any) -> "VideoBlock":
    return obj._block if isinstance(obj, VideoBlockPart) else obj


def while_loading(func: FuncT) -> FuncT:
    """A command that is there for the active video while it loads or shows a
    network error, not playable then: any other is dropped (see
    ActiveBlockManager.cmd_active). Choosing audio is one, as choosing it is
    what started the reload that the next choice would otherwise land in."""

    # a function takes any attribute, which its type says nothing of
    marked: Any = func
    marked.is_for_loading = True

    return func


def works_while_loading(command: object) -> bool:
    return getattr(command, "is_for_loading", False) is True


def only_initialized(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.is_video_initialized:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_seekable(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.is_seekable:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_with_video_tacks(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.video_tracks:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_live(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.is_live:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_local_file(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.is_local_file:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_navigable(func: Callable[P, R]) -> Callable[P, R | None]:
    """Only for a video with others to go on to: the files of its folder, or
    the items of its list, links among them."""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.is_navigable:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_streamable(func: Callable[P, R]) -> Callable[P, R | None]:
    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R | None:
        block = _block_of(args[0])
        if not block.streams:
            return None
        return func(*args, **kwargs)

    return wrapper
