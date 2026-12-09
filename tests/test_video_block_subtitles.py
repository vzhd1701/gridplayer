"""Showing a video with subtitles, its own and ones kept in files."""

import logging

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication

from gridplayer.models.subtitle_selection import (
    SubtitleDisabled,
    SubtitleExternal,
    SubtitleLanguage,
    SubtitleTrackId,
)
from gridplayer.models.subtitle_style import SubtitleStyle
from gridplayer.models.video import Video
from gridplayer.mpv_player import abilities
from gridplayer.params.static import VideoInitialState
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.utils.media_libs import MediaLib
from gridplayer.vlc_player.static import DISABLED_TRACK, SubtitleTrack
from gridplayer.widgets import video_block_subtitles as subtitles_module
from gridplayer.widgets.video_block import VideoBlock
from gridplayer.widgets.video_block_subtitles import SubtitleControl
from gridplayer.widgets.video_frame_mpv import VideoFrameMpv
from gridplayer.widgets.video_frame_vlc_base import VideoFrameVLC


@pytest.fixture(scope="module", autouse=True)
def _qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    settings = Settings()
    real_settings = settings.settings

    settings.settings = QSettings(
        str(tmp_path / "test.ini"), QSettings.Format.IniFormat
    )

    yield

    settings.settings = real_settings


def _track(language=None):
    return SubtitleTrack(
        codec="Text subtitles with various tags",
        bitrate=0,
        language=language,
        description=None,
        encoding="UTF-8",
    )


def _file(tmp_path, name):
    file_path = tmp_path / name
    file_path.write_bytes(b"")

    return file_path


class _Driver:
    def __init__(self):
        self.slaves = []
        self.tracks_set = []
        self.times_set = []
        self.cur_subtitle_track_id = None
        self.external_subtitle_ids = ()
        self.default_subtitle_track_id = None

    def add_subtitle_slave(self, uri):
        self.slaves.append(uri)

    def set_subtitle_track(self, track_id):
        self.tracks_set.append(track_id)

    def set_time(self, seek_ms, aim=None):
        self.times_set.append(seek_ms)

    # sent again once it plays
    def set_subtitle_delay(self, delay_ms):
        pass

    def set_subtitle_style(self, style):
        pass


class _Block:
    """A block with its real subtitles part, and no player behind it."""

    is_local_file = VideoBlock.is_local_file
    driver_class = VideoFrameVLC

    def __init__(
        self,
        video_path,
        tracks=None,
        is_initialized=True,
        autodiscover=True,
        is_paused=False,
    ):
        self._log = logging.getLogger("test-block")

        self.video_params = Video(uri=video_path)
        self.video_params.is_external_subtitle_autodiscover = autodiscover
        self.video_params.playback_state = (
            VideoInitialState.PAUSED if is_paused else VideoInitialState.PLAYING
        )

        self.is_video_initialized = is_initialized

        self.video_driver = _Driver()
        self.video_driver.subtitle_tracks = (
            {0: _track("eng")} if tracks is None else tracks
        )

        self.is_live = False
        self.time = 4200

        self.reloads = 0

        self.subtitles = SubtitleControl(self)

    def reload(self):
        self.reloads += 1


def _block(tmp_path, **kwargs):
    return _Block(_file(tmp_path, "Movie.mkv"), **kwargs)


def _attached(block, file_path, track_id, language=None):
    """The state a block is in once a file has been opened with it."""

    block.video_params.external_subtitles = [
        *block.video_params.external_subtitles,
        file_path,
    ]
    block.subtitles._attached_files = [*block.subtitles._attached_files, file_path]
    block.video_driver.subtitle_tracks = {
        **block.video_driver.subtitle_tracks,
        track_id: _track(language or str(file_path.with_suffix(""))),
    }
    block.video_driver.external_subtitle_ids = (
        *block.video_driver.external_subtitle_ids,
        track_id,
    )


