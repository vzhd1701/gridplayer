"""The mpv driver: the picture: how big it is rendered, and its surface."""

import pytest

from gridplayer.mpv_player.player import (
    calc_fit_size,
)
from gridplayer.mpv_player.renderer import (
    FrameSlot,
    RenderedVideo,
)
from gridplayer.params.static import (
    VideoCellViewMode,
    VideoCrop,
    VideoTransform,
    ViewParams,
)
from gridplayer.utils.video.aspect_calc import (
    ViewPlacement,
    calc_full_size,
    calc_render_size,
)
from gridplayer.widgets.video_frame_mpv import (
    MpvVideoSurface,
)
from tests.support.mpv import make_player


def _placed(source, target):
    return ViewPlacement(source=source, target=target)


def test_render_size_is_what_is_on_show():
    placement = _placed((0, 0, 1920, 1080), (0, 0, 480, 270))

    assert calc_render_size((1920, 1080), placement) == (480, 270)


def test_render_size_takes_the_screens_pixels():
    placement = _placed((0, 0, 1920, 1080), (0, 0, 480, 270))

    assert calc_render_size((1920, 1080), placement, device_ratio=1.5) == (720, 405)


def test_render_size_grows_with_the_zoom():
    # a quarter of the picture across all of the cell
    placement = _placed((480, 270, 480, 270), (0, 0, 480, 270))

    assert calc_render_size((1920, 1080), placement) == (1920, 1080)


def test_render_size_stops_at_what_the_picture_has():
    placement = _placed((0, 0, 640, 360), (0, 0, 1920, 1080))

    assert calc_render_size((640, 360), placement) == (640, 360)


def test_render_size_keeps_room_for_wide_pixels():
    # stored 320x360, shown 640x360
    placement = _placed((0, 0, 320, 360), (0, 0, 1280, 720))

    assert calc_render_size((320, 360), placement, pixel_aspect=2.0) == (640, 360)


def test_render_size_of_a_turned_picture_stops_at_what_it_has_each_way():
    # all of a 1920x1080 picture on its side, on a screen with room to spare
    placement = _placed((0, 0, 1920, 1080), (0, 0, 2160, 3840))

    assert calc_render_size(
        (1920, 1080), placement, transform=VideoTransform.ROTATE_90
    ) == (1080, 1920)


def test_render_size_of_a_turned_picture_is_what_is_on_show():
    placement = _placed((0, 0, 1920, 1080), (0, 0, 270, 480))

    assert calc_render_size(
        (1920, 1080), placement, transform=VideoTransform.ROTATE_90
    ) == (270, 480)


@pytest.mark.parametrize(
    ("picture", "transform", "pixel_aspect", "expected"),
    [
        ((1920, 1080), VideoTransform.NONE, 1.0, (1920, 1080)),
        ((1920, 1080), VideoTransform.HFLIP, 1.0, (1920, 1080)),
        ((1920, 1080), VideoTransform.ROTATE_180, 1.0, (1920, 1080)),
        ((1920, 1080), VideoTransform.ROTATE_90, 1.0, (1080, 1920)),
        ((1920, 1080), VideoTransform.TRANSPOSE, 1.0, (1080, 1920)),
        ((320, 360), VideoTransform.NONE, 2.0, (640, 360)),
        ((640, 360), VideoTransform.NONE, 0.5625, (640, 640)),
        ((320, 360), VideoTransform.ROTATE_90, 2.0, (360, 640)),
        ((0, 0), VideoTransform.NONE, 1.0, (0, 0)),
    ],
)
def test_full_size(picture, transform, pixel_aspect, expected):
    assert calc_full_size(picture, transform, pixel_aspect) == expected


def test_render_size_is_never_nothing():
    placement = _placed((0, 0, 1920, 1080), (0, 0, 1, 1))

    assert calc_render_size((1920, 1080), placement) == (2, 2)


@pytest.mark.parametrize(
    ("size", "box", "expected"),
    [
        ((1920, 1080), (480, 480), (480, 270)),
        ((1920, 1080), (480, 100), (178, 100)),
        ((640, 360), (1920, 1080), (640, 360)),
        ((640, 360), None, (640, 360)),
        ((640, 360), (0, 0), (640, 360)),
    ],
)
def test_fit_size(size, box, expected):
    assert calc_fit_size(size, box) == expected


def test_surface_goes_by_the_tracks_size_not_the_frames():
    surface = MpvVideoSurface()
    surface.present_black(320, 180)

    surface.set_view(surface._view, VideoTransform.NONE, (1920, 1080))

    assert surface.picture_size() == (1920, 1080)


