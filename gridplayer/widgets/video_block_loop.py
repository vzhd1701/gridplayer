"""The loop of a video block: the stretch of it played over and over, and
whether each pass starts somewhere at random.

What is done as it ends is EndingControl's.
"""

from gridplayer.widgets.video_block_guards import VideoBlockPart, only_seekable


class LoopControl(VideoBlockPart):
    @property
    def start(self) -> int:
        if self._block.video_params.loop_start is None:
            return 0

        return self._block.video_params.loop_start

    @property
    def end(self) -> int:
        if self._block.video_params.loop_end is None:
            length = 0
            if self._block.has_driver:
                length = self._block.video_driver.length
            # No margin before the actual end: VLC wraps the input around on
            # its own, and a finished pass is caught after the fact
            return length

        return self._block.video_params.loop_end

    @only_seekable
    def toggle_random(self) -> None:
        self.set_random(not self._block.video_params.is_start_random)

    def set_random(self, is_start_random: bool) -> None:
        """Start each pass somewhere at random, or where the loop starts.

        Kept for a video stopped or still loading too, which goes by it
        once it plays, and for one that is live, which never loops.
        """

        self._block.video_params.is_start_random = is_start_random

    @only_seekable
    def set_start(self) -> None:
        self.set_start_time(self._block.time)

    @only_seekable
    def set_start_time(self, new_time: int | None) -> None:
        loop_end = self._block.video_params.loop_end

        if new_time is not None and loop_end is not None and new_time >= loop_end:
            return

        self._block.video_params.loop_start = new_time

        if new_time is None:
            self._block.loop_start_change.emit(0)
        else:
            self._block.loop_start_change.emit(self._share(new_time, 0))

    @only_seekable
    def set_end(self) -> None:
        self.set_end_time(self._block.time)

    @only_seekable
    def set_end_time(self, new_time: int | None) -> None:
        loop_start = self._block.video_params.loop_start

        if new_time is not None and loop_start is not None and new_time <= loop_start:
            return

        self._block.video_params.loop_end = new_time

        if new_time is None:
            self._block.loop_end_change.emit(100.0)
        else:
            self._block.loop_end_change.emit(self._share(new_time, 100.0))

    def _share(self, time_ms: int, unknown: float) -> float:
        """A time as a share of the video; as given while its length isn't
        known yet."""

        length = self._block.video_driver.length
        return time_ms / length if length else unknown

    @only_seekable
    def reset(self) -> None:
        self.set_start_time(None)
        self.set_end_time(None)
