"""The Video Parameters window's Playback tab, for VideoParametersManager:
what it shows of the videos picked, and what its controls do to them.

The speed, what comes once finished, the loop and a list's and a stream's
settings are the window's to undo (PlayState), as the picture is; copied in
groups, all but the loop's times, which are one file's; each card's reset
puts back a new video's. Jumps to a chapter, a bookmark, another file or by
a step, bookmarks added, an offset, a list left and a stream's quality are
as the menu does them: not undone.

The speed set for the videos picked is as the menu sets it, for the others
to follow where speeds are synced, those that follow part of the same change
to undo; one set for one video in its row of the panel is its own, as is
one put back by an undo, a paste or a reset.
"""

from typing import Any, NamedTuple

from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs.video_parameters_playback import (
    SPEED_SCALE,
    PlaybackPicked,
    loop_time_txt,
)
from gridplayer.params.static import (
    ListEndAction,
    ListFailAction,
    NetworkRetryMode,
    VideoEndAction,
)
from gridplayer.player.managers.active_block import stream_qualities
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.video.step_sizes import seek_step_label
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_ending import end_actions_for


class PlayState(NamedTuple):
    """What of a video's playback the window undoes."""

    rate: float
    end_action: VideoEndAction
    play_time_sec: int
    is_dir_recursive: bool
    is_start_random: bool
    loop_start: int | None
    loop_end: int | None
    list_end_action: ListEndAction
    list_fail_action: ListFailAction
    list_fail_wait_sec: int
    network_retry_mode: NetworkRetryMode
    network_retry_times: int
    auto_reload_timer_min: int


# what each card's reset puts back, by its key
PLAY_CARDS = {
    "loop": ("loop_start", "loop_end", "is_start_random"),
    "source": (
        "end_action",
        "play_time_sec",
        "is_dir_recursive",
        "list_end_action",
        "list_fail_action",
        "list_fail_wait_sec",
    ),
    "stream": (
        "network_retry_mode",
        "network_retry_times",
        "auto_reload_timer_min",
    ),
}


def play_of(block: VideoBlock) -> PlayState:
    params = block.video_params
    return PlayState(*(getattr(params, name) for name in PlayState._fields))


def new_video_play() -> PlayState:
    """As a new video's playback is: the defaults for new videos, no loop."""

    settings = PlaylistSettings()

    return PlayState(
        rate=settings.get("video_defaults/rate"),
        end_action=settings.get("video_defaults/end_action"),
        play_time_sec=settings.get("video_defaults/play_time"),
        is_dir_recursive=settings.get("video_defaults/dir_recursive"),
        is_start_random=settings.get("video_defaults/random_loop"),
        loop_start=None,
        loop_end=None,
        list_end_action=settings.get("video_defaults/list_end_action"),
        list_fail_action=settings.get("video_defaults/list_fail_action"),
        list_fail_wait_sec=settings.get("video_defaults/list_fail_wait"),
        network_retry_mode=settings.get("video_defaults/network_retry_mode"),
        network_retry_times=settings.get("video_defaults/network_retry_times"),
        auto_reload_timer_min=settings.get("video_defaults/auto_reload_timer"),
    )


def put_play(block: VideoBlock, play: PlayState) -> None:
    """What of it differs, set as the menu sets it; the speed its own, not
    followed by the others: an undo, a paste or a reset puts each back as
    it was."""

    now = play_of(block)

    if (play.loop_start, play.loop_end) != (now.loop_start, now.loop_end):
        set_loop(block, play.loop_start, play.loop_end)

    for name in PlayState._fields:
        value = getattr(play, name)
        if name in {"loop_start", "loop_end"} or not applies(block, name, value):
            continue
        if value != getattr(now, name):
            set_play_of(block, name, value, is_synced=False)


def set_play_of(
    block: VideoBlock, name: str, value: Any, is_synced: bool = True
) -> None:
    """One thing of a video's playback, as the menu sets it."""

    if name == "rate":
        set_rate(block, value, is_synced)
    elif name == "end_action":
        block.ending.set_action(value)
    elif name == "play_time_sec":
        block.rotation.set_time(value)
    elif name == "is_dir_recursive":
        block.navigation.set_dir_recursive(value)
    elif name == "is_start_random":
        block.loop.set_random(value)
    elif name == "loop_start":
        set_loop(block, value, block.video_params.loop_end)
    elif name == "loop_end":
        set_loop(block, block.video_params.loop_start, value)
    elif name == "list_end_action":
        block.navigation.set_list_end_action(value)
    elif name == "list_fail_action":
        block.recovery.set_fail_action(value)
    elif name == "list_fail_wait_sec":
        block.recovery.set_fail_wait(value)
    elif name == "network_retry_mode":
        block.recovery.set_retry_mode(value)
    elif name == "network_retry_times":
        block.recovery.set_retry_times(value)
    elif name == "auto_reload_timer_min":
        if block.is_video_initialized and block.is_live:
            block.stream.set_reload_timer(value)
        else:
            block.video_params.auto_reload_timer_min = value


