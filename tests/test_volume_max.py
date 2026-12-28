"""How loud a video may be set: its own maximum, New Videos' as it is made."""

from functools import partial
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gridplayer.models.video import Video
from gridplayer.params.settings_fields.registry import FIELDS
from gridplayer.params.static import VOLUME_MAXIMUMS
from gridplayer.widgets.settings_controls import SegmentedChoice
from gridplayer.widgets.settings_editors import make_editor
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_audio import AudioControl
from tests.support.blocks import mock_block_parts
from tests.support.managers import menu_item_names

URI = "http://example.com/a.mp4"


def test_new_videos_by_default_stop_at_100():
    assert Video(uri=URI).volume_max == 100


@pytest.mark.parametrize(("edited", "held"), [(120, 100), (160, 150), (999, 200)])
def test_one_edited_by_hand_is_the_nearest_offered(edited, held):
    assert Video(uri=URI, volume_max=edited).volume_max == held
    assert held in VOLUME_MAXIMUMS


@pytest.mark.parametrize(
    ("volume", "maximum", "played"), [(0.8, 100, 0.8), (1.5, 100, 1.0), (1.5, 200, 1.5)]
)
def test_it_plays_held_to_its_maximum(volume, maximum, played):
    video = Video(uri=URI, volume=volume, volume_max=maximum)

    assert video.played_volume == played
    assert video.volume == volume


def test_saved_with_the_playlist():
    video = Video(uri=URI, volume=1.5, volume_max=200)

    again = Video.model_validate_json(video.model_dump_json())

    assert (again.volume, again.volume_max) == (1.5, 200)


class TestTheMenu:
    def test_offered_for_a_video_and_for_all(self):
        offered = menu_item_names()

        for percent in VOLUME_MAXIMUMS:
            assert f"audio.max_volume.{percent}" in offered
            assert f"audio.max_volume.{percent}.all" in offered

    def test_set_for_a_video_not_loaded_too(self):
        block = SimpleNamespace(
            has_video=True,
            video_params=Video(uri=URI),
            is_video_initialized=False,
            video_driver=Mock(),
        )

        AudioControl.set_volume_max(SimpleNamespace(_block=block), 200)

        assert block.video_params.volume_max == 200
        block.video_driver.audio_set_volume.assert_not_called()


class TestNewVideosVolume:
    def test_shown_in_percent_and_stored_as_a_fraction(self):
        editor = make_editor(FIELDS["video_defaults/volume"])

        editor.set_value(1.5)

        assert editor.widget.value() == 150
        assert editor.text_of(0.83) == "83 %"

        editor.widget.setValue(45)

        assert editor.value() == 0.45


def test_the_maximum_is_a_row_of_buttons_in_the_settings():
    widget = make_editor(FIELDS["video_defaults/volume_max"]).widget

    assert isinstance(widget, SegmentedChoice)
    assert [widget.itemData(i) for i in range(widget.count())] == list(VOLUME_MAXIMUMS)


def test_a_snapshot_s_volume_played_to_its_own_maximum():
    block = Mock(spec=VideoBlock)
    mock_block_parts(block)
    block.video_params = Video(uri=URI, volume=1.0, volume_max=100)
    block.is_video_initialized = True
    block.video_tracks = []
    block._default_title = "a"
    block._take_snapshot_params = partial(VideoBlock._take_snapshot_params, block)
    told = []
    block.audio.set_volume.side_effect = lambda volume: told.append(
        (volume, block.video_params.volume_max)
    )

    VideoBlock.apply_snapshot(block, Video(uri=URI, volume=1.5, volume_max=200))

    assert told == [(1.5, 200)]