class TestRememberingWhichSubtitleWasPicked:
    def test_switching_them_off_is_remembered_as_off(self, tmp_path):
        block = _block(tmp_path)

        block.subtitles.disable()

        assert block.video_params.subtitle_selection == SubtitleDisabled()
        assert block.video_driver.tracks_set == [DISABLED_TRACK]

    def test_a_track_with_a_language_of_its_own_is_remembered_by_it(self, tmp_path):
        block = _block(tmp_path, tracks={0: _track("eng"), 1: _track("jpn")})

        block.subtitles.set_track(1)

        assert block.video_params.subtitle_selection == SubtitleLanguage(tag="jpn")

    def test_one_of_two_in_the_same_language_is_remembered_by_number(self, tmp_path):
        """A language that picks out two tracks picks out neither."""

        block = _block(tmp_path, tracks={0: _track("eng"), 1: _track("eng")})

        block.subtitles.set_track(1)

        assert block.video_params.subtitle_selection == SubtitleTrackId(
            id=1, position=1
        )

    def test_a_track_with_no_language_is_remembered_by_number(self, tmp_path):
        block = _block(tmp_path, tracks={0: _track(None), 1: _track(None)})

        block.subtitles.set_track(1)

        assert block.video_params.subtitle_selection == SubtitleTrackId(
            id=1, position=1
        )

    def test_a_track_out_of_a_file_is_remembered_by_the_file(self, tmp_path):
        block = _block(tmp_path)
        subtitles = _file(tmp_path, "Movie.ja.srt")

        _attached(block, subtitles, track_id=1)

        block.subtitles.set_track(1)

        selection = block.video_params.subtitle_selection

        assert selection == SubtitleExternal(file=subtitles, track=0)

    def test_a_file_is_never_remembered_by_the_language_libvlc_invented(self, tmp_path):
        """libVLC writes the file's own name where a language belongs."""

        block = _block(tmp_path)
        subtitles = _file(tmp_path, "Movie.ja.srt")

        _attached(block, subtitles, track_id=1)

        assert block.subtitles.language_key(1) is None


