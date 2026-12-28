import re
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QSettings, Qt
from PyQt6.QtGui import QColor, QImage, QImageIOHandler, QImageWriter
from PyQt6.QtWidgets import QApplication, QWidget

from gridplayer.models.media import MediaInput
from gridplayer.models.overlay_rules import OverlayRules
from gridplayer.models.video import Video
from gridplayer.models.video_picture import VideoPicture
from gridplayer.params.extensions import is_picture_vlc_cant_show
from gridplayer.params.static import (
    OverlayShow,
    PictureScaling,
    VideoEndAction,
    VideoTransform,
)
from gridplayer.player.managers.bookmarks import BookmarksRegistry
from gridplayer.player.managers.lists import MediaListsRegistry
from gridplayer.settings import Settings
from gridplayer.utils.errors.video_errors import unshown_picture_error
from gridplayer.utils.media_lists.files import _filter_uris
from gridplayer.utils.time_txt import is_short_video, tenths_time_txt
from gridplayer.utils.url_resolve.url_resolve import VideoURLResolver
from gridplayer.utils.video.pictures import (
    PictureError,
    ReadPicture,
    is_picture_name,
    is_qt_picture,
    read_picture,
    read_size,
)
from gridplayer.vlc_player.player_base import VlcPlayerBase
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_ending import EndingControl
from gridplayer.widgets.video_block_still import still_txt
from gridplayer.widgets.video_frame_dummy import VideoFrameDummy
from gridplayer.widgets.video_frame_picture import VideoFramePicture
from gridplayer.widgets.video_overlay import OverlayMode


def _wait_until(condition, timeout_s=5.0):
    deadline = time.monotonic() + timeout_s
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("timed out")
        QApplication.processEvents()
        time.sleep(0.005)


def _picture(path: Path, width, height, color=Qt.GlobalColor.red, turn=None):
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(color)
    # a mark top left, to see which way up it came
    for x in range(width // 4):
        for y in range(height // 4):
            image.setPixelColor(x, y, QColor("white"))

    writer = QImageWriter(str(path))
    if turn is not None:
        writer.setTransformation(turn)
    assert writer.write(image), writer.errorString()

    return path


# read_size


def test_a_small_picture_is_read_whole():
    assert read_size((640, 360), (1920, 1080), 256) == (640, 360)


def test_a_big_picture_is_read_to_cover_for_fill():
    assert read_size((8000, 6000), (1920, 1080), 256) == (1920, 1440)


def test_a_picture_is_read_whole_for_no_fit():
    assert read_size((4000, 3000), None, 256) == (4000, 3000)


def test_a_picture_too_big_for_qt_is_read_as_big_as_it_lets():
    width, height = read_size((24000, 3000), None, 256)

    assert width * height * 4 <= 256 * 2**20
    assert width / height == pytest.approx(8, rel=0.01)


def test_no_allocation_limit_reads_whole():
    assert read_size((24000, 3000), None, 0) == (24000, 3000)


# what is a picture


@pytest.mark.parametrize("name", ["a.jpg", "a.JPEG", "b.png", "c.webp", "d.heic"])
def test_pictures_by_name(name):
    assert is_picture_name(name)


@pytest.mark.parametrize("name", ["a.mp4", "jpg", "a.jpg.txt"])
def test_not_pictures_by_name(name):
    assert not is_picture_name(name)


def test_qt_reads_jpeg_and_png():
    assert is_qt_picture(Path("a.jpg"))
    assert is_qt_picture(Path("a.PNG"))


def test_qt_is_not_given_apng_or_links():
    # Qt shows an APNG's first picture only: left to the player
    assert not is_qt_picture(Path("a.apng"))
    assert not is_qt_picture("https://example.com/a.jpg")
    assert not is_qt_picture(Path("a.mp4"))


def test_a_picture_dropped_is_taken(tmp_path):
    path = _picture(tmp_path / "a.jpg", 16, 16)

    assert _filter_uris([str(path)]) == [str(path)]


# read_picture


def test_read_picture_scaled(tmp_path):
    path = _picture(tmp_path / "a.jpg", 800, 400)

    picture = read_picture(str(path), (200, 100))

    assert picture.size == (800, 400)
    assert (picture.image.width(), picture.image.height()) == (200, 100)
    assert picture.format == "jpeg"
    assert picture.image.format() == QImage.Format.Format_RGB32


def test_read_picture_turns_it_upright(tmp_path):
    path = _picture(
        tmp_path / "a.jpg",
        400,
        200,
        turn=QImageIOHandler.Transformation.TransformationRotate90,
    )

    picture = read_picture(str(path), (50, 50))

    # stored 400x200, shown turned
    assert picture.size == (200, 400)
    assert (picture.image.width(), picture.image.height()) == (50, 100)
    # the mark top left of the stored picture is top right turned clockwise
    assert picture.image.pixelColor(45, 3).lightness() > 200
    assert picture.image.pixelColor(3, 3).lightness() < 200


def test_what_is_see_through_is_shown_over_black(tmp_path):
    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor(0, 255, 0, 0))
    image.setPixelColor(0, 0, QColor(255, 255, 255, 128))
    path = tmp_path / "a.png"
    assert image.save(str(path))

    shown = read_picture(str(path)).image

    assert shown.pixelColor(3, 3) == QColor(0, 0, 0)
    assert shown.pixelColor(0, 0).red() == pytest.approx(128, abs=2)


def test_a_broken_picture_is_an_error(tmp_path):
    path = tmp_path / "a.jpg"
    path.write_bytes(b"not a picture")

    with pytest.raises(PictureError):
        read_picture(str(path))


# in a cell


@pytest.fixture
def cell(mocker, tmp_path):
    mocker.patch.object(VideoURLResolver, "resolve")

    settings = Settings()
    real_settings = settings.settings
    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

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

    window = QWidget()
    window.resize(640, 360)
    block = VideoBlock(video_driver=VideoFrameDummy, context=context, parent=window)
    block.resize(640, 360)
    window.show()
    block.show()

    yield block

    try:
        # a screenshot still being saved says so on the cell once it is
        _wait_until(lambda: not block.screenshot._jobs)
    finally:
        if not block._is_closing:
            block.close_silently()
        VideoBlock.cleanup(block)
        window.deleteLater()

        settings.settings = real_settings


def test_a_picture_is_shown_by_qt(cell, tmp_path):
    path = _picture(tmp_path / "a.jpg", 1280, 720)

    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell.is_video_initialized)

    assert cell.is_picture
    assert cell.video_driver.length == 0
    assert not cell.video_driver.is_live
    assert cell.video_driver.video_tracks[0].video_dimensions == (1280, 720)
    # read for the cell, not whole
    assert cell.video_driver.video_surface.read_size()[0] <= 640
    assert cell.video_driver.video_surface.picture_size() == (1280, 720)


