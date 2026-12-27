"""A video's picture: brightness and the rest, kept on the video, changed as
it plays, in what each driver takes.

VLC's adjust runs on the GPU where the pictures are, and leaves out gamma
there: a filter on the CPU in front makes it VLC's own. VLC's OpenGL output
then has to take the CPU's pictures, which on Linux needs its output opened
anew while it plays. mpv takes the same scale in its own properties, and
the software renderer, which has none, lavfi's filters.
"""

from functools import partial
from unittest.mock import Mock, call

import pytest
from pydantic import ValidationError
from PyQt6.QtCore import QSettings

from gridplayer.models.media import MediaInput
from gridplayer.models.playlist import Playlist
from gridplayer.models.video import Video
from gridplayer.models.video_picture import EFFECT_FIELDS, SHARPEN_MAX, VideoPicture
from gridplayer.mpv_player.picture import (
    lavfi_filter,
    properties,
    shader,
    unavailable_fields,
)
from gridplayer.params.static import VideoInitialState, VideoTransform
from gridplayer.settings import Settings
from gridplayer.vlc_player import core_vars
from gridplayer.vlc_player import player_base as player_base_module
from gridplayer.vlc_player.libvlc import vlc
from gridplayer.vlc_player.picture import (
    adjust_values,
    effect_filters,
    filter_chain,
    grain_variance,
    listed_filters,
    users_own_filters,
    uses_adjust,
)
from gridplayer.vlc_player.player_base import VlcPlayerBase
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_load import VideoLoad
from tests.conftest import mock_block_parts, opening_part_of

URI = "http://example.com/a.mp4"

ADJUST = vlc.VideoAdjustOption


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


class TestThePicture:
    def test_a_video_starts_as_it_is(self):
        picture = Video(uri=URI).picture

        assert picture == VideoPicture()
        assert not picture.is_adjusted
        assert not picture.is_changed

    @pytest.mark.parametrize(
        "field", ["brightness", "contrast", "saturation", "hue", "gamma"]
    )
    def test_any_value_is_a_change(self, field):
        picture = VideoPicture(**{field: -1})

        assert picture.is_adjusted
        assert picture.is_changed

    @pytest.mark.parametrize("value", [-101, 101])
    def test_values_stay_on_the_scale(self, value):
        with pytest.raises(ValidationError):
            VideoPicture(brightness=value)

    def test_two_pictures_changed_alike_are_the_same(self):
        assert VideoPicture(gamma=20) == VideoPicture(gamma=20)

    def test_it_is_a_value_not_a_record(self):
        with pytest.raises(ValidationError):
            VideoPicture().gamma = 3

    def test_a_playlist_keeps_it(self):
        video = Video(uri=URI, picture=VideoPicture(brightness=30, hue=-40))

        read = Playlist.parse(Playlist(videos=[video]).dumps())

        assert read.videos[0].picture == VideoPicture(brightness=30, hue=-40)

    def test_a_playlist_from_before_reads_as_it_is(self):
        text = Playlist(videos=[Video(uri=URI)]).dumps().replace('"picture"', '"x"')

        assert Playlist.parse(text).videos[0].picture == VideoPicture()


class TestInVlc:
    def test_as_it_is_is_vlcs_own_neutral(self):
        assert dict(adjust_values(VideoPicture())) == {
            ADJUST.Brightness: 1,
            ADJUST.Contrast: 1,
            ADJUST.Saturation: 1,
            ADJUST.Hue: 0,
            ADJUST.Gamma: 1,
        }

    def test_the_ends_of_the_scale(self):
        low = dict(
            adjust_values(
                VideoPicture(brightness=-100, contrast=-100, saturation=-100, hue=-100)
            )
        )
        high = dict(
            adjust_values(
                VideoPicture(brightness=100, contrast=100, saturation=100, hue=100)
            )
        )

        assert low == {
            ADJUST.Brightness: 0,
            ADJUST.Contrast: 0,
            ADJUST.Saturation: 0,
            ADJUST.Hue: -180,
            ADJUST.Gamma: 1,
        }
        assert high == {
            ADJUST.Brightness: 2,
            ADJUST.Contrast: 2,
            ADJUST.Saturation: 2,
            ADJUST.Hue: 180,
            ADJUST.Gamma: 1,
        }

    def test_gamma_goes_by_powers_of_eight(self):
        assert dict(adjust_values(VideoPicture(gamma=50)))[ADJUST.Gamma] == 8**0.5
        assert dict(adjust_values(VideoPicture(gamma=-100)))[ADJUST.Gamma] == 1 / 8

    @pytest.mark.parametrize("gamma", [-100, -50, 30, 100])
    @pytest.mark.parametrize(("brightness", "contrast"), [(0, 0), (20, -30)])
    def test_gamma_keeps_black_and_white(self, gamma, brightness, contrast):
        """What brightness and contrast make black and white, the gamma leaves
        so."""

        def light(picture, value):
            return _vlc_adjusts_light(dict(adjust_values(picture)), value)

        plain = VideoPicture(brightness=brightness, contrast=contrast)
        changed = VideoPicture(brightness=brightness, contrast=contrast, gamma=gamma)
        b, c = 1 + brightness / 100, 1 + contrast / 100

        for shown in (16, 235):
            value = (shown - 128 - (b - 1) * 255) / c + 128
            assert light(plain, value) == pytest.approx(shown)
            assert light(changed, value) == pytest.approx(shown, abs=1)

        # the middle lighter above 0, darker below
        middle_moved = light(changed, 126) - light(plain, 126)
        assert middle_moved > 5 if gamma > 0 else middle_moved < -5

    def test_nothing_goes_in_front_of_adjust_on_the_cpu(self):
        assert filter_chain(VideoTransform.NONE, VideoPicture(gamma=10), False) == ()

    def test_a_pass_on_the_cpu_goes_in_front_on_the_gpu(self):
        assert filter_chain(VideoTransform.NONE, VideoPicture(gamma=10), True) == (
            "croppadd",
        )

    def test_none_for_a_picture_as_it_is(self):
        assert filter_chain(VideoTransform.NONE, VideoPicture(), True) == ()

    def test_the_transform_is_on_the_cpu_already(self):
        assert filter_chain(VideoTransform.HFLIP, VideoPicture(gamma=10), True) == (
            "transform{type='hflip'}",
        )
        assert filter_chain(VideoTransform.ROTATE_90, VideoPicture(), False) == (
            "transform{type='90'}",
        )