def test_surface_goes_by_the_frame_with_no_track_size():
    surface = MpvVideoSurface()
    surface.present_black(320, 180)

    surface.set_view(surface._view, VideoTransform.NONE, (0, 0))

    assert surface.picture_size() == (320, 180)


def test_surface_places_on_whole_pixels():
    surface = MpvVideoSurface()
    surface.resize(101, 101)
    surface.present_black(1920, 1080)
    surface.set_view(surface._view, VideoTransform.NONE, (1920, 1080))

    x, y, width, height = surface.placement().target

    assert all(value == int(value) for value in (x, y, width, height))


def test_surface_placement_follows_what_changes():
    surface = MpvVideoSurface()
    surface.resize(160, 90)
    surface.present_black(1920, 1080)
    surface.set_view(surface._view, VideoTransform.NONE, (1920, 1080))

    placed = surface.placement()
    assert surface.placement() is placed

    surface.resize(90, 90)
    assert surface.placement().target != placed.target

    surface.set_view(
        ViewParams(cell_view_mode=VideoCellViewMode.STRETCH),
        VideoTransform.NONE,
        (1920, 1080),
    )
    assert surface.placement().target == (0, 0, 90, 90)

    surface.present_black(960, 540)
    assert surface.placement().source == (0, 0, 960, 540)


def test_surface_paints_rgba_frames_as_they_are():
    surface = MpvVideoSurface()
    slot = FrameSlot()
    slot.writable(2, 1)[:] = bytes([255, 0, 0, 255, 0, 0, 255, 255])
    slot.is_rgba = True

    surface.present_frame(slot)

    image = surface.frame_image()
    assert image.pixelColor(0, 0).getRgb()[:3] == (255, 0, 0)
    assert image.pixelColor(1, 0).getRgb()[:3] == (0, 0, 255)


def _surface_showing(transform, pixels):
    """A surface a frame fills, of this many BGRA pixels in a row."""

    surface = MpvVideoSurface()
    surface.resize(len(pixels), 1)
    surface.set_view(
        ViewParams(cell_view_mode=VideoCellViewMode.STRETCH), transform, None
    )

    buffer = bytearray()
    for color in pixels:
        buffer += color.to_bytes(4, "little")

    surface.present_rgb32(bytes(buffer), len(pixels), 1)

    return surface


RED, BLUE = 0xFFFF0000, 0xFF0000FF


@pytest.mark.parametrize(
    ("transform", "expected"),
    [
        (VideoTransform.NONE, (RED, BLUE)),
        # a turn is mpv's, and a flip up and down leaves a single row as it is
        (VideoTransform.ROTATE_90, (RED, BLUE)),
        (VideoTransform.VFLIP, (RED, BLUE)),
        (VideoTransform.ANTITRANSPOSE, (RED, BLUE)),
        (VideoTransform.HFLIP, (BLUE, RED)),
        (VideoTransform.TRANSPOSE, (BLUE, RED)),
    ],
)
def test_surface_flips_what_it_gives_for_a_screenshot(transform, expected):
    image = _surface_showing(transform, (RED, BLUE)).frame_image()

    assert (image.pixel(0, 0), image.pixel(1, 0)) == expected


def test_surface_flips_the_other_way_on_a_file_on_its_side():
    surface = _surface_showing(VideoTransform.VFLIP, (RED, BLUE))
    surface.set_file_on_its_side(True)
    image = surface.frame_image()

    # up and down for the frame as stored is across once it's on its side
    assert (image.pixel(0, 0), image.pixel(1, 0)) == (BLUE, RED)

    surface = _surface_showing(VideoTransform.HFLIP, (RED, BLUE))
    surface.set_file_on_its_side(True)
    image = surface.frame_image()

    assert (image.pixel(0, 0), image.pixel(1, 0)) == (RED, BLUE)


def _painted_row(surface):
    image = surface.grab().toImage()

    # painted flipped, a colour can come out a shade off
    return [
        BLUE if image.pixelColor(x, 0).blue() > image.pixelColor(x, 0).red() else RED
        for x in range(image.width())
    ]


def test_surface_paints_a_flip_across():
    colors = (RED, RED, RED, BLUE)

    assert _painted_row(_surface_showing(VideoTransform.NONE, colors)) == list(colors)
    assert _painted_row(_surface_showing(VideoTransform.HFLIP, colors)) == list(
        reversed(colors)
    )


def test_surface_flips_the_part_on_show_not_the_same_part_of_the_frame():
    colors = (RED, RED, RED, BLUE)

    surface = _surface_showing(VideoTransform.HFLIP, colors)
    # half of the picture as shown is cut off its left, where the blue has gone
    surface.set_view(
        ViewParams(
            cell_view_mode=VideoCellViewMode.STRETCH, crop=VideoCrop(2, 0, 0, 0)
        ),
        VideoTransform.HFLIP,
        None,
    )

    assert set(_painted_row(surface)) == {RED}