def test_a_picture_then_a_video_takes_the_player_back(cell, tmp_path):
    picture = _picture(tmp_path / "a.png", 64, 64)
    video = tmp_path / "b.mp4"
    video.touch()

    cell.set_video(Video(uri=picture))
    _wait_until(lambda: cell.is_video_initialized)

    cell.set_video(Video(uri=video))

    assert isinstance(cell.video_driver, VideoFrameDummy)
    assert not cell.is_picture


def test_a_picture_takes_every_picture_effect(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell.is_video_initialized)

    assert cell.picture.unavailable() == frozenset()


def _middle(image: QImage) -> tuple[int, int, int]:
    colour = image.pixelColor(image.width() // 2, image.height() // 2)
    return colour.red(), colour.green(), colour.blue()


def _shown_middle(cell) -> tuple[int, int, int]:
    return _middle(cell.video_driver.video_surface.frame_image())


def _is_grey(rgb) -> bool:
    return max(rgb) - min(rgb) <= 2


def test_a_picture_opens_with_its_effects(cell, tmp_path):
    path = _picture(tmp_path / "a.png", 64, 64)
    cell.set_video(Video(uri=path, picture=VideoPicture(invert=True)))
    _wait_until(lambda: cell.is_video_initialized)

    # red inverted
    assert _shown_middle(cell) == (0, 255, 255)


def test_a_picture_changed_and_put_back(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell.is_video_initialized)

    cell.set_picture(VideoPicture(grayscale=True))
    _wait_until(lambda: _is_grey(_shown_middle(cell)))
    # red's light
    assert abs(_shown_middle(cell)[0] - round(0.2126 * 255)) <= 2

    # from the picture as read, not from the grey
    cell.set_picture(VideoPicture())
    _wait_until(lambda: _shown_middle(cell) == (255, 0, 0))


def test_a_read_made_before_a_change_is_changed_again(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell.is_video_initialized)
    frame = cell.video_driver

    # a sharper read on its way as the values change
    frame._read("sharper", (64, 64), then=frame._read_again)
    cell.set_picture(VideoPicture(invert=True))

    _wait_until(lambda: not frame._pending)
    _wait_until(lambda: _shown_middle(cell) == (0, 255, 255))


def test_a_sharper_read_shown_drops_a_change_of_the_one_before(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell.is_video_initialized)
    frame = cell.video_driver

    cell.set_picture(VideoPicture(invert=True))
    assert "effects" in frame._pending
    sharper = ReadPicture(
        image=QImage(96, 96, QImage.Format.Format_RGB32),
        size=(64, 64),
        format="png",
        picture=VideoPicture(invert=True),
    )

    frame._read_again(sharper)

    assert "effects" not in frame._last_reads
    for _ in range(20):
        QApplication.processEvents()
        time.sleep(0.005)
    assert frame.video_surface.read_size() == (96, 96)


def test_an_animation_read_sharper_keeps_its_values(cell, tmp_path):
    # its first frame kept a minute: a slow machine would see the second
    path = _gif(tmp_path / "a.gif", count=2, size=(960, 540), delay_cs=6000)
    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell.is_video_initialized)
    frame = cell.video_driver
    driver = frame.video_driver
    assert frame.video_surface.read_size() == (640, 360)

    frame._read("sharper", (960, 540), then=frame._read_again, is_animated=True)
    cell.set_picture(VideoPicture(invert=True))

    _wait_until(lambda: frame.video_surface.read_size() == (960, 540))
    assert _middle(driver.frame_shown()) == (0, 255, 255)