class TestInMpv:
    def test_its_properties_take_the_scale_as_it_is(self):
        picture = VideoPicture(brightness=10, saturation=30, hue=-40, gamma=50)

        assert properties(picture) == {
            "brightness": 10,
            "contrast": 0,
            "saturation": 30,
            "hue": -40,
            "gamma": 50,
        }

    def test_its_contrast_keeps_the_middle_grey(self):
        """mpv's scales from black: brightness gives the middle back."""

        assert properties(VideoPicture(contrast=-50))["brightness"] == 25
        assert properties(VideoPicture(brightness=10, contrast=40))["brightness"] == -10

    def test_brightness_stays_on_the_scale(self):
        assert (
            properties(VideoPicture(brightness=90, contrast=-60))["brightness"] == 100
        )
        assert (
            properties(VideoPicture(brightness=-90, contrast=60))["brightness"] == -100
        )

    def test_the_software_renderer_takes_nothing_for_as_it_is(self):
        assert lavfi_filter(VideoPicture(), lambda _names: True) == ""

    def test_the_software_renderer_takes_eq_and_hue(self):
        picture = VideoPicture(brightness=20, contrast=-50, hue=10)

        assert lavfi_filter(picture, lambda _names: True) == (
            "lavfi=[eq=brightness=0.2:contrast=0.5:saturation=1:gamma=1,hue=h=-18]"
        )

    def test_with_a_gamma_lutyuv_keeps_black_and_white(self):
        """eq's gamma is on all of the values, and moves a video's black."""

        chain = lavfi_filter(VideoPicture(gamma=50, hue=10), lambda _names: True)

        assert chain.startswith("lavfi=[lutyuv=y='")
        assert chain.endswith(",hue=h=-18]")

        y = chain.split("y='")[1].split("'")[0]
        ranges = {(8, 16, 235), (10, 64, 940), (8, 0, 255)}
        for depth, black, white in ranges:
            assert _lut(y, black, black, white) == pytest.approx(black)
            assert _lut(y, white, black, white) == pytest.approx(white, abs=1)
            middle = (black + white) / 2
            assert _lut(y, middle, black, white) > middle + 20 * 2 ** (depth - 8)

    def test_lutyuv_on_a_full_range_video_turns_contrast_about_its_middle(self):
        """A JPEG-range video's black is 0 and its white 255, as eq has it."""

        y = lavfi_filter(VideoPicture(contrast=50, gamma=1), lambda _names: True)
        y = y.split("y='")[1].split("'")[0]

        assert _lut(y, 127.5, 0, 255) == pytest.approx(127.5, abs=3)
        assert _lut(y, 200, 0, 255) == pytest.approx(127.5 + 72.5 * 1.5, abs=4)

    def test_lutyuv_without_a_gamma_is_eqs_sums(self):
        def has_filters(names):
            return "eq" not in names

        y = lavfi_filter(VideoPicture(brightness=20), has_filters).split("y='")[1]
        y = y.split("'")[0]

        # 0.2 of all of the values, 255
        assert _lut(y, 100, 16, 235) == pytest.approx(151)

    def test_hue_alone_is_hue_alone(self):
        """FFmpeg's hue turns the other way from VLC's and mpv's: red goes
        to magenta with more of it on all three."""

        assert lavfi_filter(VideoPicture(hue=-50), lambda _names: True) == (
            "lavfi=[hue=h=90]"
        )

    def test_without_eq_it_is_lutyuv(self):
        """As in the Mac package's libmpv."""

        def has_filters(names):
            return not {"eq", "hue"} & set(names)

        chain = lavfi_filter(VideoPicture(saturation=-100, hue=30), has_filters)

        assert chain.startswith("lavfi=[lutyuv=y='")
        # the colour taken away, the hue left out
        assert "*0," in chain
        assert "hue" not in chain

    def test_with_neither_there_is_nothing_to_send(self):
        assert lavfi_filter(VideoPicture(gamma=20), lambda _names: False) == ""


