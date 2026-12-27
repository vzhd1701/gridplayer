"""How a video block opens its video: the link resolved, the player made, the
load sent to it, and what is set on it once it is up; and what the load found
out about the video.

Which video is in the cell, and when it is opened again, is the block's.
"""

from pathlib import Path
from typing import TYPE_CHECKING

from gridplayer.models.media import MediaInput
from gridplayer.models.video import is_http_url
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.static import VideoTransform
from gridplayer.utils.gl_window_size import repaint_now
from gridplayer.utils.libvlc_options_parser import get_vlc_options
from gridplayer.utils.pictures import is_qt_picture
from gridplayer.utils.qt import qt_connect
from gridplayer.utils.strm import is_strm_file
from gridplayer.utils.url_resolve.static import ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.video_block_guards import VideoBlockPart
from gridplayer.widgets.video_frame_base import VideoFrameBase
from gridplayer.widgets.video_frame_picture import VideoFramePicture
from gridplayer.widgets.video_overlay import OverlayBlockChild
from gridplayer.widgets.video_status import LoadStage

if TYPE_CHECKING:
    from gridplayer.widgets.video_block import VideoBlock


class OpeningControl(VideoBlockPart):
    def __init__(self, block: "VideoBlock") -> None:
        super().__init__(block)

        # how long the site a URL resolved on says the video is, to know its
        # chapters and SponsorBlock's segments by; and the ID SponsorBlock
        # knows a YouTube video by
        self._site_length_ms = 0
        self._youtube_id: str | None = None

        # what is played: the link in a .strm file the cell is on, read
        # each time it loads; else the file or link itself. None until
        # the load knows
        self._played_uri: Path | str | None = None

        # the picture the video was opened with: one changed while it loads
        # is sent once it's up (finish)
        self._picture_opened_with: VideoPicture | None = None
        self._transform_opened_with: VideoTransform | None = None

        self.url_resolver = self._make_resolver()

    def forget_played(self) -> None:
        """Another video in the cell: what is played is known once it loads."""

        self._played_uri = None

    @property
    def played_uri(self) -> Path | str:
        """The file or link played: for a .strm file, the link in it, once
        read for the load."""

        if self._played_uri is not None:
            return self._played_uri

        return self._block.video_params.uri

    @property
    def is_playing_file(self) -> bool:
        """Whether what is played is a file, not a link: one a .strm file
        links to is a link, and one not read yet may be: a share out of
        reach is tried again, as a link down is."""

        if self._played_uri is None and is_strm_file(self._block.video_params.uri):
            return False

        return isinstance(self.played_uri, Path)

    @property
    def is_resolved_first(self) -> bool:
        """Whether a load begins with resolving: a link, and a .strm file
        read for the link in it."""

        uri = self._block.video_params.uri

        return is_http_url(uri) or is_strm_file(uri)

    @property
    def youtube_id(self) -> str | None:
        """The YouTube video this URL turned out to be, once resolved."""

        return self._youtube_id

    @property
    def site_length_ms(self) -> int:
        """How long the site this URL resolved on says the video is, 0 for
        one it did not say of, or a file."""

        return self._site_length_ms

    def start(self) -> None:
        block = self._block

        # what went wrong before is behind it, but while it is tried again
        if block.recovery.retries == 0:
            block.status.last_error = None

        block.recovery.stop_skip_note()

        # named from the start, on the overlay shown while it loads: a link
        # by its file name until its page gives it a title
        block.ensure_title()

        # a list still being read for it: nothing to load until it is
        if block.ctx.lists.is_waiting(block.video_params.id):
            block.present_waiting()
            return

        # saved with the playlist as it waited: read again
        if block.video_params.read_as_list:
            block.ctx.commands.read_for_cell(block.video_params)
            block.present_waiting()
            return

        block.navigation.is_waiting_for_list_read = False

        if block.navigation.is_list_file_gone:
            block.navigation.go_on_from_gone_file()
            return

        block.sync_cell_background()
        self.ensure_driver()

        # the list read for it, if it was, then the link, then the video
        was_listed = block.status.load_stage is LoadStage.LIST
        block.status.load_steps = (
            *((LoadStage.LIST,) if was_listed else ()),
            *((LoadStage.LINK,) if self.is_resolved_first else ()),
            LoadStage.VIDEO,
        )

        # the video may not be the one that was here: a URL is resolved
        # again, and a link in a .strm read anew each time, for the one the
        # library put in it last
        self._site_length_ms = 0
        self._youtube_id = None
        self._played_uri = None

        block.tell_load_started()

        if self.is_resolved_first:
            block.status.show_resolving_link()
            self.url_resolver.resolve(str(block.video_params.uri), block.item_headers)
        else:
            self._open(block.video_params.uri)

    def _link_read(self, link: Path | str) -> None:
        """The link in the .strm file the cell is on: resolved on, or, for
        a file or a stream played as it is, opened."""

        self._played_uri = link

        if not is_http_url(link):
            self._block.status.load_steps = tuple(
                stage
                for stage in self._block.status.load_steps
                if stage is not LoadStage.LINK
            )
            self._open(link)

    def _open(self, uri: Path | str) -> None:
        block = self._block

        block.status.show_opening()
        self.send(
            MediaInput(
                uri=str(uri),
                is_live=False,
                is_audio_only=False,
                size=block.size_tuple,
                video=block.video_params,
                selected_audio_slave=block.audio.selected_slave_uri,
                selected_subtitle_slaves=block.subtitles.selected_slave_uris,
                list_aspect_ratio=block.list_aspect_ratio,
                list_crop_ratio=block.list_crop_ratio,
                fill_limit=block.view.fill_limit,
            )
        )

    def send(self, media_input: MediaInput) -> None:
        """The video opened by the player, a file or a stream, with the
        picture and transform it has now: one changed while it loads is sent
        once it's up (finish)."""

        self._picture_opened_with = media_input.video.picture
        self._transform_opened_with = media_input.video.transform
        self._block.load_video.emit(media_input)

    def take_resolved(self, video: ResolvedVideo) -> None:
        block = self._block

        # a .strm by the file's name, as a library of them names it: a
        # cloud drive's link may be named anyhow
        if not is_strm_file(block.video_params.uri):
            block.take_site_title(video.title)

        block.streams = video.streams
        block.is_live = video.is_live

        # kept, like the streams, through a switch of quality or of dub
        block.chapters.set_site_chapters(video.chapters)
        block.subtitles.set_site_offers(video.subtitles)
        self._site_length_ms = video.duration_ms

        self._youtube_id = video.youtube_id
        block.tell_link_read()

        block.navigation.learn_item_details(video.details)

        block.stream.load_quality(block.video_params.stream_quality)

    def finish(self) -> None:
        block = self._block

        # the video is playing, so whatever went wrong before is behind us
        block.status.last_error = None

        # loaded again, from where it was: still held there where it was
        # held, paused, for the others' time to let it go
        block.sync.reloaded()
        block.sync.show_offset()
        block.sync_mark_state()

        # final verdict belongs to VLC
        block.is_live = block.video_driver.is_live
        block.overlay.set_is_live(block.is_live)

        block.ensure_title()

        block.color = block.video_params.color.as_hex()

        block.has_item_played = True

        # before its rate is set, from when BufferingControl watches it
        block.tell_loaded()

        block.audio.set_channel_mode(block.video_params.audio_channel_mode)
        block.audio.set_delay(block.video_params.audio_delay_ms, is_silent=True)
        # set as it loaded (pasted, undone): the player took what it had
        block.audio.send_effects()

        block.audio.set_volume(block.video_params.volume)
        block.audio.set_muted(block.video_params.is_muted)

        block.loop.set_start_time(block.video_params.loop_start)
        block.loop.set_end_time(block.video_params.loop_end)
        block.set_rate(block.video_params.rate, is_silent=True)

        # for a live stream only: gone on from one, or over, it isn't any more
        block.stream.stop_auto_reload()
        block.stream.set_reload_timer(block.video_params.auto_reload_timer_min)

        block.video_params.video_track_id = block.video_driver.cur_video_track_id

        self._send_picture_changed_while_opening()

        block.follow_tray()

        block.is_audio_present_change.emit(bool(block.audio.tracks))

        # once the sound is as set; it may stop to warn of the file
        block.audio.adopt_if_silent()

        # over the video until there is a picture of it to show instead
        block.status.is_kept_for_picture = block.video_driver.is_picture_pending
        if not block.status.is_kept_for_picture:
            block.video_status.hide()

        block.view.follow_synced()

        block.video_driver.show()
        block.is_stopped_change.emit(block.is_stopped)
        block.time_change.emit(block.time, block.video_driver.length)

        notice = block.navigation.take_notice()

        # what is said on it is seen
        if notice is not None:
            block.show_overlay()
            block.info_change.emit(notice)
        else:
            block.offer_overlay()

        block.video_driver.adjust_view()

    def _send_picture_changed_while_opening(self) -> None:
        """The player has the picture and the transform the video was opened
        with."""

        block = self._block

        if not block.video_tracks:
            return

        picture = block.video_params.picture
        if picture != self._picture_opened_with:
            block.video_driver.set_picture(picture)

        transform = block.video_params.transform
        if transform != self._transform_opened_with:
            block.send_transform(transform)

    def picture_shown(self) -> None:
        """Take the loading status off the video, now there is a picture.

        On Windows the status is a native window over the frame's, as made
        (seen in the window tree), so it keeps VLC's windows and their black
        out of sight until then. Unless it has been given something else to
        show since.

        The overlay is held back until then too: shown on the load, it sat
        over a loading status still counting, for up to as long as the
        picture takes (see FIRST_PICTURE_TIMEOUT_MS), a stream's longest.
        """

        block = self._block

        if not block.status.is_kept_for_picture:
            return

        block.status.is_kept_for_picture = False

        block.video_status.hide()
        block.offer_overlay()

    def hold_shown_picture(self) -> None:
        """Another video in the cell's place: what it shows stays up for a
        moment as the new one loads, see VideoStatus.hold_picture.

        Not over a status already up: loading, the picture held is still the
        one before, or failed. A player drawing into a window of its own has
        no picture to take: black is held, as around its picture."""

        block = self._block

        if not block.isVisible() or not block.video_status.isHidden():
            return

        driver = block.video_driver if block.has_driver else None
        picture = None

        if driver is not None and not driver.is_native_surface and driver.isVisible():
            picture = driver.grab()

        block.video_status.hold_picture(picture)

    def _is_picture_wanted(self) -> bool:
        """Whether what is to be opened is shown by Qt, not by the player: a
        picture of a kind Qt reads (see utils/pictures.py)."""

        return self._block.has_video and is_qt_picture(self._block.video_params.uri)

    def ensure_driver(self) -> VideoFrameBase:
        block = self._block

        # a picture's frame is not a video's, nor the other way round
        if block.has_driver and (block.is_picture != self._is_picture_wanted()):
            block.release_player()

        if block.has_driver:
            return block.video_driver

        block.video_driver = self._make_driver()
        overlay_index = block.layout_main.indexOf(block.overlay)
        if overlay_index < 0:
            block.layout_main.addWidget(block.video_driver)
        else:
            block.layout_main.insertWidget(overlay_index, block.video_driver)

        # the frame's native window is made after the overlay's, and a child
        # overlay only shows over the video stacked above it
        if isinstance(block.overlay, OverlayBlockChild):
            block.overlay.raise_()

        self.hide_driver()
        return block.video_driver

    def _make_driver(self) -> VideoFrameBase:
        block = self._block

        vlc_options = get_vlc_options(block.video_params)
        block.log.debug(f"vlc_options: {vlc_options}")

        frame_class = (
            VideoFramePicture if self._is_picture_wanted() else block.video_driver_cls
        )
        video_driver = frame_class(vlc_options=vlc_options, parent=block)

        qt_connect(
            (video_driver.video_ready, self.finish),
            (video_driver.picture_shown, self.picture_shown),
            (video_driver.view_followed, block.view.take_followed),
            (video_driver.picture_shape_changed, block.take_picture_shape),
            (video_driver.tracks_changed, block.audio.tracks_changed),
            (video_driver.tracks_changed, block.subtitles.tracks_changed),
            (video_driver.chapters_changed, block.chapters.update),
            (video_driver.time_changed, block.time_changed),
            (video_driver.frame_stepped, block.seek.frame_stepped),
            (video_driver.playback_status_changed, block.playback_status_changed),
            (video_driver.error, block.video_driver_error),
            (video_driver.crash, block.crash),
            (video_driver.update_status, block.status.on_driver_status),
            # Left connected when the driver is let go: a frame asked for
            # before a reload is still the one that was wanted, and a PNG
            # nobody receives would be left behind in the temp folder.
            (video_driver.screenshot_taken, block.screenshot.taken),
            (block.load_video, video_driver.load_video),
        )

        return video_driver

    def hide_driver(self) -> None:
        if not self._block.has_driver:
            return

        if self._block.video_driver.is_shown_while_loading:
            return

        self._block.video_driver.hide()

    def release_driver(self) -> None:
        block = self._block

        if not block.has_driver:
            return

        block.status.is_kept_for_picture = False

        block.load_video.disconnect()
        block.video_driver.video_ready.disconnect()
        block.video_driver.picture_shown.disconnect()
        block.video_driver.view_followed.disconnect()
        block.video_driver.picture_shape_changed.disconnect()
        block.video_driver.time_changed.disconnect()
        block.video_driver.frame_stepped.disconnect()
        block.video_driver.playback_status_changed.disconnect()
        block.video_driver.error.disconnect()
        block.video_driver.crash.disconnect()
        block.video_driver.update_status.disconnect()

        old_driver = block.video_driver
        block.video_driver = None
        block.layout_main.removeWidget(old_driver)
        old_driver.hide()

        # painted without it before its player is waited on: a hardware
        # video's window, gone, shows what was painted under it before its
        # picture came, the loading status, until the cell is painted again
        if block.isVisible():
            repaint_now(block)

        old_driver.cleanup()
        old_driver.deleteLater()

    def _make_resolver(self) -> VideoURLResolver:
        block = self._block

        url_resolver = VideoURLResolver(parent=block)
        url_resolver.error.connect(block.network_error)
        url_resolver.link_read.connect(self._link_read)
        url_resolver.unplayable.connect(block.error)
        url_resolver.url_resolved.connect(self.take_resolved)
        url_resolver.list_resolved.connect(block.navigation.link_was_a_list)
        url_resolver.resolving.connect(block.status.on_resolving)
        url_resolver.reading.connect(block.status.on_link_list_reading)
        url_resolver.failed.connect(block.status.resolve_failed)

        return url_resolver

    def reset_resolver(self) -> None:
        self.url_resolver.error.disconnect()
        self.url_resolver.url_resolved.disconnect()
        self.url_resolver.list_resolved.disconnect()
        self.url_resolver.link_read.disconnect()
        self.url_resolver.unplayable.disconnect()

        self.url_resolver.cleanup()

        self.url_resolver = self._make_resolver()