def test_an_animation_changed_shows_it_at_once_unread(mocker, cell, tmp_path):
    _animated(cell, tmp_path)
    driver = cell.video_driver.video_driver
    assert _middle(driver.frame_shown()) == (255, 0, 0)
    read = mocker.patch("gridplayer.widgets.video_frame_picture.run_later")

    cell.set_picture(VideoPicture(invert=True))

    assert _middle(driver.frame_shown()) == (0, 255, 255)
    assert _middle(cell.video_driver.video_surface.frame_image()) == (0, 255, 255)
    read.assert_not_called()
    # only the frame on show changed so far
    assert len(driver._changed) == 1

    cell.set_picture(VideoPicture())
    assert _middle(driver.frame_shown()) == (255, 0, 0)


def test_an_animation_opens_with_its_effects_its_grain_moving(cell, tmp_path):
    _animated(cell, tmp_path, picture=VideoPicture(grain=True, grain_amount=100))
    driver = cell.video_driver.video_driver

    # frames 0 and 4 are both red, their grain not the same
    assert driver._frame(0) != driver._frame(4)
    assert driver._frame(0) != driver._frames[0]


def test_a_picture_screenshot_has_its_effects(cell, tmp_path):
    Settings().set("screenshots/dir", str(tmp_path / "shots"))
    path = _picture(tmp_path / "a.jpg", 1600, 900)
    cell.set_video(Video(uri=path, picture=VideoPicture(invert=True)))
    _wait_until(lambda: cell.is_video_initialized)

    taken = []
    frame = cell.video_driver
    frame.screenshot_taken.connect(lambda image, view: taken.append(image))

    frame.take_screenshot()
    _wait_until(lambda: taken)

    red, green, blue = _middle(taken[0])
    assert red < 10
    assert min(green, blue) > 245


def test_a_picture_qt_cant_read_is_an_error(cell, tmp_path):
    path = tmp_path / "a.jpg"
    path.write_bytes(b"not a picture")

    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell._is_error)

    assert cell.status.last_error.code == "Qt"


def test_a_read_that_fails_otherwise_is_an_error_too(mocker, cell, tmp_path):
    mocker.patch(
        "gridplayer.widgets.video_frame_picture.read_changed",
        side_effect=MemoryError("too big"),
    )

    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell._is_error)

    assert not cell.is_video_initialized


def test_a_picture_zoomed_in_is_read_again_sharper(cell, tmp_path):
    path = _picture(tmp_path / "a.jpg", 2560, 1440)

    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell.is_video_initialized)
    frame = cell.video_driver
    read_w = frame.video_surface.read_size()[0]

    frame.set_scale(3)
    _wait_until(lambda: frame.video_surface.read_size()[0] > read_w * 2)


def test_a_picture_screenshot_is_all_of_it(cell, tmp_path):
    # the cell saves it as well: not into the app's data folder
    Settings().set("screenshots/dir", str(tmp_path / "shots"))
    path = _picture(tmp_path / "a.jpg", 1600, 900)
    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell.is_video_initialized)

    taken = []
    frame = cell.video_driver
    frame.screenshot_taken.connect(lambda image, view: taken.append((image, view)))

    frame.take_screenshot()
    _wait_until(lambda: taken)

    image, view = taken[0]
    assert isinstance(image, QImage)
    assert (image.width(), image.height()) == (1600, 900)
    assert view.frame_size == (1600, 900)


def test_a_turned_picture_screenshot_is_turned(cell, tmp_path):
    Settings().set("screenshots/dir", str(tmp_path / "shots"))
    path = _picture(tmp_path / "a.jpg", 1600, 900)
    cell.set_video(Video(uri=path, transform=VideoTransform.ROTATE_90))
    _wait_until(lambda: cell.is_video_initialized)

    taken = []
    frame = cell.video_driver
    frame.screenshot_taken.connect(lambda image, view: taken.append((image, view)))

    frame.take_screenshot()
    _wait_until(lambda: taken)

    image, view = taken[0]
    assert (image.width(), image.height()) == (900, 1600)
    assert view.frame_size == (900, 1600)
    # the mark top left of the stored picture is top right turned clockwise
    assert image.pixelColor(880, 20).lightness() > 200
    assert image.pixelColor(20, 20).lightness() < 200