class _MinimalPlayer(VlcPlayerBase):
    def notify_snapshot_taken(self, snapshot_path): ...
    def notify_update_status(self, status, percent=0): ...
    def notify_error(self, error, vlc_lines=()): ...
    def notify_time_changed(self, new_time): ...
    def notify_playback_status_changed(self, new_status): ...
    def notify_load_video_done(self, media_track): ...
    def notify_tracks_changed(self, media_track): ...
    def loopback_load_video_st2_set_media(self): ...
    def loopback_load_video_st3_extract_media_track(self): ...
    def loopback_load_video_st4_loaded(self): ...


class _GpuPlayer(_MinimalPlayer):
    is_picture_on_gpu = True


class _GlPlayer(_GpuPlayer):
    is_gl_output = True


class _OwnWindowPlayer(_GpuPlayer):
    is_placed_by_vlc = True


class _FakeEventManager:
    def event_attach(self, event_type, callback): ...


class _FakeMedia:
    def event_manager(self):
        return _FakeEventManager()

    def add_options(self, *options): ...

    def release(self): ...

    def parse_with_options(self, parse_flag, timeout): ...

    def tracks_get(self):
        return []


class _FakeInstance:
    def media_new(self, uri):
        return _FakeMedia()

    def media_new_path(self, uri):
        return _FakeMedia()


@pytest.fixture
def core(monkeypatch):
    """libvlccore's variables, as set on the player, in order."""

    told = []

    monkeypatch.setattr(core_vars, "create_string", lambda _player, name: True)
    monkeypatch.setattr(
        core_vars,
        "set_string",
        lambda _player, name, value: told.append((name, value)) or True,
    )
    monkeypatch.setattr(core_vars, "get_string", lambda _player, name: None)
    monkeypatch.setattr(
        core_vars,
        "set_float",
        lambda _player, name, value: told.append((name, value)) or True,
    )

    return told


def _loaded(player_class=_MinimalPlayer, playing=True, **video):
    player = player_class(vlc_instance=_FakeInstance())
    player._media_player = Mock()
    player._media_player.has_vout.return_value = 1
    player._media_player.video_get_track.return_value = 1
    player._media_player.get_time.return_value = 4000
    player._media_player.get_state.return_value = (
        vlc.State.Playing if playing else vlc.State.Paused
    )

    player.load_video(
        MediaInput(
            uri=URI,
            is_live=False,
            is_audio_only=False,
            size=(640, 360),
            video=Video(uri=URI, **video),
        )
    )

    return player


def _enabled(player):
    return [
        c.args[1]
        for c in player._media_player.video_set_adjust_int.mock_calls
        if c.args[0] == ADJUST.Enable
    ]


def _floats(player):
    return dict(c.args for c in player._media_player.video_set_adjust_float.mock_calls)


def _restarted(player):
    return [
        c
        for c in player._media_player.mock_calls
        if c[0] in {"video_set_track", "set_time"}
    ]