def test_surface_source_is_in_the_frames_pixels():
    surface = MpvVideoSurface()
    surface.resize(1920, 1080)
    surface.present_black(320, 180)
    surface.set_view(surface._view, VideoTransform.NONE, (1920, 1080))

    assert surface.placement().source == pytest.approx((0, 0, 320, 180))


def test_slot_keeps_its_buffer_for_the_same_size():
    slot = FrameSlot()

    first = slot.writable(4, 2)
    pixels = slot.pixels

    assert slot.writable(4, 2) is first
    assert slot.pixels is pixels
    assert len(pixels) == 4 * 2 * 4


def test_slot_makes_a_new_buffer_for_another_size():
    slot = FrameSlot()

    slot.writable(4, 2)
    old = slot.pixels
    slot.writable(2, 2)

    # what is on show can still be holding the old one
    assert slot.pixels is not old
    assert len(old) == 4 * 2 * 4


def test_a_published_frame_comes_out_once():
    video = RenderedVideo(player=None)
    back = video.back

    video.publish()
    assert video.has_fresh_frame

    assert video.latest() is back
    assert not video.has_fresh_frame
    assert video.latest() is back


def test_the_renderer_never_writes_what_is_on_show():
    video = RenderedVideo(player=None)

    for _ in range(5):
        on_show = video.latest()
        assert video.back is not on_show

        video.publish()
        assert video.back is not on_show


def test_no_size_to_render_until_the_picture_says():
    player = make_player()

    assert player.render_size() is None


def test_rotated_picture_swaps_the_size():
    player = make_player()

    player._on_video_params(
        "video-params", {"w": 1920, "h": 1080, "dw": 1920, "dh": 1080, "rotate": 90}
    )

    assert player.render_size() == (1080, 1920)


def test_render_size_fits_the_box_until_the_view_says():
    player = make_player()
    player.start((480, 480))

    player._on_video_params("video-params", {"dw": 1920, "dh": 1080})
    assert player.render_size() == (480, 270)

    player.set_render_size((960, 540))
    assert player.render_size() == (960, 540)


def test_a_new_render_size_wakes_the_renderer_only_when_new():
    player = make_player()
    player._wake_renderer.reset_mock()

    player.set_render_size((100, 50))
    player.set_render_size((100, 50))

    player._wake_renderer.assert_called_once()


def test_a_held_size_goes_over_the_views_until_let_go():
    player = make_player()
    player._on_video_params(None, {"dw": 1920, "dh": 1080, "w": 1920, "h": 1080})
    player.set_render_size((480, 270))

    player.hold_render_size((1920, 1080))

    assert player.render_size() == (1920, 1080)
    assert player._wake_renderer.called

    # what the view says in the meantime is what it goes back to
    player.set_render_size((640, 360))
    assert player.render_size() == (1920, 1080)

    player.hold_render_size(None)
    assert player.render_size() == (640, 360)


def test_render_size_keeps_a_small_picture_small_with_nothing_to_keep_sharp():
    placement = _placed((0, 0, 320, 180), (0, 0, 1280, 720))

    assert calc_render_size((320, 180), placement) == (320, 180)


def test_render_size_goes_up_to_the_cell_for_something_to_keep_sharp():
    placement = _placed((0, 0, 320, 180), (0, 0, 1280, 720))

    assert calc_render_size((320, 180), placement, sharp_in=(1280, 720)) == (1280, 720)


def test_render_size_for_something_to_keep_sharp_takes_no_more_for_a_zoom():
    # zoomed in four times, a picture the cell's size has all it needs
    placement = _placed((0, 0, 80, 45), (0, 0, 1280, 720))

    assert calc_render_size((320, 180), placement, sharp_in=(1280, 720)) == (1280, 720)


def test_render_size_of_a_big_picture_is_as_it_was_to_keep_sharp():
    placement = _placed((0, 0, 1920, 1080), (0, 0, 640, 360))

    assert calc_render_size((1920, 1080), placement, sharp_in=(640, 360)) == (640, 360)


def test_surface_leaves_the_flip_to_mpv_while_it_does_it():
    surface = _surface_showing(VideoTransform.HFLIP, (RED, BLUE))
    surface.set_flip_in_mpv(True)
    image = surface.frame_image()

    assert (image.pixel(0, 0), image.pixel(1, 0)) == (RED, BLUE)
    assert surface.flip() == (True, False)

    surface.set_flip_in_mpv(False)
    image = surface.frame_image()

    assert (image.pixel(0, 0), image.pixel(1, 0)) == (BLUE, RED)