def set_rate(block: VideoBlock, rate: float, is_synced: bool = True) -> None:
    """Its speed; for the others to follow where speeds are synced, as the
    menu's Faster and Slower. Kept for one still loading."""

    if is_synced:
        block.manual_rate("follow_rate", rate)
    else:
        block.follow_rate(rate)


def set_loop(block: VideoBlock, start_ms: int | None, end_ms: int | None) -> None:
    """Its loop's start and end, None for the video's own; one that would
    end before it starts left as it is. Kept for one still loading."""

    if _ends_before_it_starts(start_ms, end_ms):
        return

    params = block.video_params

    if not block.is_video_initialized:
        params.loop_start, params.loop_end = start_ms, end_ms
        return

    length = block.video_driver.length
    if length:
        if start_ms is not None and start_ms >= length:
            return
        end_ms = None if end_ms is None else min(end_ms, length)
        if _ends_before_it_starts(start_ms, end_ms):
            return

    # cleared first: the new start can lie past the old end
    loop = block.loop
    if (start_ms, end_ms) != (params.loop_start, params.loop_end):
        loop.reset()
        loop.set_start_time(start_ms)
        loop.set_end_time(end_ms)


def _ends_before_it_starts(start_ms: int | None, end_ms: int | None) -> bool:
    return start_ms is not None and end_ms is not None and start_ms >= end_ms


def reset_play(play: PlayState, new: PlayState, card: str) -> PlayState:
    """A card's settings as a new video has them."""

    return play._replace(**{name: getattr(new, name) for name in PLAY_CARDS[card]})


def is_seekable(block: VideoBlock) -> bool:
    """Loaded, and neither live nor a still: one not loaded isn't either, as
    far as it says."""

    return block.is_video_initialized and block.is_seekable


def seekable(blocks: list[VideoBlock]) -> list[VideoBlock]:
    """Those loaded that aren't live: their speed, loop and bookmarks set."""

    return [block for block in blocks if is_seekable(block)]


def has_chapters(block: VideoBlock) -> bool:
    return is_seekable(block) and bool(block.chapters.all)


def playback_picked(
    blocks: list[VideoBlock],
    numbers: dict[str, int],
    names: dict[str, str],
    new_play: PlayState,
) -> PlaybackPicked:
    """What the Playback tab shows of these, the videos picked; new_play as
    a new video has it."""

    def video(block: VideoBlock) -> tuple[object, int, str]:
        return block.video_id, numbers[block.video_id], names[block.video_id]

    not_live = seekable(blocks)
    lists = [block for block in blocks if block.media_list is not None]
    network = [block for block in blocks if not block.opening.is_playing_file]
    live = [block for block in network if block.is_video_initialized and block.is_live]
    folders = [
        block for block in blocks if block.is_local_file and block.media_list is None
    ]
    ends = {block: end_actions_for(block) for block in blocks}
    ending = [block for block in blocks if ends[block]]
    any_ends = frozenset().union(*ends.values())
    is_one = len(blocks) == 1

    picked = PlaybackPicked(
        videos=[video(block) for block in blocks],
        unloaded=sum(not block.is_video_initialized for block in blocks),
        live=sum(block.is_video_initialized and block.is_live for block in blocks),
        seekable_videos=[video(block) for block in not_live],
        speed=[round(block.video_params.rate * SPEED_SCALE) for block in not_live],
        times=[(block.time or 0, block.video_driver.length or 0) for block in not_live],
        end_action=[block.video_params.end_action for block in ending],
        end_choices=[action for action in VideoEndAction if action in any_ends],
        play_time=[
            block.video_params.play_time_sec for block in blocks if block.is_navigable
        ],
        recursive=[block.video_params.is_dir_recursive for block in folders],
        has_chapters=any(has_chapters(block) for block in blocks),
        bookmarks=len(
            {
                (block.video_params.uri, bookmark.time_ms)
                for block in not_live
                for bookmark in block.bookmarks
            }
        ),
        can_edit_bookmarks=is_one and bool(not_live),
        can_change_file=any(block.is_navigable for block in blocks),
        is_playing=is_any_playing(blocks),
        offsets=[block.video_params.sync_offset_ms for block in not_live],
        seek_steps=(seek_step_label("short"), seek_step_label("long")),
        loop_start=[loop_time_txt(block.video_params.loop_start) for block in not_live],
        loop_end=[loop_time_txt(block.video_params.loop_end) for block in not_live],
        random=[block.video_params.is_start_random for block in not_live],
        list_end=[block.video_params.list_end_action for block in lists],
        list_fail=[block.video_params.list_fail_action for block in lists],
        list_fail_wait=[block.video_params.list_fail_wait_sec for block in lists],
        retry_mode=[block.video_params.network_retry_mode for block in network],
        retry_times=[block.video_params.network_retry_times for block in network],
        reload_min=[block.video_params.auto_reload_timer_min for block in live],
        default_speed=round(new_play.rate * SPEED_SCALE),
    )

    if is_one:
        block = blocks[0]

        if has_chapters(block):
            chapters = block.chapters
            picked.chapters = [
                (index, chapters.name(index)) for index in range(len(chapters.all))
            ]
            picked.chapter = chapters.playing

        if lists:
            picked.list_place = block.navigation.list_place_txt

        if len(block.streams) > 1:
            standing, video_rungs, audio_rungs = stream_qualities(block)
            # the rung a choice came to: in its name, "Auto (720p)"
            picked.qualities = [
                (quality, title)
                for quality, title, _is_playing in (
                    *standing,
                    *video_rungs,
                    *audio_rungs,
                )
            ]
            picked.quality = block.video_params.stream_quality

    return picked