class TestOnAVlcPlayer:
    def test_a_picture_as_it_is_tells_vlc_nothing(self, core):
        player = _loaded(_GlPlayer)

        assert core == []
        player._media_player.video_set_adjust_int.assert_not_called()
        player._media_player.video_set_adjust_float.assert_not_called()

    def test_adjust_goes_on_as_it_opens(self, core):
        player = _loaded(picture=VideoPicture(gamma=50))

        assert core == [("video-filter", "")]
        assert _enabled(player) == [1]
        assert _floats(player)[ADJUST.Gamma] == 8**0.5

    def test_on_the_gpu_a_pass_goes_in_front(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(gamma=50))

        assert core == [("video-filter", "croppadd")]
        assert _enabled(player) == [1]

    def test_with_a_transform_that_is_in_front_instead(self, core):
        _loaded(
            _GpuPlayer, picture=VideoPicture(gamma=50), transform=VideoTransform.VFLIP
        )

        assert core == [("video-filter", "transform{type='vflip'}")]

    def test_put_back_as_it_was_adjust_comes_off(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(gamma=50))
        core.clear()

        player.set_picture(VideoPicture())

        # libvlc takes off only an adjust that's there, and sends the rest on
        assert core == [("video-filter", "adjust")]
        assert _enabled(player) == [1, 0]

    def test_a_value_changed_is_a_value_sent(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(gamma=50))
        core.clear()

        player.set_picture(VideoPicture(gamma=20))

        assert core == []
        assert _enabled(player) == [1]
        assert _floats(player)[ADJUST.Gamma] == 8**0.2

    def test_it_is_kept_for_the_next_load(self, core):
        player = _loaded(_GpuPlayer)

        player.set_picture(VideoPicture(brightness=30))

        assert player.media_input.video.picture == VideoPicture(brightness=30)

    def test_the_output_that_comes_up_gets_it_again(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(gamma=50))
        core.clear()

        player._reapply_to_output()

        assert core == [("video-filter", "croppadd")]
        assert _enabled(player) == [1, 1]

    def test_one_put_back_meanwhile_is_put_back_there_too(self, core):
        """Reset with the video track off: the output VLC kept, and gives
        back as the track is on again, still has the old chain."""

        player = _loaded(_GpuPlayer, picture=VideoPicture(gamma=50))
        player.set_picture(VideoPicture())
        core.clear()
        player._media_player.reset_mock()

        player._reapply_to_output()

        assert core == [("video-filter", "adjust")]
        assert _enabled(player) == [0]

    def test_a_transform_is_the_players_own_filter(self, core):
        """Not the instance's: no process of its own for it."""

        _loaded(transform=VideoTransform.ROTATE_90)

        assert core == [("video-filter", "transform{type='90'}:adjust")]

    def test_turned_as_it_plays(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(invert=True))
        core.clear()

        player.set_transform(VideoTransform.HFLIP)

        assert core == [("video-filter", "transform{type='hflip'}:invert:adjust")]
        assert player.media_input.video.transform == VideoTransform.HFLIP

    @pytest.mark.parametrize(
        ("was", "now", "is_waited"),
        [
            (VideoTransform.NONE, VideoTransform.ROTATE_90, True),
            (VideoTransform.TRANSPOSE, VideoTransform.HFLIP, True),
            # the same shape: placed as it was
            (VideoTransform.NONE, VideoTransform.HFLIP, False),
            (VideoTransform.ROTATE_90, VideoTransform.ANTITRANSPOSE, False),
        ],
    )
    def test_in_its_own_window_the_view_waits_for_a_turn_on_its_side(
        self, core, monkeypatch, was, now, is_waited
    ):
        """VLC places it by the format it has as the view comes: the turned
        one comes with the next pictures."""

        waits = []
        monkeypatch.setattr(
            VlcPlayerBase,
            "_wait_for_pictures",
            lambda _self, counts=1: waits.append(counts),
        )
        player = _loaded(_OwnWindowPlayer, transform=was)

        player.set_transform(now)

        assert bool(waits) is is_waited

    def test_paused_it_waits_no_pictures(self, core, monkeypatch):
        """None come: the output takes the still one again at once."""

        waits = []
        monkeypatch.setattr(
            VlcPlayerBase, "_wait_for_pictures", lambda _self, counts=1: waits.append(1)
        )
        slept = []
        monkeypatch.setattr(player_base_module, "sleep", slept.append)
        player = _loaded(_OwnWindowPlayer, playing=False)

        player.set_transform(VideoTransform.ROTATE_90)

        assert waits == []
        assert slept == [player_base_module.PAUSED_TURN_WAIT_S]

    def test_its_video_changed_before_it_is_told_it_still_waits(
        self, core, monkeypatch
    ):
        """On a single process the media input's video is the cell's own."""

        waits = []
        monkeypatch.setattr(
            VlcPlayerBase, "_wait_for_pictures", lambda _self, counts=1: waits.append(1)
        )
        player = _loaded(_OwnWindowPlayer)
        player.media_input.video.transform = VideoTransform.ROTATE_90

        player.set_transform(VideoTransform.ROTATE_90)

        assert waits == [1]

    def test_turned_back_the_transform_comes_off(self, core):
        player = _loaded(transform=VideoTransform.VFLIP)
        core.clear()

        player.set_transform(VideoTransform.NONE)

        assert core == [("video-filter", "adjust")]

    def test_the_users_own_filters_stay_in_front_of_a_turn(self, core, monkeypatch):
        monkeypatch.setattr(core_vars, "get_string", lambda _player, _name: "sharpen")
        player = _loaded()
        core.clear()

        player.set_transform(VideoTransform.ROTATE_180)

        assert core == [("video-filter", "sharpen:transform{type='180'}:adjust")]

    def test_an_output_of_a_picture_never_changed_is_left_alone(self, core):
        player = _loaded(_GpuPlayer)

        player._reapply_to_output()

        assert core == []
        player._media_player.video_set_adjust_int.assert_not_called()


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(VlcPlayerBase, "_displayed_pictures", lambda _self: None)


