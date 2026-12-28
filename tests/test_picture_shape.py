import pytest

from tests.support.vlc import frame_showing


def _shapes_said(frame):
    said = []
    frame.picture_shape_changed.connect(said.append)
    return said


def test_no_shape_is_said_before_it_is_known():
    frame = frame_showing((0, 0))
    said = _shapes_said(frame)

    frame.adjust_view()

    assert said == []


def test_the_shape_is_said_once_known():
    frame = frame_showing((0, 0))
    said = _shapes_said(frame)

    frame.set_track_dimensions(1080, 1920)

    assert said == [pytest.approx(9 / 16)]


def test_the_shape_is_not_said_again_for_a_new_size():
    frame = frame_showing((0, 0))
    said = _shapes_said(frame)
    frame.set_track_dimensions(1080, 1920)

    frame.resize(300, 500)
    frame.adjust_view()

    assert len(said) == 1


def test_the_shape_is_said_again_as_an_aspect_or_a_crop_is_picked():
    frame = frame_showing((0, 0))
    frame.set_track_dimensions(1080, 1920)
    said = _shapes_said(frame)

    frame.set_aspect_ratio("4:3")
    assert said == [pytest.approx(4 / 3)]

    frame.set_crop_ratio("1:1")
    assert said[1:] == [pytest.approx(1)]