def test_a_frame_let_go_of_drops_its_reads(cell, tmp_path):
    path = _picture(tmp_path / "a.jpg", 64, 64)
    cell.set_video(Video(uri=path))
    frame = cell.video_driver
    assert isinstance(frame, VideoFramePicture)

    frame.cleanup_start()
    # nothing comes of the read on its way
    for _ in range(20):
        QApplication.processEvents()
        time.sleep(0.005)

    assert frame.media is None


# its time on show


def _still(cell, tmp_path, **params):
    path = _picture(tmp_path / "a.png", 64, 64)
    cell.set_video(Video(uri=path, **params))
    _wait_until(lambda: cell.is_video_initialized)
    return cell


def test_a_still_is_a_still(cell, tmp_path):
    _still(cell, tmp_path)

    assert cell.is_still
    assert cell.video_driver.media.is_still


def test_a_still_moves_on_after_its_time(mocker, cell, tmp_path):
    end = mocker.patch.object(EndingControl, "reach")

    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=1)

    assert cell.overlay._still_txt == still_txt(VideoEndAction.NEXT_FILE, 1000)
    _wait_until(lambda: end.called, timeout_s=3)


def test_a_still_shown_for_good_stays(mocker, cell, tmp_path):
    end = mocker.patch.object(EndingControl, "reach")

    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=0)

    assert cell.still.left_ms is None
    # nothing to count, nor the time a video would have
    assert cell.overlay._still_txt == ""
    assert not end.called


def test_a_looped_still_moves_on_after_its_time(mocker, cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.LOOP_FILE, picture_time_sec=1)
    step = mocker.patch.object(cell.navigation, "next")

    assert cell.overlay._still_txt == still_txt(VideoEndAction.LOOP_FILE, 1000)
    _wait_until(lambda: step.called, timeout_s=3)
    step.assert_called_once_with(is_end=True)


def test_a_still_that_stays_has_no_play_pause(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=0)

    assert not cell.is_pausable
    assert not cell.overlay._wanted[cell.overlay.play_pause_button]

    cell.play_pause()
    assert not cell.video_params.is_paused

    cell.still.set_time(5)
    assert cell.is_pausable
    assert cell.overlay._wanted[cell.overlay.play_pause_button]


def test_a_cell_that_failed_still_takes_play_pause(mocker, cell, tmp_path):
    path = tmp_path / "a.jpg"
    path.write_bytes(b"not a picture")
    cell.set_video(Video(uri=path))
    _wait_until(lambda: cell._is_error)
    set_pause = mocker.patch.object(cell, "set_pause")
    followed = []
    cell.sync_pause.connect(followed.append)

    cell.play_pause()

    set_pause.assert_called_once()
    assert len(followed) == 1


def test_a_paused_still_set_to_stay_can_be_played_again(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=5)
    cell.set_pause(True)

    cell.still.set_time(0)
    assert cell.is_pausable
    assert cell.overlay._wanted[cell.overlay.play_pause_button]

    cell.play_pause()
    assert not cell.video_params.is_paused
    # playing, it stays for good: nothing to pause
    assert not cell.is_pausable
    assert not cell.overlay._wanted[cell.overlay.play_pause_button]


def test_a_picture_drawn_pixelated(cell, tmp_path):
    _still(cell, tmp_path, picture_scaling=PictureScaling.PIXELATED)
    surface = cell.video_driver.video_surface

    assert not surface.is_smooth

    cell.view.set_picture_scaling(PictureScaling.SMOOTH)
    assert surface.is_smooth
    assert cell.video_params.picture_scaling is PictureScaling.SMOOTH


def test_a_paused_still_waits(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=5)

    cell.set_pause(True)
    _wait_until(lambda: cell.video_params.is_paused)
    left = cell.still.left_ms
    time.sleep(0.2)

    assert cell.still.left_ms == left
    assert cell.overlay._still_txt == still_txt(VideoEndAction.NEXT_FILE, left)


def test_a_still_paused_at_its_end_counts_again_once_played(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.PAUSE, picture_time_sec=1)

    _wait_until(lambda: cell.video_params.is_paused, timeout_s=3)
    assert cell.still.left_ms is None

    cell.set_pause(False)
    _wait_until(lambda: not cell.video_params.is_paused)

    assert cell.still.left_ms > 0


def test_a_new_time_counts_from_its_start(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=5)

    cell.still.set_time(30)

    assert cell.video_params.picture_time_sec == 30
    assert cell.still.left_ms > 5000
    assert cell.still.is_time_other() is False


def test_another_end_action_counts_or_stops_counting(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.CLOSE, picture_time_sec=0)
    assert cell.still.left_ms is None

    cell.still.set_time(5)
    assert cell.still.left_ms > 0
    assert cell.overlay._still_txt == still_txt(VideoEndAction.CLOSE, 5000)

    cell.ending.set_action(VideoEndAction.PAUSE)
    assert cell.overlay._still_txt.startswith("Pause in")