class TestOnVlcsOpenGlOutput:
    def test_opened_with_a_filter_on_the_cpu_it_takes_the_cpus_pictures(self, core):
        player = _loaded(_GlPlayer, picture=VideoPicture(gamma=50))

        assert core[0] == ("glconv", "none")
        assert _restarted(player) == []

    def test_a_transform_takes_the_cpus_pictures_too(self, core):
        """Today's Flip crashed Intel's VAAPI driver: 3 runs of 4, 9 videos."""

        _loaded(_GlPlayer, transform=VideoTransform.HFLIP)

        assert core[0] == ("glconv", "none")

    def test_a_turn_while_it_plays_opens_its_output_anew(self, core, no_wait):
        player = _loaded(_GlPlayer)

        player.set_transform(VideoTransform.ROTATE_90)

        assert core[0] == ("glconv", "none")
        assert [c[0] for c in _restarted(player)] == [
            "video_set_track",
            "video_set_track",
            "set_time",
        ]

    def test_opened_with_none_it_takes_the_gpus(self, core):
        player = _loaded(_GlPlayer, picture=VideoPicture(gamma=50))
        core.clear()

        player.media_input.video.picture = VideoPicture()
        player.load_video(player.media_input)

        assert core[0] == ("glconv", "any")

    def test_while_it_plays_its_output_is_opened_anew(self, core, no_wait):
        player = _loaded(_GlPlayer)

        player.set_picture(VideoPicture(gamma=50))

        assert core == [("glconv", "none"), ("video-filter", "croppadd:adjust")]
        # not sent to the output open, which takes the GPU's pictures
        assert _enabled(player) == []
        assert _restarted(player) == [
            call.video_set_track(-1),
            call.video_set_track(1),
            call.set_time(4000),
        ]

    def test_the_output_opened_anew_gets_the_chain(self, core, no_wait):
        player = _loaded(_GlPlayer)
        player.set_picture(VideoPicture(gamma=50))
        core.clear()

        player._reapply_to_output()

        assert core == [("video-filter", "croppadd")]
        assert _enabled(player) == [1]

    def test_only_once(self, core, no_wait):
        player = _loaded(_GlPlayer)
        player.set_picture(VideoPicture(gamma=50))
        player._media_player.reset_mock()

        player.set_picture(VideoPicture(brightness=20))
        player.set_picture(VideoPicture())
        player.set_picture(VideoPicture(hue=20))

        assert _restarted(player) == []

    def test_paused_it_waits_until_it_plays(self, core, no_wait):
        """An output opened while paused takes no snapshot until it plays."""

        player = _loaded(_GlPlayer, playing=False)

        player.set_picture(VideoPicture(gamma=50))

        assert _restarted(player) == []
        # the paused picture gets it as it is
        assert _enabled(player) == [1]

        player.set_pause(False)

        assert _restarted(player) == [
            call.video_set_track(-1),
            call.video_set_track(1),
            call.set_time(4000),
        ]

    def test_a_live_stream_is_not_sought(self, core, no_wait):
        player = _loaded(_GlPlayer)
        player.media_input.is_live = True

        player.set_picture(VideoPicture(gamma=50))

        assert _restarted(player) == [call.video_set_track(-1), call.video_set_track(1)]

    def test_it_waits_for_pictures_from_the_output_opened(self, core, monkeypatch):
        shown = iter([10, 10, 11, 13])
        monkeypatch.setattr(
            VlcPlayerBase, "_displayed_pictures", lambda _self: next(shown)
        )
        monkeypatch.setattr(player_base_module, "sleep", lambda _s: None)
        player = _loaded(_GlPlayer)

        player.set_picture(VideoPicture(gamma=50))

        assert next(shown, None) is None


def _block(has_video=True, is_initialized=True):
    block = mock_block_parts(Mock(spec=VideoBlock))
    block.video_params = Video(uri=URI)
    block.video_tracks = [0] if has_video else []
    block.is_video_initialized = is_initialized
    block.video_driver = Mock()
    block.marks = Mock()
    block.set_picture = partial(VideoBlock.set_picture, block)
    return block


class TestOnACell:
    def test_it_is_changed_as_it_plays(self):
        block = _block()

        block.set_picture(VideoPicture(gamma=10))

        assert block.video_params.picture == VideoPicture(gamma=10)
        block.video_driver.set_picture.assert_called_once_with(VideoPicture(gamma=10))

    @pytest.mark.parametrize(
        ("has_video", "is_initialized"), [(False, True), (True, False)]
    )
    def test_kept_for_when_it_plays(self, has_video, is_initialized):
        block = _block(has_video=has_video, is_initialized=is_initialized)

        block.set_picture(VideoPicture(gamma=10))

        assert block.video_params.picture == VideoPicture(gamma=10)
        block.video_driver.set_picture.assert_not_called()

    def test_the_same_again_is_nothing(self):
        block = _block()

        block.set_picture(VideoPicture())

        block.video_driver.set_picture.assert_not_called()


