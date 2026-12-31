"""What is asked about a video in a window, its cell closed or gone on to another
by the time it is answered."""

import pytest

from gridplayer.dialogs.audio_delay import SetAudioDelayDialog
from gridplayer.dialogs.subtitle_delay import SetSubtitleDelayDialog
from gridplayer.models.media_list import ListItem
from gridplayer.models.video import Video
from gridplayer.params.static import VideoEndAction, VideoInitialState
from gridplayer.widgets.cell_phase import CellPhase
from tests.support.blocks import block_context, dummy_frame, stand_in_dialogs
from tests.support.files import touch


@pytest.fixture
def files(tmp_path):
    return touch(tmp_path, "a.mp4", "b.mp4")


@pytest.fixture
def make_block(files, make_video_block):
    """A cell whose windows answer as given, `meanwhile` done as they open."""

    def _make(meanwhile, **answers):
        dialogs = stand_in_dialogs(**answers)
        block = make_video_block(
            dummy_frame(length=60000), block_context(dialogs=dialogs)
        )
        block.set_video(
            Video(
                uri=files[0],
                playback_state=VideoInitialState.PAUSED,
                end_action=VideoEndAction.NEXT_FILE,
            )
        )

        for name, answer in answers.items():

            def ask(*_args, answer=answer, **_kwargs):
                meanwhile(block)
                return answer

            getattr(dialogs, name).side_effect = ask

        return block

    return _make


def _nothing(_block):
    pass


def _closed(block):
    # asked twice in one test
    if not block.is_closing:
        block.enter(CellPhase.CLOSING)


def _next(block):
    block.navigation.next()


class TestAName:
    def test_given(self, make_block):
        block = make_block(_nothing, ask_video_name=("Mine", (1, 2, 3)))

        block.rename()

        assert block.title == "Mine"

    @pytest.mark.parametrize("meanwhile", [_closed, _next])
    def test_not_given_to_another(self, make_block, files, meanwhile):
        block = make_block(meanwhile, ask_video_name=("Mine", (1, 2, 3)))

        block.rename()

        assert block.video_params.title is None

    def test_the_next_one_was_up(self, make_block, files):
        block = make_block(_next, ask_video_name=("Mine", (1, 2, 3)))

        block.rename()

        assert block.video_params.uri == files[1]


def test_an_item_given_a_new_link_is_the_same_video(make_block):
    # its list read again, as a channel provider's gives new ones each time
    def new_link(block):
        item = block.navigation.held_item.model_copy(update={"uri": "http://a/2.mp4"})
        block.navigation.held_item = item
        block.video_params.uri = item.uri

    block = make_block(new_link, ask_sync_offset=700)
    block.navigation.held_item = ListItem(uri=block.video_params.uri)

    block.sync.offset_dialog()

    assert block.video_params.sync_offset_ms == 700


@pytest.mark.parametrize("meanwhile", [_closed, _next])
class TestWhatIsTheVideosOwn:
    def test_its_sync_offset(self, make_block, meanwhile):
        block = make_block(meanwhile, ask_sync_offset=700)

        block.sync.offset_dialog()

        assert block.video_params.sync_offset_ms == 0

    def test_a_time_to_go_to(self, make_block, meanwhile):
        block = make_block(meanwhile, ask_timecode=30000)

        block.seek.to_timecode()

        assert block.time == 0

    def test_files_added(self, make_block, meanwhile, tmp_path):
        added = touch(tmp_path, "x.srt")
        block = make_block(meanwhile, ask_files=added)

        block.subtitles.add_external_dialog()
        block.audio.add_external_dialog()

        assert block.video_params.external_subtitles == []
        assert block.video_params.external_audio == []


def test_subtitles_added_once_stopped_are_kept_for_it(make_block, tmp_path):
    added = touch(tmp_path, "x.srt")
    block = make_block(lambda block: block.stop_playback(), ask_files=added)

    block.subtitles.add_external_dialog()

    assert block.video_params.external_subtitles == list(added)


class TestASettingOfTheCells:
    """It goes for whatever plays there."""

    def test_the_next_video_goes_by_it(self, make_block):
        block = make_block(_next, ask_fail_wait=9)

        block.recovery.fail_wait_dialog()

        assert block.video_params.list_fail_wait_sec == 9

    def test_not_one_that_has_closed(self, make_block):
        block = make_block(_closed, ask_fail_wait=9)

        block.recovery.fail_wait_dialog()

        assert block.video_params.list_fail_wait_sec != 9


class TestAtItsEnd:
    def test_held_in_its_cell_while_asked_about(self, make_block, files):
        held = []

        def ends(block):
            block.ending.reach()
            held.append(block.video_params.uri)

        block = make_block(ends, ask_video_name=("Mine", (1, 2, 3)))
        block.info_change.connect(held.append)

        block.rename()

        assert held == ["Paused at the start instead of “Play Next File”", files[0]]
        assert block.title == "Mine"
        assert block.is_paused

    def test_not_once_answered(self, make_block, files):
        block = make_block(_nothing, ask_video_name=("Mine", (1, 2, 3)))
        block.rename()

        block.ending.reach()

        assert block.video_params.uri == files[1]


@pytest.mark.parametrize(
    ("dialog_class", "field"),
    [
        (SetAudioDelayDialog, "audio_delay_ms"),
        (SetSubtitleDelayDialog, "subtitle_delay_ms"),
    ],
)
@pytest.mark.parametrize("button", ["accept", "reject"])
def test_a_delay_heard_as_it_is_set_is_not_the_next_ones(
    make_block, delete_after, dialog_class, field, button
):
    block = make_block(_nothing)
    dialog = delete_after(dialog_class.for_video_block(block))
    _next(block)
    # the one it has of its own
    setattr(block.video_params, field, 40)

    dialog.spinbox.setValue(250)
    getattr(dialog, button)()

    assert getattr(block.video_params, field) == 40