def test_a_still_is_not_seeked_in(mocker, cell, tmp_path):
    end = mocker.patch.object(EndingControl, "reach")
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=5)

    # past the end of a video moves on; a still has none
    cell.seek.by(10_000)

    assert not end.called


def test_a_video_after_a_still_shows_its_time(cell, tmp_path):
    _still(cell, tmp_path, end_action=VideoEndAction.NEXT_FILE, picture_time_sec=5)
    video = tmp_path / "b.mp4"
    video.touch()

    cell.set_video(Video(uri=video))

    assert cell.overlay._still_txt is None
    assert cell.still.left_ms is None


@pytest.mark.parametrize(
    ("end_action", "word"),
    [
        (VideoEndAction.NEXT_FILE, "Next"),
        (VideoEndAction.SHUFFLE_FILE, "Next"),
        (VideoEndAction.PAUSE, "Pause"),
        (VideoEndAction.STOP, "Stop"),
        (VideoEndAction.CLOSE, "Close"),
    ],
)
def test_still_txt(end_action, word):
    assert still_txt(end_action, 3400) == f"{word} in 4 s"
    # never "in 0 s"
    assert still_txt(end_action, 0) == f"{word} in 1 s"


# a picture MPV opens, where Qt can't


def _media(audio=False):
    from gridplayer.models.media import AudioTrack, Media, VideoTrack

    video = VideoTrack(
        video_dimensions=(64, 64),
        fps=None,
        codec="mjpeg",
        bitrate=0,
        description=None,
        language=None,
    )
    sound = AudioTrack(
        channels=2, rate=48000, bitrate=0, language=None, description=None, codec=""
    )

    return Media(
        length=-1, video_tracks={1: video}, audio_tracks={1: sound} if audio else {}
    )


def test_mpv_takes_a_picture_it_marks_for_a_still():
    from gridplayer.mpv_player.player import _is_still

    tracks = [{"type": "video", "id": 1, "image": True}]

    assert _is_still(tracks, _media(), "C:/pictures/a.avif", 0)


def test_mpv_takes_a_picture_file_with_no_length_for_a_still():
    from gridplayer.mpv_player.player import _is_still

    tracks = [{"type": "video", "id": 1}]

    assert _is_still(tracks, _media(), "C:/a.heic", None)
    assert not _is_still(tracks, _media(), "C:/a.ts", None)


def test_mpv_takes_a_song_with_its_cover_for_no_still():
    from gridplayer.mpv_player.player import _is_still

    tracks = [{"type": "video", "id": 1, "image": True, "albumart": True}]

    assert not _is_still(tracks, _media(audio=True), "C:/a.mp3", 10.0)


# on a list


def test_a_picture_on_a_list_is_its_own_thumbnail(tmp_path):
    from PyQt6.QtCore import QSize

    from gridplayer.utils.video.thumbnails import ThumbnailLoader, local_thumbnail

    path = Path(_picture(tmp_path / "a.jpg", 1600, 900))
    url = local_thumbnail(path)
    assert local_thumbnail(tmp_path / "b.mp4") is None

    loader = ThumbnailLoader(fetch=lambda _url: b"", size=QSize(160, 90))
    loader.fetch(url)
    _wait_until(lambda: not loader.is_to_fetch(url) and url not in loader._asked)

    picture = loader.picture(url)
    assert (picture.width(), picture.height()) == (160, 90)
    loader.stop()


def test_a_picture_has_no_length_to_look_up(tmp_path):
    from gridplayer.models.media_list import ListItem
    from gridplayer.utils.media_lists.item_info import plan

    items = [ListItem(uri=tmp_path / "a.jpg"), ListItem(uri=tmp_path / "b.mp4")]

    planned = plan(items, is_missing_only=True)

    assert [item.uri.name for item in planned.files] == ["b.mp4"]


# animated


def _gif(path: Path, count=20, delay_cs=10, size=(320, 180)) -> Path:
    """An animated GIF of `count` frames, each one colour of four: written by
    hand, Qt reads GIF but writes none. Its pixels are coded one by one, the
    code table started over before it would grow (an uncompressed GIF)."""

    width, height = size
    colours = bytes((255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255))

    def coded(index: int) -> bytes:
        codes = []
        for pixel in range(width * height):
            if pixel % 2 == 0:
                codes.append(4)  # clear
            codes.append(index)
        codes.append(5)  # end

        bits, count_bits, out = 0, 0, bytearray()
        for code in codes:
            width_bits = 3
            bits |= code << count_bits
            count_bits += width_bits
            while count_bits >= 8:
                out.append(bits & 0xFF)
                bits >>= 8
                count_bits -= 8
        if count_bits:
            out.append(bits & 0xFF)

        blocks = bytearray()
        for start in range(0, len(out), 255):
            chunk = out[start : start + 255]
            blocks += bytes((len(chunk),)) + chunk
        return bytes(blocks) + b"\0"

    data = bytearray(b"GIF89a")
    data += width.to_bytes(2, "little") + height.to_bytes(2, "little")
    data += bytes((0b10000001, 0, 0)) + colours
    # loop for good
    data += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    for frame in range(count):
        data += b"\x21\xf9\x04\x00" + delay_cs.to_bytes(2, "little") + b"\x00\x00"
        data += b"\x2c" + bytes(4) + data[6:10] + b"\x00"
        data += b"\x02" + coded(frame % 4)
    data += b"\x3b"

    path.write_bytes(bytes(data))
    return path


