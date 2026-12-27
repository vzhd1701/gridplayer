"""A picture in a cell, drawn by Qt: no player behind it.

See utils/video/pictures.py for why. The cell takes this frame in place of its
player's for a picture Qt reads (OpeningControl._make_driver); everything
else of the cell goes on as for a video, the view (zoom, crop, turn, aspect
ratio) drawn by the software surface as for a frame VLC hands over.

The picture is read in the background at the size it is shown, not all of
it: a 48 MP photo whole is 183 MB, at a cell's size a few. Zoomed in past
that, or the cell grown, it is read again sharper.

An animated GIF or WebP is read whole, every frame, and played from memory
by PictureDriver: it has a length, plays, pauses, seeks, steps a frame and
goes faster or slower as a video does.

Brightness, the effects and the rest (utils/video/picture_effects.py) are done
on a still as it is read, and done again from what was read when they
change; on an animation's frames as each is shown, kept once done.
"""

import functools
import math
from bisect import bisect_right
from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from typing import Any

from PyQt6.QtCore import QElapsedTimer, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QImage, QTransform
from PyQt6.QtWidgets import QWidget

from gridplayer.drivers.base import VideoDriverBase
from gridplayer.models.audio_device import AudioDevice
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.media import Media, MediaInput, VideoTrack
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import (
    ROTATION_TRANSFORMS,
    AudioChannelMode,
    PictureScaling,
    SeekAim,
    VideoDeinterlace,
    VideoDeinterlaceMode,
    VideoTransform,
)
from gridplayer.utils.qt import translate
from gridplayer.utils.there import there
from gridplayer.utils.video.picture_effects import changed
from gridplayer.utils.video.pictures import (
    PictureError,
    ReadAnimation,
    ReadPicture,
    animation_size,
    read_changed,
    run_later,
)
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_surface_sw import (
    PaintedVideoFrame,
    SoftwareVideoSurface,
)

# read again sharper once it is shown this much bigger than it was read
_SHARPER_SHARE = 1.1

# how long the view is to rest before it is read again sharper: a zoom or a
# resize goes through many sizes on the way
_SHARPER_WAIT_MS = 150
# but sooner where it shows blurred: read for a cell just made, still small,
# or zoomed in a step
_BLURRED_SHARE = 2
_BLURRED_WAIT_MS = 30

# how often an animation says its time at most, as a player does: its frames
# may come 50 a second
_TIME_EVERY_MS = 200

# each turn or flip, as a player hands its frames over: turned clockwise
_TURNS = {
    VideoTransform.ROTATE_90: QTransform().rotate(90),
    VideoTransform.ROTATE_180: QTransform().rotate(180),
    VideoTransform.ROTATE_270: QTransform().rotate(270),
    VideoTransform.HFLIP: QTransform().scale(-1, 1),
    VideoTransform.VFLIP: QTransform().scale(1, -1),
    # across the diagonal from top left, and from top right
    VideoTransform.TRANSPOSE: QTransform(0, 1, 1, 0, 0, 0),
    VideoTransform.ANTITRANSPOSE: QTransform(0, -1, -1, 0, 0, 0),
}


# a read asked for: which picture loaded it is of, its kind and its number
_Read = tuple[int, str | None, int]


