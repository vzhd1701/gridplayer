"""Commands of a VideoBlock that only make sense for some videos, left
undone, quietly, for the rest."""


class VideoBlockPart:
    """A part of a VideoBlock taken out into an object of its own, its
    commands reached as "part.command" (see ActiveBlockManager.cmd_active).

    The guards below ask the block it belongs to.
    """

    def __init__(self, block):
        self._block = block

    def seek_marks(self) -> tuple:
        """What the part marks on the seek bar, SeekMarks; nothing unless it
        says otherwise. Told again with the block's update_seek_marks."""

        return ()

    # The moments the block tells every part of. Told in the order the parts
    # are listed in, but none may count on another's having run: where the
    # order matters, the block calls the one by name.

    def load_started(self) -> None:
        """A load begins, of the same video or another: what was found for
        the last one is let go of."""

    def loaded(self) -> None:
        """The video is up, its player asked and told anything from now on;
        its settings (volume, loop, rate...) are sent right after."""

    def time_reported(self, time_ms: int) -> None:
        """The player says where it is, the block's time still the last one.
        Many times a second: nothing slow."""

    def player_gone(self) -> None:
        """Its player is let go of, asked nothing any more, or there was
        none. The seek bar's marks are told again after, by the block."""

    def cleaning_up(self) -> None:
        """The video failed, or its cell closed; player_gone comes after. One
        that failed stays, and may be loaded again."""

    def closing(self) -> None:
        """The cell is closed for good; cleaning_up comes after."""


def _block_of(obj):
    return obj._block if isinstance(obj, VideoBlockPart) else obj


def only_initialized(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.is_video_initialized:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_seekable(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.is_seekable:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_with_video_tacks(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.video_tracks:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_live(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.is_live:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_local_file(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.is_local_file:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_navigable(func):
    """Only for a video with others to go on to: the files of its folder, or
    the items of its list, links among them."""

    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.is_navigable:
            return None
        return func(*args, **kwargs)

    return wrapper


def only_streamable(func):
    def wrapper(*args, **kwargs):
        block = _block_of(args[0])
        if not block.streams:
            return None
        return func(*args, **kwargs)

    return wrapper