def test_an_animation_is_read_frame_by_frame(tmp_path):
    from gridplayer.utils.video.pictures import ReadAnimation

    read = read_picture(str(_gif(tmp_path / "a.gif")), fit=(160, 90), is_animated=True)

    assert isinstance(read, ReadAnimation)
    assert len(read.frames) == 20
    assert read.length == 2000
    assert read.size == (320, 180)
    assert read.frames[0].width() == 160


def test_an_animation_read_as_a_picture_is_its_first_frame(tmp_path):
    read = read_picture(str(_gif(tmp_path / "a.gif")))

    assert isinstance(read, ReadPicture)


def test_a_long_animation_is_read_smaller():
    from gridplayer.utils.video.pictures import animation_size

    # 1000 frames of 640x360 would be 880 MB
    assert animation_size((1280, 720), (640, 360), 1000, budget=64 * 2**20) == (
        172,
        97,
    )
    # but no smaller than a quarter
    assert animation_size((1280, 720), (640, 360), 100_000, budget=64 * 2**20) == (
        160,
        90,
    )
    assert animation_size((1280, 720), (640, 360), 10) == (640, 360)


def _animated(cell, tmp_path, **params):
    cell.set_video(Video(uri=_gif(tmp_path / "a.gif"), **params))
    _wait_until(lambda: cell.is_video_initialized)
    return cell


def test_an_animation_in_a_cell_plays_as_a_video(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=False)

    assert not cell.is_still
    assert cell.video_driver.length == 2000
    assert cell.video_driver.steps_own_frames()

    _wait_until(lambda: cell.time >= 300, timeout_s=3)


def test_a_short_videos_bar_moves_between_reports(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=False)
    shown = []
    cell.time_shown_change.connect(lambda time_ms, length: shown.append(time_ms))

    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.005)

    # reports come every 200 ms; the bar moves about every 33
    assert len(shown) >= 8
    assert shown == sorted(shown) or max(shown) == cell.video_driver.length
    assert re.fullmatch(r"\d+:\d\d\.\d / \d+:02\.0", cell.overlay.label_progress.text)


def test_a_paused_short_video_stays_where_reported(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=False)
    _wait_until(lambda: cell.short_time._timer.isActive(), timeout_s=3)

    cell.set_pause(True)
    _wait_until(lambda: not cell.short_time._timer.isActive(), timeout_s=3)
    shown = []
    cell.time_shown_change.connect(lambda time_ms, length: shown.append(time_ms))
    time.sleep(0.1)
    QApplication.processEvents()

    assert shown == []


@pytest.mark.parametrize(
    ("time_ms", "length_ms", "txt"),
    [(3456, 7000, "0:03.4"), (7000, None, "0:07.0"), (0, 9999, "0:00.0")],
)
def test_tenths_time_txt(time_ms, length_ms, txt):
    assert tenths_time_txt(time_ms, length_ms) == txt


def test_only_short_videos_are_short():
    assert is_short_video(9_999)
    assert not is_short_video(10_000)
    assert not is_short_video(0)


def test_a_paused_animation_stays_on_its_frame(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=True)
    driver = cell.video_driver.video_driver

    shown = driver.frame_shown()
    time.sleep(0.3)
    QApplication.processEvents()

    assert driver.frame_shown() is shown
    assert driver._played_ms() == 0


def test_an_animation_is_seeked_in(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=True)
    driver = cell.video_driver.video_driver

    told = []
    driver.time_changed.connect(told.append)
    driver.set_time(1050)

    assert told == [1050]
    assert driver.frame_shown() is driver._frames[10]


def test_an_animation_steps_its_own_frames(cell, tmp_path):
    from gridplayer.params.static import SeekAim

    _animated(cell, tmp_path, is_paused=True)
    driver = cell.video_driver.video_driver
    stepped = []
    driver.frame_stepped.connect(lambda: stepped.append(True))

    driver.set_time(0, SeekAim.NEXT_FRAME)
    assert driver.frame_shown() is driver._frames[1]

    driver.set_time(0, SeekAim.PREVIOUS_FRAME)
    driver.set_time(0, SeekAim.PREVIOUS_FRAME)
    # round to the last
    assert driver.frame_shown() is driver._frames[19]
    assert len(stepped) == 3