class TestTheEffects:
    def test_none_on_to_start_with(self):
        picture = VideoPicture()

        assert not picture.has_effects
        assert not picture.is_changed

    @pytest.mark.parametrize("effect", EFFECT_FIELDS)
    def test_any_on_is_a_change(self, effect):
        picture = VideoPicture(**{effect: True})

        assert picture.has_effects
        assert picture.is_changed
        assert not picture.is_adjusted

    def test_an_amount_alone_is_no_change(self):
        """Kept while its effect is off, for when it's on again."""

        assert not VideoPicture(sepia_amount=90, posterize_levels=3).is_changed

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("sepia_amount", 0),
            ("sharpen_amount", 101),
            ("posterize_levels", 1),
            ("posterize_levels", 17),
        ],
    )
    def test_amounts_stay_on_their_scale(self, field, value):
        with pytest.raises(ValidationError):
            VideoPicture(**{field: value})

    def test_grayscale_takes_all_of_the_colour(self):
        assert VideoPicture(grayscale=True, saturation=40).saturation_shown == -100
        assert VideoPicture(saturation=40).saturation_shown == 40

    def test_grains_variance(self):
        assert grain_variance(VideoPicture(grain_amount=100)) == 10
        assert grain_variance(VideoPicture()) == 5

    def test_sharpen_strength(self):
        assert VideoPicture(sharpen_amount=100).sharpen_strength == SHARPEN_MAX
        assert VideoPicture(sharpen_amount=50).sharpen_strength == SHARPEN_MAX / 2

    def test_a_playlist_keeps_them(self):
        picture = VideoPicture(invert=True, sepia=True, sepia_amount=80)
        video = Video(uri=URI, picture=picture)

        read = Playlist.parse(Playlist(videos=[video]).dumps())

        assert read.videos[0].picture == picture


class TestEffectsInVlc:
    def test_each_is_vlcs_own_filter(self):
        picture = VideoPicture(
            sharpen=True,
            sharpen_amount=100,
            sepia=True,
            sepia_amount=50,
            posterize=True,
            posterize_levels=4,
            invert=True,
            grain=True,
        )

        assert effect_filters(picture) == (
            "sharpen{sigma=0.25}",
            "sepia{intensity=128}",
            "posterize{level=4}",
            "invert",
            "grain{variance=5}",
        )

    def test_after_the_transform(self):
        chain = filter_chain(VideoTransform.HFLIP, VideoPicture(invert=True), True)

        assert chain == ("transform{type='hflip'}", "invert")

    def test_on_the_cpu_already_no_pass_in_front(self):
        chain = filter_chain(
            VideoTransform.NONE, VideoPicture(invert=True, gamma=5), True
        )

        assert chain == ("invert",)

    def test_grayscale_is_adjusts_saturation(self):
        picture = VideoPicture(grayscale=True, saturation=50)

        assert uses_adjust(picture)
        assert dict(adjust_values(picture))[ADJUST.Saturation] == 0
        assert filter_chain(VideoTransform.NONE, picture, True) == ("croppadd",)

    def test_with_sepia_grayscale_is_left_to_it(self):
        """Its picture is grey already, tinted: adjust would take the tint."""

        picture = VideoPicture(grayscale=True, sepia=True)

        assert not uses_adjust(picture)
        assert dict(adjust_values(picture))[ADJUST.Saturation] == 1


class TestEffectsOnAVlcPlayer:
    def test_an_effect_alone_leaves_adjust_off(self, core):
        player = _loaded(_GpuPlayer)

        player.set_picture(VideoPicture(invert=True))

        # adjust put on, then taken off, which sends the chain to the outputs
        assert core == [("video-filter", "invert:adjust")]
        assert _enabled(player) == [0]

    def test_an_amount_changed_is_the_chain_sent_again(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(sepia=True))
        core.clear()

        player.set_picture(VideoPicture(sepia=True, sepia_amount=100))

        assert core == [("video-filter", "sepia{intensity=255}:adjust")]

    def test_grains_strength_set_on_the_player_before_the_chain(self, core):
        """grain reads it only from what it inherits, as it opens."""

        player = _loaded(_GpuPlayer)

        player.set_picture(VideoPicture(grain=True, grain_amount=30))

        assert core == [
            ("grain-variance", 3.0),
            ("video-filter", "grain{variance=3}:adjust"),
        ]

    def test_a_new_strength_opens_grain_again(self, core):
        player = _loaded(_GpuPlayer, picture=VideoPicture(grain=True))
        core.clear()

        player.set_picture(VideoPicture(grain=True, grain_amount=100))

        assert core == [
            ("grain-variance", 10.0),
            ("video-filter", "grain{variance=10}:adjust"),
        ]

    def test_on_the_opengl_output_it_takes_the_cpus_pictures(self, core, no_wait):
        player = _loaded(_GlPlayer)

        player.set_picture(VideoPicture(posterize=True))

        assert core[0] == ("glconv", "none")
        assert _restarted(player)


class TestTheUsersOwnFilters:
    def test_a_chain_split_between_filters_only(self):
        assert listed_filters("sharpen:logo{file='C:/a.png'}:transform{type='90'}") == (
            "sharpen",
            "logo{file='C:/a.png'}",
            "transform{type='90'}",
        )
        assert listed_filters("") == ()

    def test_ours_are_not_the_users(self):
        started = ("sharpen", "transform{type='90'}", "adjust", "croppadd")

        assert users_own_filters(started) == ("sharpen",)

    def test_kept_in_front_of_ours(self, core, monkeypatch):
        monkeypatch.setattr(core_vars, "get_string", lambda _player, name: "gradfun")
        player = _loaded(_GpuPlayer)

        player.set_picture(VideoPicture(invert=True))
        assert core[-1] == ("video-filter", "gradfun:invert:adjust")

        core.clear()
        player.set_picture(VideoPicture())
        assert core[-1] == ("video-filter", "gradfun:adjust")
        assert player._picture_told == (("gradfun",), False)


