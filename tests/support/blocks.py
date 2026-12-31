"""Stand-ins for a video block, with its parts and the dialogs it opens."""

from dataclasses import replace
from functools import cached_property
from operator import attrgetter
from unittest.mock import MagicMock


def is_block_command(command: str) -> bool:
    """Whether a VideoBlock command, "reload" or "chapters.next", is there:
    the block's own, or one of a part of it (see VideoBlockPart)."""

    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_block_parts import part_classes

    part, _, method = command.rpartition(".")
    owner = VideoBlock if not part else part_classes().get(part)

    return owner is not None and hasattr(owner, method)


def mark_for_loading(block, *commands):
    """These commands of a stand-in for a VideoBlock marked @while_loading
    where the real ones are, for ActiveBlockManager.cmd_active to go by."""

    from gridplayer.widgets.video_block import VideoBlock
    from gridplayer.widgets.video_block_guards import works_while_loading
    from gridplayer.widgets.video_block_parts import part_classes

    for command in commands:
        part, _, method = command.rpartition(".")
        owner = part_classes()[part] if part else VideoBlock
        attrgetter(command)(block).is_for_loading = works_while_loading(
            getattr(owner, method)
        )


def stand_in_dialogs(**answers):
    """`ctx.dialogs` of a video block, no window opened: what asks answers as
    given, `ask_timecode=3000`, or else as Cancel does."""

    from unittest.mock import create_autospec

    from gridplayer.dialogs.block_dialogs import BlockDialogs

    dialogs = create_autospec(BlockDialogs, instance=True)

    for name in vars(BlockDialogs):
        if name.startswith("ask_"):
            getattr(dialogs, name).return_value = answers.pop(name, None)

    assert not answers, f"BlockDialogs has no {', '.join(answers)}"

    return dialogs


def answering(block):
    """A `Mock` of a VideoBlock that asks as the block does, the video asked
    about still in it."""

    block.ask = lambda question, is_of_cell=False: question()
    block.same_video = lambda: lambda: True
    return block


def with_holds(block):
    """A `Mock` of a VideoBlock held and let go of as the block is, and standing
    still where it is held or its video says so."""

    block._holds = set()
    block.hold = lambda *holds: block._holds.update(holds)
    block.let_go = lambda *holds: block._holds.difference_update(holds)

    # a Mock is a class of its own
    type(block).holds = property(lambda cell: frozenset(cell._holds))
    type(block).is_paused = property(
        lambda cell: bool(cell._holds) or cell.video_params.is_paused
    )
    return block


class StandInCell:
    """What a stand-in for a VideoBlock says of the video and the player set on
    it, as the block does."""

    video_params = None
    video_driver = None

    # not kept paused by the app
    holds = frozenset()

    # another video put in it, or closed, while something is asked of it
    is_gone_on = False

    def ask(self, question, is_of_cell=False):
        answer = question()
        return None if self.is_gone_on and not is_of_cell else answer

    def same_video(self):
        return lambda: not self.is_gone_on

    @property
    def is_paused(self):
        return self.video_params.is_paused

    @cached_property
    def load(self):
        from gridplayer.widgets.video_block_load import VideoLoad

        return VideoLoad()

    @property
    def has_video(self):
        return self.video_params is not None

    @property
    def has_driver(self):
        return self.video_driver is not None


def dummy_frame(**track):
    """The player of no video, what it says of the one it is given changed:
    `length`, `chapters`..."""

    from gridplayer.widgets.video_frame_dummy import VideoFrameDummy

    class _Frame(VideoFrameDummy):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)

            self._fake_media_track = replace(self._fake_media_track, **track)

    return _Frame


def block_context(**given):
    """What a video block is given of the player, `ctx`: its overlay always
    shown, nothing synced, registries of its own; the rest answers anything,
    but for what is `given`."""

    from gridplayer.models.overlay_rules import OverlayRules
    from gridplayer.params.static import OverlayShow
    from gridplayer.player.managers.bookmarks import BookmarksRegistry
    from gridplayer.player.managers.lists import MediaListsRegistry

    context = MagicMock()
    context.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )
    context.is_drag_ui = False
    context.is_video_decoding_stopped = False
    context.is_overlay_suppressed = False
    context.synced_view = None
    context.lists = MediaListsRegistry()
    context.bookmarks = BookmarksRegistry()
    context.video_blocks = []
    context.commands.stream_failure.return_value = None

    for name, value in given.items():
        setattr(context, name, value)

    return context


class Cells(list):
    """The cells of the grid, `ctx.video_blocks`, as the managers ask of them."""

    @property
    def video_ids(self):
        return [block.video_id for block in self]

    def by_video_id(self, video_id):
        return next((block for block in self if block.video_id == video_id), None)

    def blocks_for_ids(self, video_ids):
        return [block for i in video_ids if (block := self.by_video_id(i))]


class CellIds:
    """`ctx.video_blocks` with only the ids of its cells, for a grid that is
    asked nothing of the cells themselves."""

    def __init__(self, ids):
        self.video_ids = list(ids)

    def __bool__(self):
        return bool(self.video_ids)

    def __iter__(self):
        return iter(())

    def blocks_for_ids(self, _video_ids):
        return []


def mock_block_parts(block):
    """Give a stand-in for a VideoBlock, Mock(spec=VideoBlock), its parts:
    the spec has only what the class has, and the block makes its parts as
    it is made."""

    from unittest.mock import Mock

    from gridplayer.widgets.video_block_load import VideoLoad
    from gridplayer.widgets.video_block_parts import part_classes

    parts = {name: Mock(spec=part) for name, part in part_classes().items()}
    for name, part in parts.items():
        setattr(block, name, part)
    block._parts = tuple(parts.values())
    block.load = VideoLoad()

    return block


def seek_part_of(block):
    """The seeking of a stand-in for a VideoBlock, a real SeekControl, kept on
    it; its timers are stand-ins too, as a real one takes no Mock as a parent."""

    from unittest.mock import Mock, patch

    from gridplayer.widgets import video_block_seek

    def _timer(_parent):
        return Mock(**{"isActive.return_value": False})

    with patch.object(video_block_seek, "QTimer", side_effect=_timer):
        block.seek = video_block_seek.SeekControl(block)

    return block.seek


def opening_part_of(block):
    """The opening of a stand-in for a VideoBlock, a real OpeningControl, kept
    on it; its link resolver is a stand-in too, for the same reason."""

    from unittest.mock import patch

    from gridplayer.widgets import video_block_opening

    with patch.object(video_block_opening, "VideoURLResolver"):
        block.opening = video_block_opening.OpeningControl(block)

    return block.opening


def overlay_part_of(block, **stood_in):
    """The coming and going of a stand-in's overlay, a real OverlayControl,
    kept on it; its timer is a stand-in, for the same reason. `stood_in`: the
    methods of it that are not to run, by name, with what each gives."""

    from unittest.mock import Mock, patch

    from gridplayer.widgets import video_block_overlay

    with patch.object(video_block_overlay, "QTimer"):
        part = block.overlay_control = video_block_overlay.OverlayControl(block)

    for name, value in stood_in.items():
        setattr(part, name, Mock(return_value=value))

    return part