def test_an_animation_goes_round(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=True)
    driver = cell.video_driver.video_driver

    told = []
    driver.time_changed.connect(told.append)
    driver.set_time(1900)
    driver.set_pause(False)

    _wait_until(lambda: told[-1] < 1000, timeout_s=3)
    assert driver.frame_shown() in driver._frames[:5]


def test_an_animation_goes_faster(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=True)
    driver = cell.video_driver.video_driver

    driver.set_playback_rate(4)
    driver.set_pause(False)
    time.sleep(0.25)

    assert driver._played_ms() >= 900


# pictures VLC can't show: not tried


@pytest.mark.parametrize(
    ("name", "is_unshown"),
    [
        ("a.avif", True),
        ("a.HEIC", True),
        ("a.heif", True),
        ("a.jxl", True),
        ("a.apng", False),
        ("a.jpg", False),
        ("avif", False),
    ],
)
def test_pictures_vlc_cant_show(name, is_unshown):
    assert is_picture_vlc_cant_show(name) is is_unshown


class _Vlc(VlcPlayerBase):
    def notify_update_status(self, status, percent=0): ...
    def notify_error(self, error, vlc_lines=()): ...
    def notify_time_changed(self, new_time): ...
    def notify_playback_status_changed(self, new_status): ...
    def notify_load_video_done(self, media_track): ...
    def notify_snapshot_taken(self, snapshot_path): ...
    def loopback_load_video_st2_set_media(self): ...
    def loopback_load_video_st3_extract_media_track(self): ...
    def loopback_load_video_st4_loaded(self): ...


def test_vlc_isnt_given_a_picture_it_cant_show(mocker, tmp_path):
    player = _Vlc(vlc_instance=None)
    mocker.patch.object(Settings(), "sync_get", return_value=10)
    player.instance = MagicMock()
    player._media_player = MagicMock()
    errors = []
    player.notify_error = lambda error, vlc_lines: errors.append(error)

    player.load_video(
        MediaInput(
            uri=str(tmp_path / "a.avif"),
            is_live=False,
            is_audio_only=False,
            size=(0, 0),
            video=MagicMock(),
        )
    )

    assert errors == ["VLC can't show this picture"]
    player.instance.media_new_path.assert_not_called()


def _vlc_loading(mocker, uri):
    player = _Vlc(vlc_instance=None)
    mocker.patch.object(Settings(), "sync_get", return_value=10)
    player.instance = MagicMock()
    player._media_player = MagicMock()
    errors = []
    player.notify_error = lambda error, vlc_lines: errors.append(error)

    player.load_video(
        MediaInput(
            uri=uri,
            is_live=False,
            is_audio_only=False,
            size=(0, 0),
            video=Video(uri=uri),
        )
    )

    return player, errors


def test_vlc_takes_a_picture_link_with_a_query_for_a_still(mocker):
    player, errors = _vlc_loading(mocker, "https://cdn.example.com/photo.jpg?w=800#top")

    assert not errors
    assert ":image-duration=-1" in player._media_options

    player._media_input_vlc.get_duration.return_value = 0
    assert player._get_duration() == 0


def test_vlc_isnt_given_a_picture_link_it_cant_show(mocker):
    player, errors = _vlc_loading(mocker, "https://cdn.example.com/photo.avif?w=800")

    assert errors == ["VLC can't show this picture"]
    player.instance.media_new.assert_not_called()


def test_vlc_takes_a_link_ending_in_jpg_after_its_query_for_no_picture(mocker):
    player, _ = _vlc_loading(mocker, "https://example.com/watch?v=a.jpg")

    assert ":image-duration=-1" not in player._media_options


def test_the_error_says_mpv_can_and_is_not_tried_again():
    error = unshown_picture_error("VLC can't show this picture")

    assert "MPV" in error.about
    assert not error.is_retryable


def test_an_animation_reloaded_goes_on_where_it_was(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=True, current_position=1050)
    driver = cell.video_driver.video_driver

    assert driver.frame_shown() is driver._frames[10]
    assert cell.time == 1050


def test_an_animation_paused_as_it_loads_stays_paused(cell, tmp_path):
    cell.set_video(Video(uri=_gif(tmp_path / "a.gif"), is_paused=False))
    frame = cell.video_driver
    # as the cell does, held by a sync offset or with decoding stopped
    frame.video_ready.connect(lambda: frame.video_driver.set_pause(True))
    _wait_until(lambda: cell.is_video_initialized)

    shown = frame.video_driver.frame_shown()
    time.sleep(0.3)
    QApplication.processEvents()

    assert frame.video_driver.is_paused
    assert frame.video_driver.frame_shown() is shown