class TestFilesKeptBesideTheVideo:
    def test_the_ones_named_after_it_are_offered(self, tmp_path):
        block = _block(tmp_path)
        _file(tmp_path, "Movie.en.srt")

        assert [path.name for path in block.subtitles.offered_files] == ["Movie.en.srt"]

    def test_nothing_is_offered_where_looking_was_turned_off(self, tmp_path):
        block = _block(tmp_path, autodiscover=False)
        _file(tmp_path, "Movie.en.srt")

        assert block.subtitles.offered_files == []

    def test_picking_one_hands_it_over_without_a_reload(self, tmp_path):
        """Which is what sets this apart from an audio file."""

        block = _block(tmp_path)
        block.subtitles._attached_files = []
        subtitles = _file(tmp_path, "Movie.en.srt")

        block.subtitles.show_external(str(subtitles))

        assert block.video_driver.slaves == [subtitles.as_uri()]
        assert block.reloads == 0

    def test_picking_one_is_what_chooses_it(self, tmp_path):
        block = _block(tmp_path)
        block.subtitles._attached_files = []
        subtitles = _file(tmp_path, "Movie.en.srt")

        block.subtitles.show_external(str(subtitles))

        assert block.video_params.subtitle_selection == SubtitleExternal(
            file=subtitles, track=0
        )

    @staticmethod
    def _picked_and_in(block, tmp_path):
        """A file picked on a playing video, and the track it brought, come
        in with the player still showing what it showed."""

        block.subtitles._attached_files = []
        subtitles = _file(tmp_path, "Movie.en.srt")
        block.subtitles.show_external(str(subtitles))
        block.video_driver.subtitle_tracks = {
            **block.video_driver.subtitle_tracks,
            1: _track(str(subtitles.with_suffix(""))),
        }
        block.video_driver.external_subtitle_ids = (1,)
        block.video_driver.cur_subtitle_track_id = DISABLED_TRACK

        block.subtitles.tracks_changed()

    def test_its_track_is_put_on_once_it_comes(self, tmp_path):
        """Which the player leaves to the block: one in a process of its own
        has the pick it loaded with."""

        block = _block(tmp_path)

        self._picked_and_in(block, tmp_path)

        assert block.video_driver.tracks_set == [1]

    def test_the_first_after_a_load_is_put_in_view(self, tmp_path):
        """A load leaves what comes in to go on without a seek."""

        block = _block(tmp_path)
        block.subtitles.load_finished()

        self._picked_and_in(block, tmp_path)

        assert block.video_driver.tracks_set[-1] == 1
        assert block.video_driver.times_set == [block.time]

    def test_one_already_on_is_only_switched_back_to(self, tmp_path):
        block = _block(tmp_path)
        subtitles = _file(tmp_path, "Movie.en.srt")

        _attached(block, subtitles, track_id=1)
        block.video_driver.slaves.clear()

        block.subtitles.show_external(str(subtitles))

        assert block.video_driver.slaves == []
        assert block.video_driver.tracks_set == [1]

    def test_taking_them_away_costs_a_reload(self, tmp_path):
        """libVLC has no way to give a file back."""

        block = _block(tmp_path)
        subtitles = _file(tmp_path, "Movie.en.srt")

        _attached(block, subtitles, track_id=1)
        block.video_params.subtitle_selection = SubtitleExternal(file=subtitles)

        block.subtitles.remove_external()

        assert block.reloads == 1
        assert block.video_params.external_subtitles == []
        assert block.video_params.subtitle_selection == SubtitleDisabled()

    def test_a_file_that_is_gone_is_let_go_of(self, tmp_path):
        block = _block(tmp_path)
        subtitles = tmp_path / "Moved.srt"

        block.video_params.external_subtitles = [subtitles]
        block.video_params.subtitle_selection = SubtitleExternal(file=subtitles)

        block.subtitles._forget_files_that_are_gone()

        assert block.video_params.subtitle_selection == SubtitleDisabled()
        # the file keeps its place, in case whatever moved it moves it back
        assert block.video_params.external_subtitles == [subtitles]

    def test_which_file_a_track_came_from_is_read_off_its_name(self, tmp_path):
        block = _block(tmp_path)

        first = _file(tmp_path, "Movie.en.srt")
        second = _file(tmp_path, "Movie.ja.srt")

        # libVLC hands them back in the order they were attached, naming
        # each after its own file -- but with the names crossed over here,
        # to show the name is what is being read rather than the order
        _attached(block, first, track_id=1, language="C:\\films\\Movie.ja")
        _attached(block, second, track_id=2, language="C:\\films\\Movie.en")

        assert block.subtitles.external_tracks == {1: second, 2: first}

    def test_one_file_can_bring_several_tracks(self, tmp_path):
        """A VobSub index off a DVD routinely carries a dozen languages."""

        block = _block(tmp_path)
        vobsub = _file(tmp_path, "Movie.idx")

        _attached(block, vobsub, track_id=1, language="en")
        _attached(block, vobsub, track_id=2, language="de")

        assert block.subtitles.external_tracks == {1: vobsub, 2: vobsub}
        assert block.subtitles.number_in_file(1, vobsub) == 0
        assert block.subtitles.number_in_file(2, vobsub) == 1

    def test_which_of_them_was_picked_is_part_of_the_choice(self, tmp_path):
        """Or the video comes back on the first of them after every reload."""

        block = _block(tmp_path)
        vobsub = _file(tmp_path, "Movie.idx")

        _attached(block, vobsub, track_id=1, language="en")
        _attached(block, vobsub, track_id=2, language="de")

        block.subtitles.set_track(2)

        assert block.video_params.subtitle_selection == SubtitleExternal(
            file=vobsub, track=1
        )

    def test_a_track_of_such_a_file_is_named_by_its_language(self, tmp_path):
        block = _block(tmp_path)
        vobsub = _file(tmp_path, "Movie.idx")

        _attached(block, vobsub, track_id=1, language="de")

        assert block.subtitles.external_track_name(1) == "German"

    def test_a_file_with_one_track_says_nothing_beyond_its_own_name(self, tmp_path):
        """libVLC puts the file's name where the language belongs."""

        block = _block(tmp_path)
        subtitles = _file(tmp_path, "Movie.en.srt")

        _attached(block, subtitles, track_id=1)

        assert block.subtitles.external_track_name(1) is None

    def test_a_name_that_answers_to_nothing_falls_back_on_the_order(self, tmp_path):
        block = _block(tmp_path)

        first = _file(tmp_path, "Movie.en.srt")
        second = _file(tmp_path, "Movie.ja.srt")

        _attached(block, first, track_id=1, language="something else")
        _attached(block, second, track_id=2, language="something else again")

        assert block.subtitles.external_tracks == {1: first, 2: second}


