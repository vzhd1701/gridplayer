import pytest

from tests.support.vlc import frame_showing


def test_the_shape_is_said_once_known_and_when_it_changes():
    frame = frame_showing((0, 0))
    said = []
    frame.picture_shape_changed.connect(said.append)

    frame.adjust_view()
    assert said == []

    frame.set_track_dimensions(1080, 1920)
    assert said == [pytest.approx(9 / 16)]

    frame.resize(300, 500)
    frame.adjust_view()
    assert len(said) == 1

    frame.set_aspect_ratio("4:3")
    assert said[1:] == [pytest.approx(4 / 3)]

    frame.set_crop_ratio("1:1")
    assert said[2:] == [pytest.approx(1)]