def is_any_playing(blocks: list[VideoBlock]) -> bool:
    return any(block.is_video_initialized and not block.is_paused for block in blocks)


def set_paused(block: VideoBlock, is_paused: bool) -> None:
    """Paused or played as the menu's Play / Pause does it, the others
    following where playing and pausing is synced; one stopped, started."""

    if not block.is_video_initialized:
        block.set_pause(is_paused)
        return

    if block.is_paused != is_paused:
        block.play_pause()


def do_playback(
    block: VideoBlock, name: str, value: Any, window: QWidget | None = None
) -> None:
    """What the tab asks of one video that isn't a change to undo: a jump,
    a bookmark, the list or the stream's quality, as the menu does it. The
    bookmarks manager over the window given."""

    # a move where it has nowhere to go: none
    if name in SEEK_MOVES and not moves(block, name):
        return

    # an offset for one with no time to place it by: none
    if name in OFFSET_CHANGES and not is_seekable(block):
        return

    if name == "chapter":
        block.manual_seek("chapters.seek", value)
    elif name == "chapter_step":
        block.manual_seek("chapters.next" if value > 0 else "chapters.previous")
    elif name == "bookmark_step":
        block.manual_seek("bookmarker.next" if value > 0 else "bookmarker.previous")
    elif name == "go_to":
        kind, where = value
        if kind == "percent":
            block.manual_seek("seek.to_percent", where)
        else:
            block.manual_seek("seek.to", where)
    elif name == "random_time":
        block.manual_seek("seek.to_random")
    elif name == "seek_step":
        slot, direction = value
        block.manual_seek("seek.by_step", slot, direction)
    elif name == "percent_step":
        block.manual_seek("seek.by_percent", value)
    elif name == "frame_step":
        block.manual_seek("seek.next_frame" if value > 0 else "seek.previous_frame")
    elif name == "file_step" and block.is_navigable:
        if value > 0:
            block.navigation.next()
        else:
            block.navigation.previous()
    elif name == "random_file" and block.is_navigable:
        block.navigation.shuffle()
    elif name == "add_bookmark":
        block.bookmarker.add()
    elif name == "manage_bookmarks":
        block.bookmarker.manage(parent=window)
    elif name == "open_list":
        block.navigation.show_list_window()
    elif name == "leave_list" and block.media_list is not None:
        block.navigation.leave_list()
    elif name == "quality":
        block.stream.switch_quality(value)
    elif name == "offset_step":
        block.sync.shift_offset(value)
    elif name == "offset_frame_step":
        block.sync.shift_offset_frames(value)
    elif name == "offset_set":
        block.sync.set_offset(value)
    elif name == "offset_reset":
        block.sync.reset_offset()


