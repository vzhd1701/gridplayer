import logging
from abc import abstractmethod

from PyQt6.QtCore import QObject, pyqtSignal

from gridplayer.params.static import SeekAim
from gridplayer.utils.qt import MILLISECONDS, QABC
from gridplayer.vlc_player.static import Media, MediaInput


class VideoDriverBase(QObject, metaclass=QABC):
    time_changed = pyqtSignal(MILLISECONDS)
    # a frame step of the player's own landed, the time where said just before:
    # see steps_own_frames
    frame_stepped = pyqtSignal()
    playback_status_changed = pyqtSignal(int)
    load_finished = pyqtSignal(Media)
    tracks_changed = pyqtSignal(Media)
    chapters_changed = pyqtSignal(tuple)
    snapshot_taken = pyqtSignal(str)
    # a PNG of the frame on show, for the receiver to move and then remove;
    # empty when VLC had none to give
    screenshot_taken = pyqtSignal(str)
    # the size and the pixels' shape, None for that where not known
    video_dimensions_changed = pyqtSignal(int, int, object)
    # VLC is putting pictures on screen as it plays, past the first it shows
    # on its own; once per load
    playback_started = pyqtSignal()

    # the error, and what VLC said went wrong with the video as it did
    error = pyqtSignal(str, tuple)
    crash = pyqtSignal(str)
    update_status = pyqtSignal(str, int)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self._log = logging.getLogger(self.__class__.__name__)

    def cleanup(self) -> None:
        """Release the player and wait until it is gone."""
        self.cleanup_start()
        self.cleanup_wait()

    def cleanup_start(self) -> None:
        """Ask the player to release itself, without waiting for it.

        Releasing a hardware video output takes a noticeable moment, and
        cleanup() blocks for it. Closing a grid one pane at a time then reads
        as a cascade of videos going dark, so callers that close several
        players at once start all of them here and only then wait; see
        VideoBlocksManager.close_all.
        """

    def cleanup_wait(self) -> None:
        """Block until the release started by cleanup_start has finished.

        Called once per cleanup_start, and safe to call again after that.
        """

    def time_changed_emit(self, new_time):
        self.time_changed.emit(new_time)

    def playback_status_changed_emit(self, status):
        self.playback_status_changed.emit(status)

    @abstractmethod
    def load_video(self, media_input: MediaInput): ...

    def load_video_done(self, media_track: Media):
        self.load_finished.emit(media_track)

    def tracks_changed_emit(self, media_track: Media):
        self.tracks_changed.emit(media_track)

    def chapters_changed_emit(self, chapters: tuple):
        self.chapters_changed.emit(chapters)

    @abstractmethod
    def snapshot(self): ...

    def snapshot_taken_emit(self, snapshot_path):
        self.snapshot_taken.emit(snapshot_path)

    @abstractmethod
    def screenshot(self): ...

    def screenshot_taken_emit(self, frame_path):
        self.screenshot_taken.emit(frame_path)

    def set_video_dimensions(self, width, height, sar):
        self.video_dimensions_changed.emit(width, height, sar)

    def playback_started_emit(self):
        self.playback_started.emit()

    @abstractmethod
    def play(self): ...

    @abstractmethod
    def set_pause(self, is_paused): ...

    @abstractmethod
    def set_time(self, seek_ms, aim=SeekAim.EXACT):
        """Go to a time, as exactly as what the seek is for needs where the driver
        has a choice: see SeekPrecision. VLC has none."""

    def steps_own_frames(self) -> bool:
        """Whether a seek for a frame step goes to the video's next frame or the one
        before by the player's own reckoning, the time given being left aside: then
        frame_stepped says once it has landed.

        Not VLC's: VLC 3 steps forwards only, and says no time with it."""

        return False

    def makes_every_seek(self) -> bool:
        """Whether the player makes every seek asked of it, one after the
        other, saying the time of where it was until it gets to each. VLC
        does: a seek for every move of a drag came to the last one 5 s
        late on a machine short of CPU. See VideoBlock.seek."""

        return True

    @abstractmethod
    def set_playback_rate(self, rate): ...

    @abstractmethod
    def audio_set_mute(self, is_muted): ...

    @abstractmethod
    def audio_set_volume(self, volume): ...

    @abstractmethod
    def set_audio_track(self, track_id): ...

    @abstractmethod
    def set_audio_device(self, device): ...

    @abstractmethod
    def add_audio_slave(self, uri): ...

    @abstractmethod
    def set_video_track(self, track_id): ...

    @abstractmethod
    def set_subtitle_track(self, track_id): ...

    @abstractmethod
    def add_subtitle_slave(self, uri): ...

    @abstractmethod
    def set_audio_channel_mode(self, mode): ...

    @abstractmethod
    def set_deinterlace(self, deinterlace, mode): ...

    @abstractmethod
    def set_picture(self, picture): ...

    @abstractmethod
    def set_transform(self, transform): ...

    @abstractmethod
    def set_audio_delay(self, delay_ms): ...

    @abstractmethod
    def set_subtitle_delay(self, delay_ms): ...

    @abstractmethod
    def set_subtitle_style(self, style): ...

    @abstractmethod
    def set_audio_effects(self, effects): ...

    def error_state(self, error, vlc_lines=()):
        self.error.emit(error, tuple(vlc_lines))

    def update_status_emit(self, status, percent):
        self.update_status.emit(status, percent)
