"""A video's subtitle style: the model, a video's fields and New Videos'."""

import pytest

from gridplayer.models.subtitle_style import (
    EFFECT_NAMES,
    LOOK_NAMES,
    STYLE_FIELDS,
    SubtitleStyle,
    style_fields,
    style_of,
)
from gridplayer.models.video import Video
from gridplayer.params.settings_bindings import VIDEO_PARAM_ATTRS
from gridplayer.params.static import SubtitleOutline
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import _default_settings


@pytest.fixture(autouse=True)
def _no_playlist():
    PlaylistSettings().clear()
    yield
    PlaylistSettings().clear()


def test_the_defaults_are_new_videos_out_of_the_box():
    assert style_fields(SubtitleStyle()) == {
        field: _default_settings[f"video_defaults/{field}"]
        for field in STYLE_FIELDS.values()
    }


def test_each_is_a_video_default():
    for field in STYLE_FIELDS.values():
        assert VIDEO_PARAM_ATTRS[f"video_defaults/{field}"] == field


def test_the_cards_have_all_of_it_once():
    assert sorted(LOOK_NAMES + EFFECT_NAMES) == sorted(SubtitleStyle.model_fields)


@pytest.mark.parametrize(
    ("color", "kept"),
    [
        ("#FFAA00", "#ffaa00"),
        ("ffaa00", "#ffaa00"),
        ("orange", "#ffffff"),
        ("", "#ffffff"),
        (None, "#ffffff"),
    ],
)
def test_a_colour_that_isn_t_one_is_the_default(color, kept):
    assert SubtitleStyle(color=color).color == kept


@pytest.mark.parametrize(
    ("size", "margin", "kept"),
    [(5, -3, (10, 0)), (900, 900, (500, 500)), (150, 20, (150, 20))],
)
def test_a_number_held_to_its_range(size, margin, kept):
    style = SubtitleStyle(size=size, margin=margin)

    assert (style.size, style.margin) == kept


def test_a_new_video_takes_new_videos():
    PlaylistSettings().set("video_defaults/subtitle_bold", True)
    PlaylistSettings().set("video_defaults/subtitle_outline", SubtitleOutline.THICK)

    style = style_of(Video(uri="a.mp4"))

    assert style.bold is True
    assert style.outline == SubtitleOutline.THICK


def test_a_video_keeps_its_own_once_made():
    video = Video(uri="a.mp4")
    PlaylistSettings().set("video_defaults/subtitle_bold", True)

    assert style_of(video).bold is False


def test_saved_with_the_video():
    video = Video(uri="a.mp4", **style_fields(SubtitleStyle(size=80, shadow=False)))

    data = video.model_dump(mode="json")

    assert style_of(Video.model_validate(data)) == SubtitleStyle(size=80, shadow=False)
