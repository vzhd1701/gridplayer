import pytest

from gridplayer.utils.there import there


@pytest.mark.parametrize("thing", ["a video", "", 0, ()])
def test_what_is_there_is_given_back(thing):
    assert there(thing, "The cell has no video") is thing


def test_what_isn_t_there_is_said_by_name():
    with pytest.raises(RuntimeError, match="The cell has no video"):
        there(None, "The cell has no video")