def test_a_still_keeps_no_time(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.jpg", 64, 36)))
    _wait_until(lambda: cell.is_video_initialized)

    # VLC's clock runs on on a still: nothing to seek to on a reload
    cell.time = 5000

    assert cell.video_params.current_position == 0


def test_a_short_videos_bar_goes_on_from_a_mark_reached(cell, tmp_path):
    _animated(cell, tmp_path, is_paused=False)
    _wait_until(lambda: cell.short_time._timer.isActive(), timeout_s=3)
    shown = []
    cell.time_shown_change.connect(lambda time_ms, length: shown.append(time_ms))

    cell.short_time.reached(1500)

    assert shown == [1500]
    assert cell.short_time._reported_ms == 1500


@pytest.mark.parametrize(
    ("transform", "size", "mark"),
    [
        # the mark top left: turned clockwise it is top right
        (VideoTransform.ROTATE_90, (180, 320), (170, 10)),
        (VideoTransform.HFLIP, (320, 180), (310, 10)),
        (VideoTransform.VFLIP, (320, 180), (10, 170)),
        (VideoTransform.NONE, (320, 180), (10, 10)),
    ],
)
def test_a_picture_turned_as_a_player_hands_it(cell, tmp_path, transform, size, mark):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 320, 180)))
    _wait_until(lambda: cell.is_video_initialized)
    surface = cell.video_driver.video_surface

    cell.set_transform(transform)

    assert surface.picture_size() == size
    assert surface.frame_size() == size
    assert surface._image.pixelColor(*mark).lightness() > 200


def test_a_png_bigger_than_qt_reads_whole_opens(tmp_path):
    # 67 megapixels: past the 256 MB Qt holds by its own limit, which a
    # PNG is read whole into before it is scaled
    path = tmp_path / "big.png"
    image = QImage(8400, 8000, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.darkGreen)
    assert image.save(str(path))
    del image

    picture = read_picture(str(path), (1920, 1080))

    assert picture.size == (8400, 8000)
    assert picture.image.width() == 1920


@pytest.mark.parametrize(("name", "is_error"), [("a.apng", False), ("a.mp4", True)])
def test_vlc_paused_as_a_picture_loads_is_no_bad_file(name, is_error):
    player = _Vlc(vlc_instance=None)
    errors = []
    player.notify_error = lambda error, vlc_lines: errors.append(error)
    player.media_input = MediaInput(
        uri=name, is_live=False, is_audio_only=False, size=(0, 0), video=MagicMock()
    )
    player._media_input_vlc = MagicMock()
    player._media_input_vlc.get_duration.return_value = 0

    # paused as it loads, as a cell paused is
    player.cb_paused(None)

    assert bool(errors) is is_error


# flipping from one to the next


def _shown_color(cell):
    """What the cell's status paints, in its middle."""

    image = cell.video_status.grab().toImage()
    return image.pixelColor(image.width() // 2, image.height() // 2)


def test_flipping_keeps_the_picture_up_until_the_next(cell, tmp_path):
    red = _picture(tmp_path / "a.png", 64, 64, Qt.GlobalColor.red)
    blue = _picture(tmp_path / "b.png", 64, 64, Qt.GlobalColor.blue)

    cell.set_video(Video(uri=red))
    _wait_until(lambda: cell.is_video_initialized)
    _wait_until(lambda: cell.video_status.isHidden())

    cell.set_video(Video(uri=blue))

    # the red one still up while the blue one is read, not the status
    assert cell.video_status.is_holding
    assert _shown_color(cell).red() > 200
    # the overlay over it as over a picture, with no Stop to offer
    assert cell.overlay.mode is OverlayMode.HELD
    assert not cell.overlay._is_on_chrome
    assert not cell.overlay._wanted[cell.overlay.stop_button]

    _wait_until(lambda: cell.is_video_initialized and cell.video_status.isHidden())
    assert not cell.video_status.is_holding
    assert cell.overlay.mode is OverlayMode.VIDEO


def test_a_hold_run_out_says_it_loads(mocker, cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))
    _wait_until(lambda: cell.is_video_initialized and cell.video_status.isHidden())

    # a video that takes its time loading
    mocker.patch.object(VideoFrameDummy, "load_video")
    video = tmp_path / "b.mp4"
    video.touch()
    cell.set_video(Video(uri=video))
    assert cell.overlay.mode is OverlayMode.HELD

    cell.video_status._hold_timer.timeout.emit()

    assert cell.overlay.mode is OverlayMode.LOADING
    assert cell.overlay._is_on_chrome


def test_the_first_load_says_it_loads_at_once(cell, tmp_path):
    cell.set_video(Video(uri=_picture(tmp_path / "a.png", 64, 64)))

    assert not cell.video_status.is_holding


def test_flipping_from_a_status_holds_nothing(cell, tmp_path):
    broken = tmp_path / "a.jpg"
    broken.write_bytes(b"not a picture")

    cell.set_video(Video(uri=broken))
    _wait_until(lambda: cell._is_error)

    cell.set_video(Video(uri=_picture(tmp_path / "b.png", 64, 64)))

    assert not cell.video_status.is_holding
