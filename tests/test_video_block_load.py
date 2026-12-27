"""What belongs to one load of a video goes with it: nothing of the video
before is left on the cell for the next one."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.chapter import Chapter
from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.site_subtitle import SiteSubtitle, SiteSubtitleKind
from gridplayer.models.stream import Stream, Streams
from gridplayer.models.video import Video
from gridplayer.params.static import OverlayShow, VideoEndAction, VideoInitialState
from gridplayer.player.managers.bookmarks import BookmarksRegistry
from gridplayer.player.managers.lists import MediaListsRegistry
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.url_resolve.static import ResolvedVideo
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_load import VideoLoad
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy

LINK = "https://site.example/watch"


class _Frame(VideoFrameDummy):
    """A player that opens nothing until told: the load stays under way."""

    def load_video(self, media_input):
        self.media_input = media_input


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings
    settings.settings = QSettings(
        str(tmp_path / "settings.ini"), QSettings.Format.IniFormat
    )
    PlaylistSettings().clear()

    yield

    settings.settings = real_settings
    PlaylistSettings().clear()


@pytest.fixture
def block(mocker):
    mocker.patch.object(VideoURLResolver, "resolve")

    context = MagicMock()
    context.overlay = OverlayRules(
        show=OverlayShow.ALWAYS, timeout_s=1, is_border=False
    )
    context.is_drag_ui = False
    context.is_overlay_suppressed = False
    context.synced_view = None
    context.lists = MediaListsRegistry()
    context.bookmarks = BookmarksRegistry()
    context.video_blocks = []
    context.commands.stream_failure.return_value = None
    context.commands.add_stream.side_effect = lambda stream: f"proxy/{stream.url}"

    parent = QWidget()
    block = VideoBlock(video_driver=_Frame, context=context, parent=parent)
    context.video_blocks.append(block)
    block.set_video(_video(LINK))

    yield block

    block.cleanup()


def _video(uri, **fields):
    return Video(uri=uri, playback_state=VideoInitialState.PAUSED, **fields)


def _resolve(block, *, is_live=False):
    """The link of the cell resolved, on a site that says all there is."""

    stream = {"url": "http://v", "protocol": "hls_proxy"}

    block.opening.take_resolved(
        ResolvedVideo(
            title="A film",
            streams=Streams({q: Stream(**stream) for q in ("480p", "720p")}),
            is_live=is_live,
            chapters=(Chapter(start_ms=0, name="Start"),),
            duration_ms=60000,
            subtitles=(
                SiteSubtitle(
                    language="en",
                    name="English",
                    kind=SiteSubtitleKind.OWN,
                    url="http://s",
                    ext="vtt",
                ),
            ),
            youtube_id="abc",
        )
    )


def test_what_the_site_said_is_the_loads(block):
    _resolve(block, is_live=True)

    assert block.is_live
    assert list(block.streams) == ["480p", "720p"]
    assert block.load.youtube_id == "abc"
    assert block.load.site_length_ms == 60000
    assert block.load.site_chapters
    assert block.subtitles.site_offers
    assert block.stream.quality_playing is not None


def test_a_file_after_a_link_has_nothing_of_the_link(block, tmp_path):
    """The next item of a list, say: the Quality menu of the link before it
    stayed on the file."""

    _resolve(block, is_live=True)
    film = tmp_path / "a.mp4"
    film.touch()

    block.navigation.switch_to(film)

    assert not block.is_live
    assert not block.streams
    assert block.stream.quality_playing is None
    assert not block.subtitles.site_offers
    assert block.opening.played_uri == film


@pytest.mark.parametrize("begin", ["load_and_play", "reload"])
def test_the_same_video_opened_again_is_asked_about_anew(block, begin):
    _resolve(block)
    last = block.load
    if begin == "load_and_play":
        block.stop_playback()

    getattr(block, begin)()

    assert block.load is not last
    assert not block.streams
    assert block.load.youtube_id is None


def test_a_live_stream_played_again_is_live_while_its_link_is_resolved(block):
    """What a live stream doesn't take is kept off it meanwhile."""

    _resolve(block, is_live=True)
    block.video_params.end_action = VideoEndAction.NEXT_FILE
    block.stop_playback()

    block.load_and_play()

    assert not block.streams
    block.ending.set_action(VideoEndAction.LOOP_FILE)
    assert block.video_params.end_action is VideoEndAction.NEXT_FILE


def test_another_put_in_stopped_has_nothing_of_the_one_before(block, tmp_path):
    """Nothing starts a load for it, to let go of what was there."""

    _resolve(block)
    film = tmp_path / "a.mp4"
    film.touch()

    block.set_video(Video(uri=film, playback_state=VideoInitialState.STOPPED))

    assert not block.streams
    assert block.load.youtube_id is None


def test_a_change_of_quality_is_within_the_load(block):
    _resolve(block)
    load, opened = block.load, block.load.stream
    other = next(q for q in ("480p", "720p") if q != opened.quality)

    block.stream.switch_quality(other)

    assert block.load is load
    assert block.load.stream is not opened
    assert block.stream.quality_playing == other
    assert block.load.youtube_id == "abc"
    assert block.load.site_chapters
    assert block.subtitles.site_offers


def test_one_that_failed_keeps_its_load(block):
    """For what its Details window says of it."""

    _resolve(block)
    load = block.load

    block.error()

    assert block.load is load


def test_each_load_has_lists_of_its_own():
    first, second = VideoLoad(), VideoLoad()

    first.subtitle_files.append(Path("a.srt"))

    assert second.subtitle_files == []