class PictureSurface(SoftwareVideoSurface):
    """The picture as read, which may be smaller than the picture is: the
    view is worked out in the picture's own pixels."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._picture_size: tuple[int, int] | None = None
        # as read, before it is turned
        self._source: QImage | None = None
        self._transform = VideoTransform.NONE

    def picture_size(self) -> tuple[int, int]:
        if self._picture_size is None or not self.has_frame():
            return super().picture_size()

        width, height = self._picture_size

        if self._transform in ROTATION_TRANSFORMS:
            return height, width

        return width, height

    def set_transform(self, transform: VideoTransform) -> None:
        """Turned or flipped as a player would hand it over: the view is
        worked out for the frame as it comes (see calc_view_placement)."""

        if transform == self._transform:
            return

        self._transform = transform

        if self._source is not None:
            self.present_frame(self._source)

    def present_picture(self, picture: ReadPicture | ReadAnimation) -> None:
        self._picture_size = picture.size
        self.present_frame(picture.image)

    def set_smooth(self, is_smooth: bool) -> None:
        if is_smooth != self.is_smooth:
            self.is_smooth = is_smooth
            self.update()

    def present_frame(self, image: QImage) -> None:
        self._source = image

        turn = _TURNS.get(self._transform)
        self._image = image if turn is None else image.transformed(turn)
        self._rgb = None
        self._is_black = False
        self.update()

    def read_size(self) -> tuple[int, int]:
        return self.frame_size()


class PictureDriver(VideoDriverBase):
    """A still: nothing plays, a play or a pause is said back at once, as a
    player would once it has.

    An animation: its frames shown each for as long as it says, by the time
    played, which goes by a clock and the speed rather than by counting
    frames shown; at its end it goes round, as VLC does, the time falling
    back saying so (see is_loop_wrapped).
    """

    def __init__(self, show_frame: Callable[[QImage], None], **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._show_frame = show_frame

        # as read
        self._frames: tuple[QImage, ...] = ()
        # brightness and the rest, and the frames changed by them so far
        self._picture = VideoPicture()
        self._changed: dict[int, QImage] = {}
        # where each frame starts, in ms
        self._starts: tuple[int, ...] = ()
        self._length = 0
        self._shown: int | None = None

        self._is_paused = True
        self._rate = 1.0
        # where it was as the clock started, and the clock
        self._at_ms = 0.0
        self._clock = QElapsedTimer()
        self._last_told_ms: int | None = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    def animate(self, animation: ReadAnimation, is_paused: bool, at_ms: int) -> None:
        """Its frames, from at_ms on: where it was before a reload."""

        self._frames = animation.frames
        self._changed = {}
        self._starts = animation.starts[:-1]
        self._length = animation.length
        self._shown = None
        self._at_ms = float(min(max(at_ms, 0), self._length - 1))
        self._is_paused = is_paused

        self._show(self._at_ms)

        if not is_paused:
            self._clock.start()
            self._next_frame_later()

    def stand(self, is_paused: bool) -> None:
        """A still, played or paused as it is loaded."""

        self._is_paused = is_paused

    @property
    def is_paused(self) -> bool:
        return self._is_paused

    @property
    def time_ms(self) -> int:
        return int(self._played_ms())

    def replace_frames(self, frames: tuple[QImage, ...]) -> None:
        """The same frames read sharper."""

        if len(frames) != len(self._frames):
            return

        self._frames = frames
        self._changed = {}
        self._shown = None
        self._show(self._played_ms())

    def frame_shown(self) -> QImage | None:
        if self._shown is None:
            return None

        return self._frame(self._shown)

    def stop_animation(self) -> None:
        self._timer.stop()
        self._frames = ()
        self._changed = {}

    def load_video(self, media_input: MediaInput) -> None: ...

    def snapshot(self) -> None: ...

    def screenshot(self) -> None: ...

    def play(self) -> None:
        self.set_pause(False)

    def set_pause(self, is_paused: bool) -> None:
        if self._frames and is_paused != self._is_paused:
            if is_paused:
                self._at_ms = self._played_ms()
                self._timer.stop()
            else:
                self._clock.start()
                self._next_frame_later()

        self._is_paused = is_paused

        self.playback_status_changed_emit(is_paused)

    def set_time(self, seek_ms: int, aim: SeekAim = SeekAim.EXACT) -> None:
        if not self._frames:
            return

        if aim in {SeekAim.NEXT_FRAME, SeekAim.PREVIOUS_FRAME}:
            step = 1 if aim == SeekAim.NEXT_FRAME else -1
            seek_ms = self._starts[
                (self._frame_at(self._played_ms()) + step) % len(self._frames)
            ]

        self._at_ms = float(min(max(seek_ms, 0), self._length - 1))
        self._clock.start()

        self._show(self._at_ms)
        self._tell_time(self._at_ms, is_now=True)

        if aim in {SeekAim.NEXT_FRAME, SeekAim.PREVIOUS_FRAME}:
            self.frame_stepped.emit()

        if not self._is_paused:
            self._next_frame_later()

    def steps_own_frames(self) -> bool:
        return bool(self._frames)

    def set_playback_rate(self, rate: float) -> None:
        if self._frames and not self._is_paused:
            self._at_ms = self._played_ms()
            self._clock.start()

        self._rate = rate

        if self._frames and not self._is_paused:
            self._next_frame_later()

    def cleanup_start(self) -> None:
        self.stop_animation()

        super().cleanup_start()

    def _played_ms(self) -> float:
        if self._is_paused or not self._clock.isValid():
            return self._at_ms

        return self._at_ms + self._clock.elapsed() * self._rate

    def _frame_at(self, at_ms: float) -> int:
        return bisect_right(self._starts, at_ms % self._length) - 1

    def _show(self, at_ms: float) -> None:
        place = self._frame_at(at_ms)

        if place != self._shown:
            self._shown = place
            self._show_frame(self._frame(place))

    def _frame(self, place: int) -> QImage:
        """The frame as the picture values change it: one at a time, as it
        is shown, so that a change is seen at once; its grain its own."""

        frame = self._frames[place]

        if not self._picture.is_changed:
            return frame

        done = self._changed.get(place)
        if done is None:
            done = self._changed[place] = changed(frame, self._picture, seed=place)

        return done

    def _next_frame_later(self) -> None:
        played = self._played_ms()
        place = self._frame_at(played)
        passes = math.floor(played / self._length)

        next_start = passes * self._length + (
            self._starts[place + 1] if place + 1 < len(self._starts) else self._length
        )

        wait = (next_start - played) / max(self._rate, 0.01)
        self._timer.start(max(math.ceil(wait), 1))

    def _tick(self) -> None:
        if not self._frames or self._is_paused:
            return

        played = self._played_ms()
        is_round = played >= self._length

        if is_round:
            # gone round, as many times as it has
            played %= self._length
            self._at_ms = played
            self._clock.start()

        self._show(played)
        self._tell_time(played, is_now=is_round)
        self._next_frame_later()

    def _tell_time(self, at_ms: float, is_now: bool) -> None:
        told = int(at_ms)
        last = self._last_told_ms

        if is_now or last is None or abs(told - last) >= _TIME_EVERY_MS:
            self._last_told_ms = told
            self.time_changed_emit(told)

    def audio_set_mute(self, is_muted: bool) -> None: ...

    def audio_set_volume(self, volume: float) -> None: ...

    def set_audio_track(self, track_id: int | None) -> None: ...

    def set_audio_device(self, device: AudioDevice | None) -> None: ...

    def add_audio_slave(self, uri: str) -> None: ...

    def set_video_track(self, track_id: int | None) -> None: ...

    def set_subtitle_track(self, track_id: int | None) -> None: ...

    def add_subtitle_slave(self, uri: str) -> None: ...

    def set_audio_channel_mode(self, mode: AudioChannelMode) -> None: ...

    def set_deinterlace(
        self, deinterlace: VideoDeinterlace, mode: VideoDeinterlaceMode
    ) -> None: ...

    def set_picture(self, picture: VideoPicture) -> None:
        if picture == self._picture:
            return

        self._picture = picture
        self._changed = {}

        if self._shown is not None:
            self._show_frame(self._frame(self._shown))

    def set_transform(self, transform: VideoTransform) -> None: ...

    def set_audio_delay(self, delay_ms: int) -> None: ...

    def set_subtitle_delay(self, delay_ms: int) -> None: ...

    def set_subtitle_style(self, style: SubtitleStyle) -> None: ...

    def set_audio_effects(self, effects: AudioEffects) -> None: ...


class VideoFramePicture(PaintedVideoFrame, VideoFrameBase):
    video_driver: PictureDriver  # ty: ignore[incompatible-mutable-override]
    video_surface: PictureSurface  # ty: ignore[incompatible-mutable-override]
    surface_class = PictureSurface

    # not a player's: see VideoBlockStatus.player_error
    media_lib = None

    # a read done, on a thread of its own: what to do with it here
    _came = pyqtSignal(object)

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self._media_input: MediaInput | None = None
        self._is_paused_on_load = False
        # brightness and the rest, as they are now
        self._picture = VideoPicture()
        # the still on show, as read: changed again from it
        self._still: ReadPicture | None = None
        # an animation's frames, 0 for a still
        self._frame_count = 0
        # the picture loaded: a read for one before it, or for a frame let
        # go of, is dropped
        self._generation = 0
        # the last read of each kind, those before it dropped; screenshots
        # are of no kind, every one asked for is taken
        self._read_count = 0
        self._last_reads: dict[str, int] = {}
        # those still to be read, each let go of once another replaces it
        self._pending: dict[str, Future] = {}

        # the first read, once the cell is laid out: see load_video
        self._load_timer = QTimer(self)
        self._load_timer.setSingleShot(True)
        self._load_timer.setInterval(0)
        self._load_timer.timeout.connect(self._read_loaded)

        self._sharper_timer = QTimer(self)
        self._sharper_timer.setSingleShot(True)
        self._sharper_timer.timeout.connect(self._read_sharper)

        self._came.connect(self._on_came, Qt.ConnectionType.QueuedConnection)

    @property
    def _asked(self) -> MediaInput:
        return there(self._media_input, "The frame has no picture to read")

    def driver_setup(self, vlc_options: list[str]) -> VideoDriverBase:
        return PictureDriver(
            show_frame=lambda image: self.video_surface.present_frame(image),
            parent=self,
        )

    def load_video(self, media_input: MediaInput) -> None:
        super().load_video(media_input)

        self._generation += 1
        self._is_paused_on_load = media_input.video.is_paused
        self._frame_count = 0
        self._still = None
        self._picture = media_input.video.picture
        self.video_driver.set_picture(self._picture)
        self._media_input = media_input
        self.set_picture_scaling(media_input.video.picture_scaling)
        self.video_surface.set_transform(media_input.video.transform)

        # Once the cell is laid out: cells opened together are sized after
        # they are made, and an animation read for the size a cell had then
        # would be read again whole, every frame.
        self._load_timer.start()

    def set_transform(self, transform: VideoTransform) -> None:
        self.video_surface.set_transform(transform)

        super().set_transform(transform)

    def set_picture_scaling(self, scaling: PictureScaling) -> None:
        self.video_surface.set_smooth(scaling is not PictureScaling.PIXELATED)

    def _read_loaded(self) -> None:
        if self._is_cleanup_requested:
            return

        media_input = self._asked

        # to cover the cell, zoomed as it is: Fill shows it that big, and
        # what Fit shows smaller is read again no smaller
        width = max(media_input.size[0], self.width())
        height = max(media_input.size[1], self.height())
        scale = self.devicePixelRatioF() * max(media_input.view.scale, 1)
        fit = (round(width * scale), round(height * scale))

        self._read("load", self._upright(fit), then=self._loaded, is_animated=True)

    def _upright(self, size: tuple[int, int]) -> tuple[int, int]:
        """A size as shown, turned or not, as the picture is stored: what
        it is read at."""

        return size[::-1] if self._transform in ROTATION_TRANSFORMS else size

    def _read(
        self,
        kind: str | None,
        fit: tuple[int, int] | None,
        then: Callable[[ReadPicture | ReadAnimation | None], None],
        is_animated: bool = False,
    ) -> None:
        work = functools.partial(
            read_changed, self._asked.uri, fit, is_animated, self._picture
        )
        self._start(kind, then, work)

    def _start(
        self,
        kind: str | None,
        then: Callable[[ReadPicture | ReadAnimation | None], None],
        work: Callable[[], ReadPicture | ReadAnimation],
    ) -> None:
        """A read, or a change of one, on the readers' threads: `then` is
        given what it makes here."""

        self._read_count += 1
        read = (self._generation, kind, self._read_count)

        if kind is not None:
            self._last_reads[kind] = self._read_count

        def done(future: Future) -> None:
            try:
                self._came.emit((read, then, future))
            except RuntimeError:
                # the frame let go of meanwhile
                pass

        future = run_later(work, done)

        if kind is not None:
            self._let_go(kind)
            self._pending[kind] = future

    def _let_go(self, kind: str) -> None:
        """A read not started yet, for nothing now: not read at all."""

        if (future := self._pending.pop(kind, None)) is not None:
            future.cancel()

    def _on_came(
        self,
        came: tuple[
            _Read, Callable[[ReadPicture | ReadAnimation | None], None], Future
        ],
    ) -> None:
        (generation, kind, count), then, future = came

        if generation != self._generation or self._is_cleanup_requested:
            return

        if kind is not None and self._last_reads.get(kind) != count:
            return

        if kind is not None:
            self._pending.pop(kind, None)

        try:
            read = future.result()
        except CancelledError:
            return
        except PictureError as e:
            self._log.error(f"Cannot read {self._asked.uri}: {e}")
            then(None)
            return
        except Exception:
            # anything else the read raised (out of memory, a file gone):
            # not read, rather than a cell loading for ever
            self._log.exception(f"Cannot read {self._asked.uri}")
            then(None)
            return

        then(read)

    def set_picture(self, picture: VideoPicture) -> None:
        if picture == self._picture:
            return

        self._picture = picture
        self.video_driver.set_picture(picture)

        if self._still is not None:
            self._change_shown(self._still)

    def _change_shown(self, still: ReadPicture) -> None:
        """The still changed by the picture values as they are now, from
        what was read."""

        work = functools.partial(still.changed_by, self._picture)
        self._start("effects", self._read_again, work)

    def _show_still(self, still: ReadPicture) -> None:
        """A still read or changed. One changed by other picture values
        than they are now is done again, shown meanwhile only if nothing
        is; and a change of the one before it, on its way, is for nothing."""

        self._still = still
        self._let_go("effects")
        self._last_reads.pop("effects", None)

        is_current = still.picture == self._picture

        if is_current or not self.video_surface.has_frame():
            self.video_surface.present_picture(still)

        if not is_current:
            self._change_shown(still)

    def _loaded(self, picture: ReadPicture | ReadAnimation | None) -> None:
        if picture is None:
            self.error_emit(translate("Video Error", "Can't open this picture"), ())
            return

        is_animated = isinstance(picture, ReadAnimation)

        if is_animated:
            self.video_surface.present_picture(picture)
        else:
            self._show_still(picture)

        # Playing before the cell is told it is loaded: a pause or a seek it
        # makes as it is (held by a sync offset, decoding stopped) is kept.
        if is_animated:
            self._frame_count = len(picture.frames)
            self.video_driver.animate(
                picture,
                self._is_paused_on_load,
                self._asked.video.current_position,
            )
        else:
            self.video_driver.stand(self._is_paused_on_load)

        self.load_video_finish(
            Media(
                length=picture.length if is_animated else 0,
                video_tracks={
                    0: VideoTrack(
                        video_dimensions=picture.size,
                        fps=(
                            len(picture.frames) * 1000 / picture.length
                            if is_animated
                            else None
                        ),
                        codec=picture.format,
                        bitrate=0,
                        description=None,
                        language=None,
                    )
                },
                audio_tracks={},
                cur_video_track_id=0,
                is_still=not is_animated,
            )
        )

        self.time_changed.emit(self.video_driver.time_ms)
        self.playback_status_changed_emit(self.video_driver.is_paused)

    def adjust_view(self) -> bool:
        if super().adjust_view():
            return True

        wanted = self._sharper_size()

        if wanted is not None:
            read_w, _ = self.video_surface.read_size()
            is_blurred = wanted[0] >= read_w * _BLURRED_SHARE
            wait = _BLURRED_WAIT_MS if is_blurred else _SHARPER_WAIT_MS

            if not self._sharper_timer.isActive() or wait < (
                self._sharper_timer.remainingTime()
            ):
                self._sharper_timer.start(wait)

        return False

    def _sharper_size(self) -> tuple[int, int] | None:
        """The size to read the picture at to show it as sharp as the view
        does, None if it is read sharp enough already."""

        placement = self.view_placement()
        if placement is None:
            return None

        _, _, source_w, source_h = placement.source
        _, _, target_w, target_h = placement.target
        if source_w <= 0 or source_h <= 0:
            return None

        full_w, full_h = self.video_surface.picture_size()
        read_w, read_h = self.video_surface.read_size()

        # all of it read already
        if read_w >= full_w and read_h >= full_h:
            return None

        ratio = self.devicePixelRatioF()
        wanted_w = min(full_w * target_w / source_w * ratio, full_w)
        wanted_h = min(full_h * target_h / source_h * ratio, full_h)

        # an animation's frames, all of them, read as the load reads them
        if self._frame_count:
            wanted_w, wanted_h = animation_size(
                (full_w, full_h), (round(wanted_w), round(wanted_h)), self._frame_count
            )

        if wanted_w <= read_w * _SHARPER_SHARE and wanted_h <= read_h * _SHARPER_SHARE:
            return None

        return round(wanted_w), round(wanted_h)

    def _read_sharper(self) -> None:
        if self._is_cleanup_requested or not self.is_video_initialized:
            return

        wanted = self._sharper_size()
        if wanted is None:
            return

        self._log.debug(f"Reading again at {wanted[0]}x{wanted[1]}: {self._asked.uri}")

        self._read(
            "sharper",
            self._upright(wanted),
            then=self._read_again,
            is_animated=bool(self._frame_count),
        )

    def _read_again(self, picture: ReadPicture | ReadAnimation | None) -> None:
        # what is on show stays, if it can't be read sharper
        if isinstance(picture, ReadAnimation):
            self.video_driver.replace_frames(picture.frames)
        elif picture is not None and not self._frame_count:
            self._show_still(picture)

    def take_screenshot(self) -> None:
        """All of the picture, not as read for the cell; of an animation,
        the frame on show."""

        if self._frame_count:
            self.screenshot_taken.emit(
                self._as_shown(self.video_driver.frame_shown()),
                self.screenshot_view(),
            )
            return

        self._read(None, None, then=self._screenshot_read)

    def _screenshot_read(self, picture: ReadPicture | ReadAnimation | None) -> None:
        image = picture.image if picture is not None else None

        self.screenshot_taken.emit(self._as_shown(image), self.screenshot_view())

    def _as_shown(self, image: QImage | None) -> QImage | None:
        """Turned or flipped as the cell shows it, as a player hands its
        frames over: the screenshot's view is for the frame as it comes."""

        turn = _TURNS.get(self._transform)

        if image is None or turn is None:
            return image

        return image.transformed(turn)

    def cleanup_start(self) -> None:
        self._load_timer.stop()
        self._sharper_timer.stop()
        # whatever is still being read is for nobody now
        self._generation += 1
        for kind in tuple(self._pending):
            self._let_go(kind)

        super().cleanup_start()
