from collections.abc import Callable, Mapping
from typing import Any

from PyQt6.QtCore import pyqtSignal

from gridplayer.params.static import NO_FILL_LIMIT, StripMode, StripSide
from gridplayer.player.managers.base import ManagerBase
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.layout.strip import StripVideos
from gridplayer.widgets.video_block import VideoBlock


def video_name(vb: VideoBlock) -> str:
    """What a video is called: its title, or its file's or link's name."""

    return vb.title or vb.video_params.uri_name


class SingleModeManager(ManagerBase):
    """One video shown big, the others out of sight; or, with the strip on,
    small in a strip beside it, still playing (see strip_layout). Show Big
    on one in the strip, a double click by default, shows it big instead: in
    the Strip, it trades places with the big one; in the Fixed Strip, every
    video keeps its place, the big one's held (see HeldPlace).

    The one shown big, in Fill, fills the window only where that cuts no
    more of it than the playlist allows, and is shown whole otherwise (see
    apply_crop)."""

    name = "single_mode"

    mode_changed = pyqtSignal()

    connections = (
        ("mode_changed", "grid.on_single_mode_changed"),
        ("video_blocks.video_count_changed", "set_video_count"),
        ("video_blocks.videos_reloaded", "take_new_cells"),
    )

    on_settings = (
        ("playlist/pause_background_videos", "apply_pause_background_videos"),
        ("playlist/single_mode_strip", "apply_strip"),
        ("playlist/single_mode_strip_side", "relayout"),
        ("playlist/single_mode_crop", "apply_crop"),
    )

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._is_on = False

        # the video shown big, and the others in the strip's order: one shown
        # big trades places with the one it takes the place of, the rest of
        # the strip staying as it is
        self._main: VideoBlock | None = None
        self._strip: list[VideoBlock] = []

        self._pre_sm_states: dict[str, bool] = {}

        # the video given Single Mode's fill limit, the one shown big
        self._cropped: VideoBlock | None = None

    @property
    def does(self) -> Mapping[str, Callable[..., object]]:
        return {
            "next": self.next_single_video,
            "previous": self.previous_single_video,
            "toggle": self.toggle_single_video,
            "show_big": self.show_big,
            "toggle_pause_background_videos": self.toggle_pause_background_videos,
            "set_strip": self.choose_strip,
            "set_strip_side": self.choose_strip_side,
            "set_crop": self.choose_crop,
        }

    @property
    def asks(self) -> Mapping[str, Callable[..., object]]:
        return {
            "is_on": lambda: self.is_on,
            "active_is_in_strip": self.is_active_in_strip,
            "has_several_videos": lambda: len(self._ctx.video_blocks) > 1,
            "can_toggle": self.is_single_mode_available,
            "is_pause_background_videos": self.is_pause_background_videos,
            "is_strip": lambda mode: self.strip_mode() == mode,
            "is_strip_side": lambda side: self.strip_side() == side,
            "is_crop": lambda crop: self.crop() == crop,
        }

    def set_video_count(self, video_count: int) -> None:
        """Exit single mode when number of videos change"""

        if self._is_on:
            self.single_mode_off()

    def take_new_cells(self, new_cells: dict[VideoBlock, VideoBlock]) -> None:
        """Single Mode as it was, in the cells the videos were opened again
        in, given by the old ones."""

        if not self._is_on:
            return

        if self._main not in new_cells:
            self.single_mode_off()
            return

        self._main = new_cells[self._main]
        self._strip = [new_cells[vb] for vb in self._strip if vb in new_cells]
        self._pre_sm_states = {
            new.id: self._pre_sm_states[old.id]
            for old, new in new_cells.items()
            if old.id in self._pre_sm_states
        }
        # let go with its cell
        self._cropped = None

        # a new cell is hidden until it is shown; the strip's by the grid
        self._main.show()
        self.mode_changed.emit()
        self.apply_crop()
        self._app.active_block.update_active_under_mouse()

    @property
    def is_on(self) -> bool:
        return self._is_on

    def is_single_mode_available(self) -> bool:
        return len(self._ctx.video_blocks) >= 1 and self._app.grid.cell_count() > 1

    def video_shown_alone(self) -> VideoBlock | None:
        """The one video in sight on its own, None with several: the only one
        open, or in Single Mode the one shown big, not those in the strip. The
        window and the system's media controls are named after it."""

        video_blocks = list(self._ctx.video_blocks)

        if self._is_on:
            # closed, it is still the big one until Single Mode hears of it
            big = self.single_mode_video()
            return big if any(vb is big for vb in video_blocks) else None

        return video_blocks[0] if len(video_blocks) == 1 else None

    def single_mode_video(self) -> VideoBlock | None:
        """The video shown big, in Single Mode."""

        return self._main if self._is_on else None

    def strip_videos(self) -> StripVideos[VideoBlock] | None:
        """The strip as the grid lays it out (see StripVideos), None with
        no strip shown."""

        mode = self.strip_mode()
        if (
            not self._is_on
            or self._main is None
            or mode == StripMode.OFF
            or len(self._ctx.video_blocks) < 2
            # closed, Single Mode about to be left
            or self._main not in self._ctx.video_blocks
        ):
            return None

        if mode == StripMode.FIXED:
            strip = self._ordered_blocks()
        else:
            # in the strip's order, any not in it yet after
            others = [vb for vb in self._ctx.video_blocks if vb is not self._main]
            kept = [vb for vb in self._strip if vb in set(others)]
            strip = kept + [vb for vb in others if vb not in set(kept)]

        return StripVideos(self._main, strip, self.strip_side())

    def is_active_in_strip(self) -> bool:
        """Whether the active video is one of the strip's, not the one shown
        big."""

        active = self._app.active_block.block
        return self._is_on and self.is_strip() and active not in {None, self._main}

    def show_big(self) -> None:
        if self.is_active_in_strip():
            self._show_big(self._app.active_block.block)

    def strip_mode(self) -> StripMode:
        return PlaylistSettings().get("playlist/single_mode_strip")

    def is_strip(self) -> bool:
        return self.strip_mode() != StripMode.OFF

    def choose_strip(self, mode: StripMode) -> None:
        PlaylistSettings().set("playlist/single_mode_strip", mode)

    def apply_strip(self) -> None:
        """The others shown in the strip, playing, or out of sight."""

        if not self._is_on:
            return

        is_strip = self.is_strip()
        for vb in self._others():
            if is_strip:
                self._restore_playing(vb)
            else:
                self._pause_playing(vb)
                vb.hide()

        # the grid shows those in the strip as it lays them out
        self.mode_changed.emit()

    def strip_side(self) -> StripSide:
        return PlaylistSettings().get("playlist/single_mode_strip_side")

    def choose_strip_side(self, side: StripSide) -> None:
        PlaylistSettings().set("playlist/single_mode_strip_side", side)

    def relayout(self) -> None:
        # the grid lays the strip out again, on its side as it is now
        if self._is_on:
            self.mode_changed.emit()

    def crop(self) -> int:
        """How much of the video shown big may be cut to fill the window,
        in percent (see ViewParams.fill_limit)."""

        return PlaylistSettings().get("playlist/single_mode_crop")

    def choose_crop(self, crop: int) -> None:
        PlaylistSettings().set("playlist/single_mode_crop", crop)

    def apply_crop(self) -> None:
        """The video shown big filling the window as far as the playlist
        allows it to be cut, the one shown big till now as it was."""

        main = self._main if self._is_on else None
        if main is not None and main not in self._ctx.video_blocks:
            main = None

        if self._cropped is not None and self._cropped is not main:
            if self._cropped in self._ctx.video_blocks:
                self._cropped.view.set_fill_limit(NO_FILL_LIMIT)
            self._cropped = None

        if main is not None:
            main.view.set_fill_limit(self.crop())
            self._cropped = main

    def is_pause_background_videos(self) -> bool:
        return PlaylistSettings().get("playlist/pause_background_videos")

    def apply_pause_background_videos(self) -> None:
        if not self._is_on:
            return

        if self.is_pause_background_videos():
            self._pause_hidden_videos()
        else:
            self._restore_hidden_videos()

    def toggle_pause_background_videos(self) -> None:
        PlaylistSettings().set(
            "playlist/pause_background_videos", not self.is_pause_background_videos()
        )

    def _others(self) -> list[VideoBlock]:
        return [vb for vb in self._ctx.video_blocks if vb is not self._main]

    def _hidden(self) -> list[VideoBlock]:
        # those out of sight: none, with the strip
        return [] if self.is_strip() else self._others()

    def _pause_hidden_videos(self) -> None:
        for vb in self._hidden():
            self._pause_playing(vb)

    def _restore_hidden_videos(self) -> None:
        for vb in self._hidden():
            self._restore_playing(vb)

    def toggle_single_video(self) -> None:
        if self._is_on:
            self.single_mode_off()
            return

        if not self.is_single_mode_available():
            return

        self.single_mode_on()

    def next_single_video(self) -> None:
        self._switch_single_video(is_before=False)

    def previous_single_video(self) -> None:
        self._switch_single_video(is_before=True)

    def single_mode_on(self) -> None:
        if self._app.active_block.block is None:
            return

        self._main = self._app.active_block.block
        self._strip = [vb for vb in self._ordered_blocks() if vb is not self._main]
        self._is_on = True

        for vb in self._hidden():
            self._pause_playing(vb)
            vb.hide()

        self.mode_changed.emit()
        self.apply_crop()

    def single_mode_off(self) -> None:
        self._is_on = False

        for vb in self._others():
            self._restore_playing(vb)

        # The grid shows the hidden videos as it lays them out again, all at
        # once. Shown here one by one, each would lay the grid out on the spot.
        self.mode_changed.emit()
        self.apply_crop()

    def _switch_single_video(self, is_before: bool) -> None:
        if not self._is_on or self._main is None:
            return

        next_sv = self._find_next_single_video(self._main, is_before)
        if next_sv is self._main:
            return

        if self.is_strip():
            self._show_big(next_sv)
            return

        current_sv = self._main
        self._set_main(next_sv)

        self._pause_playing(current_sv)
        current_sv.hide()

        self._restore_playing(next_sv)
        next_sv.show()

    def _show_big(self, vb: VideoBlock | None) -> None:
        # one of the strip's, in the big one's place
        if vb is None or vb is self._main:
            return

        self._set_main(vb)
        self.mode_changed.emit()
        # another video under the pointer now, the one shown big till now;
        # with a button held, once it is let go of
        self._app.active_block.update_active_under_mouse()

    def _set_main(self, vb: VideoBlock) -> None:
        # the one shown big till now in the place it leaves in the strip
        if self._main is not None and vb in self._strip:
            self._strip[self._strip.index(vb)] = self._main
        self._main = vb
        self.apply_crop()

    def _ordered_blocks(self) -> list[VideoBlock]:
        return self._ctx.video_blocks.blocks_for_ids(self._app.grid.layout_order())

    def _find_next_single_video(
        self, current_sv: VideoBlock, is_before: bool
    ) -> VideoBlock:
        blocks = self._ordered_blocks()
        if not blocks or current_sv not in blocks:
            return current_sv
        idx = blocks.index(current_sv)
        if is_before:
            return blocks[idx - 1]
        return blocks[(idx + 1) % len(blocks)]

    def _pause_playing(self, vb: VideoBlock) -> None:
        if not self.is_pause_background_videos():
            return
        # held out of the time it follows to play once let go: as playing
        if not vb.is_meant_to_play:
            return
        self._pre_sm_states[vb.id] = False
        vb.set_pause(True)

    def _restore_playing(self, vb: VideoBlock) -> None:
        pre_sm_state = self._pre_sm_states.pop(vb.id, None)
        if pre_sm_state is not None:
            vb.set_pause(pre_sm_state)