class TestPuttingTheSettingsIntoEffect:
    def test_a_video_part_way_through_a_load_settles_it_itself(self, tmp_path):
        block = _block(tmp_path, is_initialized=False)

        block.subtitles.set_track(1)

        assert block.video_driver.tracks_set == []
        assert block.video_params.subtitle_selection == SubtitleTrackId(id=1)

    @pytest.mark.parametrize("is_paused", [True, False])
    def test_the_line_already_on_screen_is_put_through_again(self, tmp_path, is_paused):
        """Or a track switched to mid-line shows nothing until the next one.

        Playing or paused makes no difference: VLC draws a subtitle as the
        packet carrying it goes past, and for the line already up that
        packet went past while another track was selected.
        """

        block = _block(tmp_path, is_paused=is_paused)

        block.subtitles.set_track(0)

        assert block.video_driver.times_set == [4200]

    def test_a_driver_that_shows_it_at_once_isnt_made_to_seek(self, tmp_path):
        block = _block(tmp_path)
        block.driver_class = VideoFrameMpv

        block.subtitles.set_track(0)

        assert block.video_driver.times_set == []

    def test_a_live_stream_has_nothing_to_seek_in(self, tmp_path):
        block = _block(tmp_path)
        block.is_live = True

        block.subtitles.set_track(0)

        assert block.video_driver.times_set == []


class TestFormatsThePlayerCantRead:
    """MPVKit's libmpv, on macOS, reads few subtitle formats."""

    @pytest.fixture(autouse=True)
    def _small_mpv(self, monkeypatch):
        monkeypatch.setattr(
            abilities,
            "_known",
            abilities.Abilities(frozenset({"yadif"}), frozenset({"srt", "ass"})),
        )

    def _picking(self, monkeypatch, tmp_path, names, media_lib=MediaLib.MPV):
        block = _block(tmp_path)
        block.video_driver.media_lib = media_lib
        block.parent = lambda: None

        picked = [str(_file(tmp_path, name)) for name in names]
        filters = []
        told = []
        monkeypatch.setattr(
            subtitles_module.QFileDialog,
            "getOpenFileNames",
            lambda *args: filters.append(args[3]) or (picked, ""),
        )
        monkeypatch.setattr(
            subtitles_module.QCustomMessageBox,
            "warning",
            lambda *args, **kwargs: told.append((args[2], kwargs["info"])),
        )

        block.subtitles.add_external_dialog()

        return block, filters[0], told

    def test_the_dialog_lists_only_what_it_reads(self, monkeypatch, tmp_path):
        _, files_filter, _ = self._picking(monkeypatch, tmp_path, [])

        listed = files_filter.split("(")[1].split(")")[0].split()
        # and those no one demuxer reads, which are left to try
        assert {"*.ass", "*.srt", "*.ssa"} <= set(listed)
        assert "*.idx" not in listed
        assert "*.smi" not in listed

    def test_one_picked_anyway_is_told_of_and_left_out(self, monkeypatch, tmp_path):
        block, _, told = self._picking(
            monkeypatch, tmp_path, ["Movie.srt", "Movie.idx"]
        )

        assert [path.name for path in block.video_params.external_subtitles] == [
            "Movie.srt"
        ]
        assert len(told) == 1
        assert "Movie.idx" in told[0][1]

    def test_vlc_reads_them_all(self, monkeypatch, tmp_path):
        block, files_filter, told = self._picking(
            monkeypatch, tmp_path, ["Movie.idx"], media_lib=MediaLib.VLC
        )

        assert "*.idx" in files_filter
        assert not told
        assert [path.name for path in block.video_params.external_subtitles] == [
            "Movie.idx"
        ]


class TestStyle:
    """The video's style, kept in its fields and sent to its player."""

    def test_sent_to_the_player_as_it_changes(self, tmp_path):
        block = _block(tmp_path)
        block.video_driver.styles = []
        block.video_driver.set_subtitle_style = block.video_driver.styles.append
        style = SubtitleStyle(bold=True, shadow_color="#112233")

        block.subtitles.set_style(style)
        block.subtitles.set_style(style.model_copy())

        assert block.video_driver.styles == [style]
        assert block.video_params.subtitle_bold is True
        assert block.video_params.subtitle_shadow_color == "#112233"

    def test_a_new_video_s_as_new_videos_has_it(self, tmp_path):
        PlaylistSettings().set("video_defaults/subtitle_size", 150)
        try:
            block = _block(tmp_path)
        finally:
            PlaylistSettings().clear()

        assert block.subtitles.style.size == 150

    def test_kept_on_one_not_playing_for_its_load(self, tmp_path):
        block = _block(tmp_path, is_initialized=False)
        block.video_driver.styles = []
        block.video_driver.set_subtitle_style = block.video_driver.styles.append

        block.subtitles.set_style(SubtitleStyle(bold=True))

        assert block.video_driver.styles == []
        assert block.subtitles.style == SubtitleStyle(bold=True)
