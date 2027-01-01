"""What a video block does as its video ends, or its loop does: goes round,
pauses, stops, closes, or goes on to another file.

Where the loop starts and ends is LoopControl's.
"""

from typing import TYPE_CHECKING

from PyQt6.QtCore import QTimer

from gridplayer.params.static import LIST_STEP_END_ACTIONS, VideoEndAction
from gridplayer.utils.media_lists.folder_navigator import StepBy
from gridplayer.widgets.video_block_guards import VideoBlockPart

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock

# the end actions that take the video out of its cell: closed, or another
# file put in its place
LEAVING_END_ACTIONS = frozenset(
    {
        VideoEndAction.NEXT_FILE,
        VideoEndAction.PREVIOUS_FILE,
        VideoEndAction.SHUFFLE_FILE,
        VideoEndAction.CLOSE,
    }
)

# When finished's choices for one that isn't live, and for one with other
# files to go on to: of its folder, or of its list, live or not
_ENDING_HERE = frozenset(
    {
        VideoEndAction.LOOP_FILE,
        VideoEndAction.PAUSE,
        VideoEndAction.STOP,
        VideoEndAction.CLOSE,
    }
)


def end_actions_for(block: "VideoBlock") -> frozenset[VideoEndAction]:
    """When finished's choices for a video, as the menu offers them: none
    for a live stream off a list, which never ends that way."""

    actions = frozenset() if block.is_live else _ENDING_HERE
    if block.is_navigable:
        actions |= LIST_STEP_END_ACTIONS
    return actions


class EndingControl(VideoBlockPart):
    @property
    def is_a_loop(self) -> bool:
        """Whether reaching the end here only starts the video over again.

        A segment is a loop whatever the end action says, and so is the end
        action that loops the file. Everything else leaves the video behind.
        """

        is_segment = (
            self._block.video_params.loop_start is not None
            or self._block.video_params.loop_end is not None
        )

        return (
            is_segment
            or self._block.video_params.end_action == VideoEndAction.LOOP_FILE
        )

    def set_action(self, end_action: VideoEndAction) -> None:
        """What it does once finished. A live stream takes only what it is
        offered: going on to its list's next, none off a list ([ALL]
        When Finished keeps it as it is)."""

        if self._block.is_live and end_action not in end_actions_for(self._block):
            return

        self._block.video_params.end_action = end_action

        self._block.navigation.steps_changed()

        self._block.still.refresh()

    def reach(self) -> None:
        """The end is here, played to or sought past: what the video does then."""

        # A loop start without an end is still a segment: start → EOF.
        if (
            self._block.video_params.loop_end is not None
            or self._block.video_params.loop_start is not None
        ):
            self._loop_to_start()
            return

        end_action = self._block.video_params.end_action

        if self.hold_for_questions():
            return

        if self.step_on(end_action):
            return

        if end_action == VideoEndAction.LOOP_FILE:
            if self._block.sync.hold_at_end():
                return
            self._loop_to_start()
        elif end_action == VideoEndAction.PAUSE:
            self.pause_at_start()
        elif end_action == VideoEndAction.STOP:
            self._block.stop_playback()
        elif end_action == VideoEndAction.CLOSE:
            QTimer.singleShot(0, self._close_at_end)

    def wrapped(self) -> None:
        """The video wrapped around on its own, mind whatever is left to do."""

        is_plain_loop = (
            self._block.video_params.end_action == VideoEndAction.LOOP_FILE
            and self._block.video_params.loop_start is None
            and not self._block.video_params.is_start_random
        )

        # VLC has already looped it seamlessly, which is the whole point;
        # but for one synced by the time, held at its end for the others
        if is_plain_loop:
            self._block.sync.hold_at_end()
            return

        self.reach()

    def _loop_to_start(self) -> None:
        if self._block.video_params.is_start_random:
            self._block.seek.to_random(is_viewers=False)
        else:
            self._block.seek.to_loop_start()

    def step_on(self, end_action: VideoEndAction, by: StepBy = StepBy.END) -> bool:
        """On to another file, or item of the list, if that is what the
        video does at its end; whether it went."""

        step = {
            VideoEndAction.NEXT_FILE: self._block.navigation.next,
            VideoEndAction.PREVIOUS_FILE: self._block.navigation.previous,
            VideoEndAction.SHUFFLE_FILE: self._block.navigation.shuffle,
        }.get(end_action)

        if step is None:
            return False

        step(by=by)

        return True

    def go_on(self, by: StepBy = StepBy.END) -> None:
        """On to another, the way it goes at its end; to the next, where it
        does something else there."""

        if not self.step_on(self._block.video_params.end_action, by):
            self._block.navigation.next(by=by)

    @property
    def is_to_stay(self) -> bool:
        """Something open about the video, which would go with it: a question,
        or its bookmarks being edited."""

        return self._block.bookmarker.is_editing or self._block.is_asking

    def pause_at_start(self) -> None:
        self._block.seek.to_loop_start()
        self._block.set_pause(True, is_viewers=False)

    def hold_for_questions(self) -> bool:
        """Pause at the start in place of an end action that would take the
        video out of its cell, while its bookmarks are being edited or a
        question about it is open, and say whether it did.

        The bookmarks manager, or a bookmark's name being typed or its
        colour picked, holds the video in its cell: closed, or another file
        put in its place, it would take the bookmarks being edited away with
        it. So do the windows that ask about it (VideoBlock.ask), its name
        or its sound's delay: the answer would have nothing to go to. The end
        action is the same again on the next pass.
        """

        end_action = self._block.video_params.end_action

        # a still looped goes on to the next file: see StillControl
        if self._block.is_still and end_action == VideoEndAction.LOOP_FILE:
            end_action = VideoEndAction.NEXT_FILE

        if not self.is_to_stay or end_action not in LEAVING_END_ACTIONS:
            return False

        self.pause_at_start()

        self._block.bookmarker.tell_end_held(end_action)

        return True

    def _close_at_end(self) -> None:
        # opened again, from its start rather than its end, where it would
        # close at once
        self._block.video_params.current_position = 0
        self._block.close()