# what is set for the videos picked as one change to undo, by the tab's
# name for it; those with "_now" or "loop_chapter" each where it is
UNDONE = frozenset(
    {*PlayState._fields, "loop_start_now", "loop_end_now", "loop_chapter"}
)
# what a slider or a number box sets, one change as it moves
PLAY_NUMBERS = frozenset(
    {
        "rate",
        "list_fail_wait_sec",
        "network_retry_times",
        "auto_reload_timer_min",
    }
)
# the moves the others follow where seeks are synced: made once then
SEEK_MOVES = frozenset(
    {
        "chapter_step",
        "bookmark_step",
        "seek_step",
        "percent_step",
        "frame_step",
        "go_to",
        "random_time",
    }
)


def moves(block: VideoBlock, name: str) -> bool:
    """Whether a video has somewhere to go by this move."""

    if name == "chapter_step":
        return has_chapters(block)
    if name == "bookmark_step":
        return is_seekable(block) and bool(block.bookmarks)
    return is_seekable(block)


# an offset changed: each video moves by it on its own, the others staying
OFFSET_CHANGES = frozenset(
    {"offset_step", "offset_frame_step", "offset_set", "offset_reset"}
)

# what each of the videos picked does on its own, as the menu does it for one;
# the rest of do_playback only where one is picked
EACH_DOES = SEEK_MOVES | OFFSET_CHANGES | {"file_step", "random_file", "leave_list"}


def change_play(block: VideoBlock, name: str, value: Any) -> None:
    """One thing of the tab set for a video, as a change to undo: the speed
    from hundredths."""

    if name == "rate":
        set_rate(block, value / SPEED_SCALE)
    elif name == "loop_start_now":
        block.loop.set_start()
    elif name == "loop_end_now":
        block.loop.set_end()
    elif name == "loop_chapter":
        if has_chapters(block):
            block.chapters.loop()
    else:
        set_play_of(block, name, value)


def applies(block: VideoBlock, name: str, value: object = None) -> bool:
    """Whether this of the tab is a video's to set: the speed and the loop
    one neither live nor a still (loaded or not), When finished (this one of its choices, given) as the
    menu has it, the play time one with others to go on to, the subfolders a local file's not on a list, a list's
    settings one playing a list, a network error one over the network, an
    auto reload a live one, and where it is one where it has loaded."""

    if name == "end_action":
        actions = end_actions_for(block)
        return bool(actions) if value is None else value in actions
    if name in {"rate", "is_start_random", "loop_start", "loop_end"}:
        return block.is_seekable
    if name in {"loop_start_now", "loop_end_now", "loop_chapter"}:
        return is_seekable(block)
    if name == "play_time_sec":
        return block.is_navigable
    if name == "is_dir_recursive":
        return block.is_local_file and block.media_list is None
    if name in {"list_end_action", "list_fail_action", "list_fail_wait_sec"}:
        return block.media_list is not None
    if name in {"network_retry_mode", "network_retry_times"}:
        return not block.opening.is_playing_file
    if name == "auto_reload_timer_min":
        return block.is_video_initialized and block.is_live
    return True


# what the tab sets only for a video loaded, as the menu: one that isn't may
# turn out live, and its loop can't be held to a length not known
LOADED_ONLY = frozenset({"rate", "is_start_random", "loop_start", "loop_end"})


def can_set(block: VideoBlock, name: str, value: object = None) -> bool:
    """Whether the tab sets this for a video now: as it applies, the speed
    and the loop once it has loaded. An undo or a paste puts back what
    applies, loaded or not."""

    if name in LOADED_ONLY and not block.is_video_initialized:
        return False
    return applies(block, name, value)


def change_targets(
    blocks: list[VideoBlock], name: str, value: object = None
) -> list[VideoBlock]:
    """Those of the videos picked a change of this, to this value, is for."""

    return [block for block in blocks if can_set(block, name, value)]


def card_targets(blocks: list[VideoBlock], card: str) -> list[VideoBlock]:
    """Those of the videos picked a card's reset is for."""

    return [
        block
        for block in blocks
        if any(can_set(block, name) for name in PLAY_CARDS[card])
    ]


def resettable_play(blocks: list[VideoBlock], new: PlayState) -> set[str]:
    """The cards of the tab some video picked has changed from a new one."""

    plays = [(block, play_of(block)) for block in blocks]
    return {
        card
        for card, names in PLAY_CARDS.items()
        if any(
            getattr(play, name) != getattr(new, name)
            for block, play in plays
            for name in names
            if can_set(block, name, getattr(new, name))
        )
    }