class TestEffectsInMpv:
    def test_grayscale_is_saturation_at_its_lowest(self):
        assert properties(VideoPicture(grayscale=True))["saturation"] == -100

    def test_grayscale_leaves_sepias_tint(self):
        assert VideoPicture(grayscale=True, sepia=True).saturation_shown == 0

    def test_with_an_effect_on_mpvs_own_are_left_at_0(self):
        picture = VideoPicture(invert=True, brightness=30, hue=20, gamma=10)

        assert set(properties(picture).values()) == {0}

    def test_with_an_effect_on_the_shader_adjusts_after_it(self):
        """As VLC: brighter is brighter with invert on."""

        text = shader(VideoPicture(invert=True, brightness=30, contrast=-20))

        assert text.index("1.0 - c.rgb") < text.index("float y = dot")
        assert "(y - 0.5) * 0.8 + 0.5 + 0.3" in text

    def test_hue_and_saturation_turn_and_scale_the_colour(self):
        text = shader(VideoPicture(sepia=True, saturation=-50, hue=50))

        # 90 degrees, half the colour
        assert "float u2 = u * 0.0 + v * 0.5;" in text
        assert "float v2 = v * 0.0 - u * 0.5;" in text

    def test_grayscale_with_another_effect_is_in_the_shader(self):
        text = shader(VideoPicture(grayscale=True, invert=True))

        assert "float u2 = u * 0.0 + v * 0.0;" in text

    def test_grain_in_the_shader_as_strong_as_vlcs(self):
        text = shader(VideoPicture(grain=True, grain_amount=100))

        assert "* random" in text
        assert "c.rgb = clamp(c.rgb + 0.055 * noise, 0.0, 1.0);" in text
        # by the square root, as VLC's variance
        assert "0.0275 * noise" in shader(VideoPicture(grain=True, grain_amount=25))

    def test_grain_on_the_software_renderer_after_the_rest(self):
        chain = lavfi_filter(
            VideoPicture(grain=True, grain_amount=25, invert=True),
            lambda _names: True,
        )

        assert chain == "lavfi=[negate,noise=c0s=4:c0f=t]"

    def test_no_adjusting_in_the_shader_for_none(self):
        assert "float y = dot" not in shader(VideoPicture(invert=True))

    def test_the_shader_has_only_the_effects_on(self):
        text = shader(VideoPicture(invert=True, posterize=True, posterize_levels=4))

        assert text.startswith("//!HOOK MAIN")
        assert "1.0 - c.rgb" in text
        assert "floor(c.rgb * 4.0), 3.0) / 3.0" in text
        assert "around" not in text
        assert "blue" not in text

    def test_no_shader_for_grayscale_alone(self):
        assert shader(VideoPicture(grayscale=True)) is None
        assert shader(VideoPicture()) is None

    def test_the_software_renderers_filters_in_order(self):
        """The effects, then the adjustments, as VLC."""

        picture = VideoPicture(
            sharpen=True,
            sepia=True,
            posterize=True,
            posterize_levels=2,
            invert=True,
            saturation=-50,
            hue=10,
        )

        chain = lavfi_filter(picture, lambda _names: True)

        names = ["unsharp=", "lutyuv=", "lutrgb=", "negate,", "eq=", "hue="]
        places = [chain.index(name) for name in names]
        assert places == sorted(places)

    def test_the_software_renderers_grayscale_comes_after_too(self):
        chain = lavfi_filter(
            VideoPicture(grayscale=True, invert=True), lambda _names: True
        )

        assert chain.startswith(
            "lavfi=[negate,eq=brightness=0:contrast=1:saturation=0:"
        )

    def test_the_software_renderers_grayscale_leaves_sepia_alone(self):
        chain = lavfi_filter(
            VideoPicture(grayscale=True, sepia=True), lambda _names: True
        )

        assert "eq" not in chain

    def test_what_a_small_libmpv_cant_do(self):
        small = {"lutyuv", "lutrgb", "negate"}

        assert unavailable_fields(lambda names: set(names) <= small) == {
            "hue",
            "sharpen",
            "grain",
        }
        assert unavailable_fields(lambda _names: True) == frozenset()

    def test_with_neither_eq_nor_lutyuv_no_adjusting(self):
        smaller = {"lutrgb", "negate"}

        assert unavailable_fields(lambda names: set(names) <= smaller) == {
            "brightness",
            "contrast",
            "saturation",
            "hue",
            "gamma",
            "grayscale",
            "sepia",
            "sharpen",
            "grain",
        }


def _turnable_block(transform=VideoTransform.NONE, initialized=True, **video):
    block = Mock(spec=VideoBlock)
    block.video_params = Video(uri=URI, transform=transform, **video)
    block.is_video_initialized = initialized
    block.is_live = False
    block.video_tracks = [0] if initialized else []
    block.video_driver = Mock()
    mock_block_parts(block)
    for name in ("set_transform", "send_transform"):
        setattr(block, name, partial(getattr(VideoBlock, name), block))
    return block


class TestATurnOnTheBlock:
    def test_turned_as_it_plays(self):
        block = _turnable_block()

        block.set_transform(VideoTransform.ROTATE_90)

        block.video_driver.set_transform.assert_called_once_with(
            VideoTransform.ROTATE_90
        )
        block.reload.assert_not_called()
        assert block.video_params.transform == VideoTransform.ROTATE_90

    def test_the_same_again_tells_nothing(self):
        block = _turnable_block(VideoTransform.HFLIP)

        block.set_transform(VideoTransform.HFLIP)

        block.video_driver.set_transform.assert_not_called()

    def test_the_view_synced_to_is_worked_out_again(self):
        """As for a video opened: its shift is of the picture turned."""

        block = _turnable_block()

        block.set_transform(VideoTransform.ROTATE_90)

        block.view.follow_synced.assert_called_once()

    def test_one_loading_keeps_it_and_gets_it_once_up(self):
        block = _turnable_block(initialized=False)
        block.load = VideoLoad(transform=VideoTransform.NONE, picture=VideoPicture())
        opening_part_of(block)

        block.set_transform(VideoTransform.ROTATE_90)

        block.video_driver.set_transform.assert_not_called()
        assert block.video_params.transform == VideoTransform.ROTATE_90

        block.is_video_initialized = True
        block.video_tracks = [0]
        block.opening._send_picture_changed_while_opening()

        block.video_driver.set_transform.assert_called_once_with(
            VideoTransform.ROTATE_90
        )

    def test_opened_with_it_none_is_sent(self):
        block = _turnable_block(VideoTransform.HFLIP)
        block.load = VideoLoad(transform=VideoTransform.HFLIP, picture=VideoPicture())
        opening_part_of(block)

        block.opening._send_picture_changed_while_opening()

        block.video_driver.set_transform.assert_not_called()

    def test_a_paused_live_stream_is_opened_again(self):
        """Stopped, with the picture it paused on over it, of the old shape."""

        block = _turnable_block(playback_state=VideoInitialState.PAUSED)
        block.is_live = True

        block.set_transform(VideoTransform.ROTATE_90)

        block.reload.assert_called_once()
        block.video_driver.set_transform.assert_not_called()

    def test_a_snapshot_puts_its_turn_back(self):
        block = _turnable_block(VideoTransform.ROTATE_90)
        block._default_title = "a"
        block._take_snapshot_params = partial(VideoBlock._take_snapshot_params, block)

        VideoBlock.apply_snapshot(block, Video(uri=URI))

        block.video_driver.set_transform.assert_called_once_with(VideoTransform.NONE)
        block.reload.assert_not_called()


class TestAFloatOnThePlayer:
    def test_made_then_set_its_bits_in_the_low_four_bytes(self, monkeypatch):
        calls = []
        core = Mock()
        core.var_Create.side_effect = lambda *args: calls.append(args) or 0
        core.gp_var_set_float.side_effect = lambda *args: calls.append(args) or 0
        monkeypatch.setattr(core_vars, "_get_core", lambda: core)
        player = Mock(_as_parameter_=1234)

        assert core_vars.set_float(player, "grain-variance", 2.5)

        assert calls == [
            (1234, b"grain-variance", core_vars.VLC_VAR_FLOAT),
            # 2.5 as a float, 0x40200000
            (1234, b"grain-variance", core_vars.VLC_VAR_FLOAT, 0x40200000),
        ]

    def test_without_libvlccore_it_doesnt_take(self, monkeypatch):
        monkeypatch.setattr(core_vars, "_get_core", lambda: None)

        assert not core_vars.set_float(Mock(_as_parameter_=1), "x", 1.0)


def _vlc_adjusts_light(values: dict, value: float) -> float:
    """VLC 3's adjust on a value of the light (modules/video_filter/adjust.c)."""

    contrast = values[ADJUST.Contrast]
    moved = contrast * (value - 128) + 128 + (values[ADJUST.Brightness] - 1) * 255
    moved = min(max(moved, 0), 255)

    return 255 * (moved / 255) ** (1 / values[ADJUST.Gamma])


def _lut(expression: str, val: float, minval: float, maxval: float) -> float:
    """lutyuv's expression worked out for one value."""

    def clip(x, low, high):
        return min(max(x, low), high)

    def if_(condition, then, otherwise):
        return then if condition else otherwise

    # our own expression, of numbers alone
    return eval(
        expression.replace("if(", "if_("),
        {"clip": clip, "pow": pow, "if_": if_},
        {"val": val, "minval": minval, "maxval": maxval},
    )
