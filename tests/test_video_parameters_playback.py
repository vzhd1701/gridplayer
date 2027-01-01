"""The Video Parameters window's Playback tab, with fake cells whose parts
set their video's params as VideoBlock's do: what it shows of the videos
picked, and what its controls do to them."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QFocusEvent, QKeyEvent, QValidator
from PyQt6.QtWidgets import QWidget

from gridplayer.dialogs.video_parameters_controls import (
    MIXED_TEXT,
    SLIDER_PAGE,
    PictureSlider,
    PictureValueBox,
    TimeValueBox,
    number_text,
    time_shift_text,
)
from gridplayer.dialogs.video_parameters_copy import (
    DEFAULT_COPY_GROUPS,
    FINISHED,
    LIST,
    SPEED,
)
from gridplayer.dialogs.video_parameters_playback import go_to_of, loop_time_txt
from gridplayer.models.bookmark import Bookmark
from gridplayer.models.video import Video
from gridplayer.params.static import (
    ListEndAction,
    NetworkRetryMode,
    SeekSyncMode,
    VideoEndAction,
    VideoInitialState,
)
from gridplayer.player.managers import video_parameters_playback as playback
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.video.step_sizes import seek_step_label
from gridplayer.widgets.video_block_ending import EndingControl
from gridplayer.widgets.video_block_loop import LoopControl
from tests.support.blocks import Cells, stand_in_dialogs
from tests.support.parameters_window import (
    ParametersCell,
    add_playback,
    close_parameters,
    parameters_manager,
    pick,
    player_window,
)

URI = "http://example.com/a.mp4"


class _Block(ParametersCell):
    """A cell playing a video: no picture, no sound, its playback parts
    fakes (add_playback)."""

    def __init__(self, parent: QWidget, rect, **playback):
        super().__init__(parent, rect, Video(uri=URI))
        add_playback(self, **playback)


def _manager(*kinds: dict):
    """The window opened on the Playback tab for the first of these cells,
    each made with what add_playback takes."""

    player = player_window()
    width = 1000 // len(kinds)
    blocks = Cells(
        [
            _Block(player, (width * n, 0, width, 400), **kind)
            for n, kind in enumerate(kinds)
        ]
    )
    manager = parameters_manager(
        blocks, lists={"make_list_for": Mock()}, menu={"fill_menu": Mock()}
    )
    manager.open_for_active("jump")
    return manager, blocks


@pytest.fixture
def files():
    manager, blocks = _manager(
        {"is_local": True, "chapters": ("Intro", "The chase", "End")},
        {"is_local": True},
        {"is_local": True},
    )
    yield manager, blocks
    close_parameters(manager)


@pytest.fixture
def mixed():
    """A file with chapters, a list, and a live stream."""

    manager, blocks = _manager(
        {"is_local": True, "chapters": ("Intro", "The chase")},
        {"is_list": True},
        {"is_live": True},
    )
    yield manager, blocks
    close_parameters(manager)


def _page(manager):
    return manager._window.playback_page


def _rates(blocks) -> list:
    return [block.video_params.rate for block in blocks]


def _synced(manager, blocks):
    """Speeds synced, as VideoBlocksManager.sync_rate does it: the others
    follow a speed set at once."""

    PlaylistSettings().set("playlist/rate_sync", True)
    for leader in blocks:
        leader.sync_rate.emit.side_effect = lambda rate, leader=leader: [
            block.follow_rate(rate) for block in blocks if block is not leader
        ]


def _shown(*widgets) -> list[bool]:
    return [not widget.isHidden() for widget in widgets]


class TestTheTab:
    def test_it_is_the_first(self, files):
        manager, _ = files
        window = manager._window

        assert [tab.text() for tab in window.tabs.buttons] == [
            "Playback",
            "Video",
            "Audio",
            "Subtitles",
        ]
        assert window.tabs.current_index() == 0
        assert [pill.text() for pill in window.playback_pages.links] == [
            "Jump",
            "Speed",
            "Loop",
            "Source",
            "Network Stream",
        ]

    def test_no_two_rows_in_one_place(self, files):
        manager, _ = files
        page = _page(manager)

        for card in page.cards:
            grid = card.grid
            places = [grid.getItemPosition(i)[:2] for i in range(grid.count())]
            # the label's column and the controls' after it, each row once
            assert len(places) == len(set(places)), card

    def test_make_list_for_one_video_alone(self, files):
        manager, blocks = files
        page = _page(manager)

        assert _shown(page.list_label, page.make_list_button) == [True, True]
        assert page.make_list_button.isEnabled()
        page.make_list_button.click()

        # asked over the Parameters window
        manager._app.lists.make_list_for.assert_called_once_with(
            blocks[0], parent=manager._window
        )

        pick(manager, blocks[0], blocks[1])
        assert not page.make_list_button.isEnabled()

    def test_no_make_list_for_a_list(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, blocks[1])

        assert _shown(page.make_list_button, page.leave_list_button) == [False, True]

    def test_a_file_has_no_stream_card(self, files):
        manager, _ = files
        page = _page(manager)
        pills = manager._window.playback_pages.links
        cards = (
            page.jump_card,
            page.speed_card,
            page.loop_card,
            page.source_card,
            page.stream_card,
        )

        assert _shown(*cards) == [True, True, True, True, False]
        assert _shown(*pills) == [True, True, True, True, False]
        # no list rows for it
        assert _shown(page.end_box, page.list_end_box) == [True, False]

    def test_a_live_stream_has_no_loop_card(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, blocks[2])

        # as in the menu: no time to jump in, no speed
        assert _shown(
            page.jump_card,
            page.speed_card,
            page.loop_card,
            page.source_card,
            page.stream_card,
        ) == [False, False, False, True, True]
        assert _shown(page.reload_check) == [True]

    def test_a_live_stream_made_a_list(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, blocks[2])

        # When finished never comes for it off a list: greyed, as the file
        # steps and the subfolders are
        assert not page.end_box.isEnabled()
        assert not page.file_on.isEnabled()
        assert not page.recursive_check.isEnabled()
        assert page.make_list_button.isEnabled()
        page.make_list_button.click()
        manager._app.lists.make_list_for.assert_called_once_with(
            blocks[2], parent=manager._window
        )

    def test_a_live_stream_on_a_list_goes_on(self, mixed):
        manager, blocks = mixed
        blocks[2].media_list = object()
        blocks[2].is_navigable = True
        page = _page(manager)

        pick(manager, blocks[2])

        assert not page.source_card.isHidden()
        assert page.end_box._keys == [
            VideoEndAction.NEXT_FILE,
            VideoEndAction.PREVIOUS_FILE,
            VideoEndAction.SHUFFLE_FILE,
        ]

    def test_a_note_for_live_ones_among_them(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, *blocks)

        assert not page.speed_card.isHidden()
        assert not page.speed_note.isHidden()

    def test_a_list_shows_its_rows(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, blocks[1])

        assert page.list_place.text() == "3/12"
        assert _shown(page.list_end_box, page.stream_card, page.reload_check) == [
            True,
            False,
            False,
        ]


class TestSpeed:
    def test_it_goes_to_the_videos_picked(self, files):
        manager, blocks = files
        pick(manager, blocks[0], blocks[1])

        _page(manager).speed_slider._set_by_viewer(150)

        assert _rates(blocks) == [1.5, 1.5, 1.0]
        blocks[0].sync_rate.emit.assert_called_with(1.5)

    def test_typed_with_its_decimals(self, files):
        manager, blocks = files
        box = _page(manager).speed_box

        box.lineEdit().setText("1.25x")
        box.interpretText()

        assert _rates(blocks)[0] == 1.25
        assert box.text() == "1.25x"

    def test_not_for_a_live_stream(self, mixed):
        manager, blocks = mixed
        pick(manager, *blocks)

        _page(manager).speed_slider._set_by_viewer(200)

        assert _rates(blocks) == [2.0, 2.0, 1.0]

    def test_a_slider_s_moves_are_one_change_to_undo(self, files):
        manager, blocks = files
        slider = _page(manager).speed_slider

        for speed in (120, 140, 160):
            slider._set_by_viewer(speed)
        manager.undo()

        assert _rates(blocks)[0] == 1.0

    def test_each_its_own_in_the_panel(self, files):
        manager, blocks = files
        pick(manager, blocks[0], blocks[1])

        manager._window.each_set.emit(
            "rate", {blocks[0].video_id: 50, blocks[1].video_id: 300}
        )

        assert _rates(blocks) == [0.5, 3.0, 1.0]
        # its own: the synced others don't follow
        blocks[0].sync_rate.emit.assert_not_called()

    def test_the_synced_followers_undone_with_it(self, files):
        manager, blocks = files
        _synced(manager, blocks)
        page = _page(manager)

        for speed in (150, 200):
            page.speed_slider._set_by_viewer(speed)
        assert _rates(blocks) == [2.0, 2.0, 2.0]

        manager.undo()

        # one change, the others that followed in it
        assert _rates(blocks) == [1.0, 1.0, 1.0]

        manager.redo()

        assert _rates(blocks) == [2.0, 2.0, 2.0]

    def test_each_put_back_as_it_was_not_synced(self, files):
        manager, blocks = files
        _synced(manager, blocks)
        pick(manager, blocks[0], blocks[1])
        manager._window.each_set.emit(
            "rate", {blocks[0].video_id: 50, blocks[1].video_id: 300}
        )
        assert _rates(blocks) == [0.5, 3.0, 1.0]

        page = _page(manager)
        page.speed_slider._set_by_viewer(200)
        assert _rates(blocks) == [2.0, 2.0, 2.0]
        manager.undo()

        # each its own again: none dragged along by another put back
        assert _rates(blocks) == [0.5, 3.0, 1.0]

        manager.undo()

        assert _rates(blocks) == [1.0, 1.0, 1.0]

    def test_one_speed_where_synced(self, files):
        manager, blocks = files
        page = _page(manager)
        pick(manager, blocks[0], blocks[1])
        assert not page.speed_sync.is_on

        PlaylistSettings().set("playlist/rate_sync", True)
        manager._refresh()

        assert page.speed_sync.is_on
        assert not page.each.buttons["rate"].isEnabled()

    def test_its_reset_followed_where_synced(self, files):
        manager, blocks = files
        _synced(manager, blocks)
        PlaylistSettings().set("playlist/rate_sync", True)
        page = _page(manager)
        page.speed_slider._set_by_viewer(200)
        assert _rates(blocks) == [2.0, 2.0, 2.0]
        # a moment later: not one change with the slider's
        manager._last_change = None

        page.speed_reset.click()

        assert _rates(blocks) == [1.0, 1.0, 1.0]
        manager.undo()
        assert _rates(blocks) == [2.0, 2.0, 2.0]

    def test_one_setting_one_reset(self, files):
        """Its row's: none in the card's heading as well."""

        manager, _ = files

        assert "speed" not in _page(manager).card_resets

    def test_its_reset_each_its_own_speed_too(self, files):
        manager, blocks = files
        pick(manager, blocks[0], blocks[1])
        manager._window.each_set.emit(
            "rate", {blocks[0].video_id: 50, blocks[1].video_id: 300}
        )

        _page(manager).speed_reset.click()

        assert _rates(blocks) == [1.0, 1.0, 1.0]

    def test_its_reset(self, files):
        manager, blocks = files
        page = _page(manager)
        page.speed_slider._set_by_viewer(300)
        manager._refresh()
        assert page.speed_reset.isEnabled()

        page.speed_reset.click()

        assert _rates(blocks)[0] == 1.0


class TestTheSpeedControls:
    @pytest.mark.parametrize(
        ("value", "text"),
        [(100, "1"), (125, "1.25"), (150, "1.5"), (20, "0.2"), (1200, "12")],
    )
    def test_hundredths_shown_as_a_number(self, value, text):
        assert number_text(value, 2) == text

    def test_a_shift_signed(self):
        assert number_text(-25, 2, is_signed=True) == "-0.25"
        assert number_text(50, 2, is_signed=True) == "+0.5"

    @pytest.mark.parametrize(
        ("text", "state"),
        [
            ("1.25", QValidator.State.Acceptable),
            ("1.", QValidator.State.Acceptable),
            ("", QValidator.State.Intermediate),
            ("1.255", QValidator.State.Invalid),
            # a decimal comma, as typed where it is the point
            ("1,25", QValidator.State.Acceptable),
            ("a", QValidator.State.Invalid),
        ],
    )
    def test_a_box_with_decimals_takes_them(self, text, state):
        box = PictureValueBox("Speed", None, 20, 1200, unit="x", decimals=2)

        assert box.validate(text, 0)[0] == state

    def test_a_decimal_comma_taken_as_a_point(self):
        box = PictureValueBox("Speed", None, 20, 1200, unit="x", decimals=2)

        assert box.valueFromText("1,5x") == 150

    def test_the_log_slider_s_keys_go_the_same_share_more(self):
        slider = PictureSlider("Speed", None, 20, 1200, 100, step=5, is_log=True)

        moves = []
        for value in (100, 1000):
            slider.set_values([value])
            moves.append(slider._stepped(SLIDER_PAGE) / value)

        assert moves[0] == pytest.approx(moves[1], rel=0.02)

    def test_the_log_slider_s_key_moves_a_step_at_least(self):
        slider = PictureSlider("Speed", None, 20, 1200, 100, step=5, is_log=True)
        slider.set_values([20])

        assert slider._stepped(1) == 25
        slider.set_values([25])
        assert slider._stepped(-1) == 20

    def test_the_log_slider_has_1x_in_its_middle(self):
        slider = PictureSlider("Speed", None, 25, 400, 100, step=5, is_log=True)
        slider.resize(300, 20)
        middle = slider._x_of(100)

        assert slider._value_at(middle) == 100
        assert middle == pytest.approx(
            (slider._x_of(25) + slider._x_of(400)) / 2, abs=0.5
        )


class TestWhenFinished:
    def test_it_goes_to_all_picked(self, mixed):
        manager, blocks = mixed
        pick(manager, *blocks)

        _page(manager).end_box.chosen.emit(VideoEndAction.STOP)

        # not the live stream off a list, which never ends that way
        assert [b.video_params.end_action for b in blocks] == [
            VideoEndAction.STOP,
            VideoEndAction.STOP,
            VideoEndAction.LOOP_FILE,
        ]

    @pytest.mark.parametrize(
        ("is_navigable", "action", "taken"),
        [
            (False, VideoEndAction.CLOSE, VideoEndAction.LOOP_FILE),
            (True, VideoEndAction.CLOSE, VideoEndAction.LOOP_FILE),
            (True, VideoEndAction.NEXT_FILE, VideoEndAction.NEXT_FILE),
        ],
    )
    def test_a_live_stream_takes_only_what_it_is_offered(
        self, is_navigable, action, taken
    ):
        # as [ALL] When Finished sets it for every cell
        block = SimpleNamespace(
            is_live=True,
            is_navigable=is_navigable,
            navigation=Mock(),
            still=Mock(),
            video_params=SimpleNamespace(end_action=VideoEndAction.LOOP_FILE),
        )

        EndingControl(block).set_action(action)

        assert block.video_params.end_action == taken

    def test_subfolders_only_for_a_file_off_a_list(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        assert page.recursive_check.isEnabled()

        page.recursive_check.click()
        assert blocks[0].video_params.is_dir_recursive

        pick(manager, blocks[1])
        # greyed, not hidden: the card keeps its size
        assert not page.recursive_check.isHidden()
        assert not page.recursive_check.isEnabled()
        assert not page.recursive_check.isChecked()


class TestChapters:
    def test_listed_for_one_video(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].chapters.playing = 1
        manager._refresh()

        box = page.chapter_box
        assert [box.itemText(n) for n in range(box.count())] == [
            "Intro",
            "The chase",
            "End",
        ]
        assert box.currentText() == "The chase"

        box.chosen.emit(2)
        assert blocks[0].seeks == [("chapters.seek", 2)]

    def test_greyed_without_any(self, files):
        manager, blocks = files
        page = _page(manager)
        widgets = (page.chapter_box, page.chapter_on, page.loop_chapter_button)

        pick(manager, blocks[1])

        # shown still, so the rows under them stay where they are
        assert _shown(*widgets) == [True, True, True]
        assert [widget.isEnabled() for widget in widgets] == [False, False, False]
        assert page.chapter_box.placeholderText() == "No chapters"

    def test_hidden_for_a_live_stream(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        assert page.chapter_box.isVisibleTo(page)

        pick(manager, blocks[2])

        # with the card they are in
        assert page.jump_card.isHidden()
        assert not page.chapter_box.isVisibleTo(page)

    def test_the_arrows_move_each(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[1].chapters = type(blocks[0].chapters)(blocks[1], ("A", "B"))
        pick(manager, blocks[0], blocks[1])

        assert not page.chapter_box.isEnabled()

        page.chapter_on.click()
        page.chapter_back.click()

        assert blocks[0].seeks == [("chapters.next",), ("chapters.previous",)]
        assert blocks[1].seeks == [("chapters.next",), ("chapters.previous",)]


class TestBookmarks:
    def test_counted_over_the_files(self, files):
        manager, blocks = files
        page = _page(manager)
        marks = (Bookmark(time_ms=1000), Bookmark(time_ms=5000))
        for block in blocks[:2]:
            # the same file's
            block.bookmarks = marks
        pick(manager, blocks[0], blocks[1])

        assert page.bookmarks_count.text() == "2"
        assert not page.add_bookmark_button.isEnabled()

        page.bookmark_on.click()
        assert blocks[0].seeks == [("bookmarker.next",)]
        assert blocks[1].seeks == [("bookmarker.next",)]

    def test_added_and_managed_for_one(self, files):
        manager, blocks = files
        page = _page(manager)

        page.add_bookmark_button.click()
        page.manage_bookmarks_button.click()

        blocks[0].bookmarker.add.assert_called_once()
        # over the Parameters window, not the player
        blocks[0].bookmarker.manage.assert_called_once_with(parent=manager._window)

    def test_the_arrows_greyed_without_any(self, files):
        manager, _ = files
        page = _page(manager)

        assert not page.bookmark_on.isEnabled()


class TestFilesAndJumps:
    def test_the_file_steps_go_for_each(self, files):
        manager, blocks = files
        page = _page(manager)
        pick(manager, blocks[0], blocks[1])

        page.file_on.click()
        page.file_back.click()
        page.random_file_button.click()

        for block in blocks[:2]:
            block.navigation.next.assert_called_once()
            block.navigation.previous.assert_called_once()
            block.navigation.shuffle.assert_called_once()
        blocks[2].navigation.next.assert_not_called()

    def test_the_file_row_greyed_for_a_url(self):
        manager, blocks = _manager({"is_list": True}, {})
        page = _page(manager)
        widgets = (page.file_on, page.random_file_button, page.recursive_check)

        try:
            assert [widget.isEnabled() for widget in widgets] == [True, True, False]

            pick(manager, blocks[1])
            # greyed, not hidden: the rows under it stay put
            assert _shown(page.file_label, *widgets) == [True] * 4
            assert [widget.isEnabled() for widget in widgets] == [False] * 3
        finally:
            manager._window.close()
            manager.parent().deleteLater()

    def test_subfolders_under_file_set_for_a_file(self, files):
        manager, blocks = files
        page = _page(manager)

        page.recursive_check.click()

        assert blocks[0].video_params.is_dir_recursive
        # with When finished, in Source: its reset puts it back
        manager._window.card_resets["source"].click()
        assert not blocks[0].video_params.is_dir_recursive

    def test_the_percent_steps(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        assert [b.text() for b in page.percent_buttons.values()] == [
            "-10%",
            "-5%",
            "-1%",
            "+1%",
            "+5%",
            "+10%",
        ]
        page.percent_buttons[-5].click()

        for block in blocks[:2]:
            assert block.seeks == [("seek.by_percent", -5)]
        assert blocks[2].seeks == []

    def test_play_pause_pauses_all_while_any_plays(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].set_pause(False)
        blocks[1].set_pause(True)
        pick(manager, blocks[0], blocks[1])

        assert page.play_pause_button.toolTip() == "Pause"
        page.play_pause_button.click()

        assert [b.video_params.is_paused for b in blocks[:2]] == [True, True]
        # the one that changed, for the synced others to follow
        blocks[0].sync_pause.emit.assert_called_once_with(True)
        blocks[1].sync_pause.emit.assert_not_called()
        assert page.play_pause_button.toolTip() == "Play"

        page.play_pause_button.click()

        assert [b.video_params.is_paused for b in blocks[:2]] == [False, False]

    def test_a_move_made_once_where_seeks_are_synced(self, files):
        manager, blocks = files
        page = _page(manager)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)
        pick(manager, blocks[1], blocks[0])
        manager._refresh()

        assert page.seek_sync.is_on
        assert page.seek_sync.toolTip() == "Seeks are synced: all videos follow."

        page.seek_buttons["short", 1].click()
        # by the first picked, the others following it: not a step each
        assert [len(b.seeks) for b in blocks] == [0, 1, 0]
        for block in blocks:
            block.seeks.clear()

        page.chapter_on.click()
        # by the first with chapters to go to
        assert blocks[0].seeks == [("chapters.next",)]
        assert blocks[1].seeks == []

    def test_the_chip_shown_the_card_as_tall(self, files):
        manager, _ = files
        card = _page(manager).pause_sync.parentWidget()
        height = card.sizeHint().height()

        PlaylistSettings().set("playlist/pause_sync", True)
        manager._refresh()

        assert _page(manager).pause_sync.is_on
        assert card.sizeHint().height() == height

    def test_play_pause_synced_said(self, files):
        manager, _ = files
        page = _page(manager)
        PlaylistSettings().set("playlist/pause_sync", True)
        manager._refresh()

        assert page.pause_sync.toolTip() == "Play/Pause is synced: all videos follow."
        assert not page.seek_sync.is_on

    def test_seek_s_settings_in_its_dropdown(self, files):
        manager, _ = files
        filled = []
        manager._app.menu.fill_menu = lambda menu, items: filled.append(items)

        _page(manager).seek_sync.menu().aboutToShow.emit()

        assert filled == [["sync.seek.off", "sync.seek.percent", "sync.seek.timecode"]]

    def test_play_pause_turned_on_with_a_click(self, files):
        manager, _ = files
        actions = {
            "sync.play_pause": Mock(
                trigger=lambda: PlaylistSettings().set("playlist/pause_sync", True)
            )
        }
        manager._app.actions = SimpleNamespace(by_id=actions)
        chip = _page(manager).pause_sync

        chip.click()

        assert PlaylistSettings().get("playlist/pause_sync")
        assert chip.is_on
        assert chip.isChecked()

    def test_no_jump_card_for_a_live_stream(self, mixed):
        manager, blocks = mixed
        page = _page(manager)

        pick(manager, blocks[2])

        assert page.jump_card.isHidden()

    def test_the_jumps_named_by_the_seek_steps(self, files):
        manager, _ = files
        page = _page(manager)
        short, long = seek_step_label("short"), seek_step_label("long")

        texts = [
            page.seek_buttons[key].text()
            for key in (("long", -1), ("short", -1), ("short", 1), ("long", 1))
        ]

        assert texts == [f"-{long}", f"-{short}", f"+{short}", f"+{long}"]

    def test_the_jumps_go_for_each_not_live(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        page.seek_buttons["long", -1].click()
        page.frame_on.click()

        for block in blocks[:2]:
            assert block.seeks == [("seek.by_step", "long", -1), ("seek.next_frame",)]
        assert blocks[2].seeks == []

    def test_a_time_or_a_percent_gone_to(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        for text in ("1:05", "50%", "nowhere"):
            page.go_to_box.setText(text)
            page.go_to_box.returnPressed.emit()
        page.random_time_button.click()

        for block in blocks[:2]:
            assert block.seeks == [
                ("seek.to", 65_000),
                ("seek.to_percent", 0.5),
                ("seek.to_random",),
            ]
        assert blocks[2].seeks == []
        # what isn't a time taken away: where they are shown again
        assert page.go_to_box.text() == "0:00.000"

    def test_not_gone_to_on_leaving_the_box(self, files):
        manager, blocks = files
        page = _page(manager)

        page.go_to_box.setText("1:05")
        page.go_to_box.editingFinished.emit()

        assert blocks[0].seeks == []

    @pytest.mark.parametrize(
        ("text", "go_to"),
        [
            ("1:05", ("time", 65_000)),
            (" 45 ", ("time", 45_000)),
            ("50%", ("percent", 0.5)),
            ("12.5 %", ("percent", 0.125)),
            ("0%", ("percent", 0.0)),
            ("100%", ("percent", 1.0)),
            ("150%", None),
            ("half%", None),
            ("", None),
            ("soon", None),
        ],
    )
    def test_go_to_of(self, text, go_to):
        assert go_to_of(text) == go_to


def _type(box, text: str):
    box.setFocus()
    box.setText(text)
    box.setModified(True)
    box.returnPressed.emit()


class TestOffset:
    def test_typed_for_each_not_live(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        _type(page.offset_box, "-0:03")

        assert [b.video_params.sync_offset_ms for b in blocks] == [-3000, -3000, 0]
        assert page.offset_box.text() == "-0:03"

    def test_what_isn_t_one_is_dropped(self, files):
        manager, blocks = files
        page = _page(manager)

        _type(page.offset_box, "soon")

        assert blocks[0].video_params.sync_offset_ms == 0
        assert page.offset_box.text() == "0:00"

    def test_stepped_each_from_its_own(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[1].video_params.sync_offset_ms = 500
        pick(manager, blocks[0], blocks[1])

        assert [b.text() for b in page.offset_buttons.values()] == [
            "-1s",
            "-100ms",
            "+100ms",
            "+1s",
        ]
        page.offset_buttons[100].click()
        page.offset_frame_back.click()

        assert [b.video_params.sync_offset_ms for b in blocks[:2]] == [60, 560]
        # each its own: no one value to show
        assert page.offset_box.text() == ""
        assert page.offset_box.placeholderText() == MIXED_TEXT

    def test_reset_greyed_with_none(self, files):
        manager, blocks = files
        page = _page(manager)

        assert not page.offset_reset.isEnabled()

        page.offset_buttons[1000].click()

        assert page.offset_reset.isEnabled()

        page.offset_reset.click()

        assert blocks[0].video_params.sync_offset_ms == 0
        assert not page.offset_reset.isEnabled()

    def test_shown_only_where_seeks_go_by_the_time(self, files):
        manager, _blocks = files
        page = _page(manager)

        assert all(widget.isHidden() for widget in page._offset_widgets)

        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.TIMECODE)
        manager._refresh()

        assert not any(widget.isHidden() for widget in page._offset_widgets)

        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)
        manager._refresh()

        assert page.offset_label.isHidden()
        assert page.offset_buttons[1000].isHidden()

    def test_what_it_does_said_on_hovering(self, files):
        page = _page(files[0])

        assert page.offset_label.toolTip() == "Above 0, this video plays later"


class TestLoop:
    def test_its_times_typed(self, files):
        manager, blocks = files
        page = _page(manager)

        _type(page.loop_start_box, "0:12.5")
        _type(page.loop_end_box, "1:05")

        params = blocks[0].video_params
        assert (params.loop_start, params.loop_end) == (12_500, 60_000)
        assert page.loop_start_clear.isEnabled()

        page.loop_start_box.clearFocus()
        manager._refresh()
        assert page.loop_start_box.text() == "0:12.5"

    @pytest.mark.parametrize(
        ("time_ms", "text"),
        [
            (None, ""),
            (0, "0:00"),
            (65_000, "1:05"),
            (65_250, "1:05.25"),
            (3_723_000, "1:02:03"),
        ],
    )
    def test_its_times_shown_as_typed(self, time_ms, text):
        assert loop_time_txt(time_ms) == text

    def test_not_taken_on_leaving_the_box(self, files):
        manager, blocks = files
        page = _page(manager)
        box = page.loop_start_box

        box.setText("0:10")
        box.setModified(True)
        box.editingFinished.emit()

        assert blocks[0].video_params.loop_start is None

    def test_a_time_that_isn_t_one_is_dropped(self, files):
        manager, blocks = files
        page = _page(manager)

        _type(page.loop_start_box, "soon")

        assert blocks[0].video_params.loop_start is None
        assert page.loop_start_box.text() == ""

    def test_set_to_now_each_where_it_is(self, files):
        manager, blocks = files
        blocks[0].time, blocks[1].time = 3000, 7000
        pick(manager, blocks[0], blocks[1])

        _page(manager).loop_start_now.click()

        assert [b.video_params.loop_start for b in blocks] == [3000, 7000, None]
        assert not _page(manager).loop_note.isHidden()

    def test_a_start_past_its_end_refused(self, files):
        manager, blocks = files
        page = _page(manager)
        pick(manager, blocks[0])

        _type(page.loop_start_box, "2:00")

        assert blocks[0].video_params.loop_start is None

    def test_not_one_the_app_clears_on_stopping_undone(self, files):
        manager, blocks = files
        page = _page(manager)
        params = blocks[0].video_params
        pick(manager, blocks[0])
        _type(page.loop_start_box, "0:10")
        page.playback_set.emit("rate", 150)

        # stopped: its loop cleared by the app
        params.loop_start = params.loop_end = None
        params.playback_state = VideoInitialState.STOPPED
        manager._refresh()
        manager.undo()

        assert params.rate == 1.0
        assert params.loop_start is None

    def test_cleared_and_undone(self, files):
        manager, blocks = files
        page = _page(manager)
        _type(page.loop_start_box, "10")

        page.loop_start_clear.click()
        assert blocks[0].video_params.loop_start is None

        manager.undo()
        assert blocks[0].video_params.loop_start == 10_000

    def test_the_chapter_as_the_loop(self, files):
        manager, blocks = files

        _page(manager).loop_chapter_button.click()

        params = blocks[0].video_params
        assert (params.loop_start, params.loop_end) == (0, 10_000)

    def test_its_card_reset(self, files):
        manager, blocks = files
        page = _page(manager)
        _type(page.loop_end_box, "20")
        page.random_check.click()
        manager._refresh()

        page.card_resets["loop"].click()

        params = blocks[0].video_params
        assert (params.loop_end, params.is_start_random) == (None, False)


def _pick_last(box):
    """The last of a list's choices, as the viewer picks it."""

    last = box.count() - 1
    box.setCurrentIndex(last)
    box.activated.emit(last)


class TestSource:
    def test_a_list_s_end_and_failures(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        page.list_end_box.chosen.emit(ListEndAction.STOP)
        page.fail_wait_box.setValue(30)

        list_params = blocks[1].video_params
        assert list_params.list_end_action == ListEndAction.STOP
        # only the list's
        assert blocks[0].video_params.list_end_action != ListEndAction.STOP

    def test_a_play_time_for_those_with_others_to_go_on_to(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        page.play_time_box.chosen.emit(60)

        # not for the live stream off a list
        assert [b.video_params.play_time_sec for b in blocks] == [60, 60, 0]
        manager.undo()
        assert [b.video_params.play_time_sec for b in blocks] == [0, 0, 0]

        pick(manager, blocks[2])
        assert not page.play_time_box.isEnabled()

    def test_different_play_times(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        blocks[0].video_params.play_time_sec = 30
        pick(manager, *blocks)

        # a dash
        assert page.play_time_box.currentIndex() == -1

        pick(manager, blocks[0])
        assert page.play_time_box.currentText() == "30 seconds"

    def test_a_play_time_of_its_own(self, mixed):
        manager, blocks = mixed
        box = _page(manager).play_time_box
        blocks[0].video_params.play_time_sec = 105
        pick(manager, blocks[0])

        assert box.currentText() == "1:45"
        texts = [box.itemText(n) for n in range(box.count())]
        assert texts == [
            "Whole video",
            "10 seconds",
            "20 seconds",
            "30 seconds",
            "1 minute",
            "1:45",
            "2 minutes",
            "5 minutes",
            "",
            "Other…",
        ]

        # of the others, gone again
        pick(manager, blocks[1])
        assert box.findText("1:45") == -1

    def test_another_play_time_asked_for(self, mixed):
        manager, blocks = mixed
        box = _page(manager).play_time_box
        blocks[0].video_params.play_time_sec = 30
        pick(manager, *blocks)
        manager._ctx.dialogs = stand_in_dialogs(ask_play_time=105)

        _pick_last(box)

        manager._ctx.dialogs.ask_play_time.assert_called_once_with(manager._window, 30)
        assert [b.video_params.play_time_sec for b in blocks] == [105, 105, 0]
        assert box.currentText() == "1:45"

    def test_another_play_time_cancelled(self, mixed):
        manager, blocks = mixed
        box = _page(manager).play_time_box
        pick(manager, blocks[0])
        manager._ctx.dialogs = stand_in_dialogs()

        _pick_last(box)

        assert blocks[0].video_params.play_time_sec == 0
        # not left at "Other…"
        assert box.currentText() == "Whole video"

    def test_the_play_time_reset(self, mixed):
        manager, blocks = mixed
        PlaylistSettings().set("video_defaults/play_time", 20)
        blocks[0].video_params.play_time_sec = 30
        pick(manager, blocks[0])

        _page(manager).card_resets["source"].click()

        assert blocks[0].video_params.play_time_sec == 20

    def test_a_stream_s_network_error(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, blocks[2])

        page.retry_box.chosen.emit(NetworkRetryMode.TIMES)
        manager._refresh()
        assert not page.retry_times_box.isHidden()

        page.retry_times_box.setValue(7)

        params = blocks[2].video_params
        assert params.network_retry_mode == NetworkRetryMode.TIMES
        assert params.network_retry_times == 7

    def test_a_live_stream_s_reload(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, blocks[2])

        page.reload_check.click()
        assert blocks[2].video_params.auto_reload_timer_min == 30

        page.reload_check.click()
        assert blocks[2].video_params.auto_reload_timer_min == 0

    def test_its_quality(self, mixed):
        manager, blocks = mixed
        stream = blocks[2].stream
        stream.ladder = SimpleNamespace(
            video_streams={"480p": None, "720p": None}, audio_only_streams={}
        )
        stream.quality_playing = "720p"
        blocks[2].streams = ("480p", "720p")
        blocks[2].video_params.stream_quality = "auto"
        pick(manager, blocks[2])
        box = _page(manager).quality_box

        assert [box.itemText(n) for n in range(box.count())] == [
            "Auto (720p)",
            "Best",
            "720p",
            "480p",
        ]

        box.chosen.emit("480p")
        stream.switch_quality.assert_called_once_with("480p")

    def test_leave_the_list(self, mixed):
        manager, blocks = mixed
        pick(manager, blocks[1])

        _page(manager).leave_list_button.click()

        blocks[1].navigation.leave_list.assert_called_once()


class TestCopy:
    def test_the_speed_not_given_unless_asked(self):
        assert SPEED not in DEFAULT_COPY_GROUPS
        assert FINISHED in DEFAULT_COPY_GROUPS

    def test_pasted_where_it_applies(self, mixed):
        manager, blocks = mixed
        params = blocks[0].video_params
        params.rate = 2.0
        params.end_action = VideoEndAction.CLOSE
        params.play_time_sec = 90
        params.loop_start = 5000
        manager._copy()

        pick(manager, blocks[1], blocks[2])
        manager._paste(frozenset({SPEED, FINISHED, LIST}))

        assert _rates(blocks[1:]) == [2.0, 1.0]
        # not to the live stream off a list
        assert [b.video_params.end_action for b in blocks[1:]] == [
            VideoEndAction.CLOSE,
            VideoEndAction.LOOP_FILE,
        ]
        assert [b.video_params.play_time_sec for b in blocks[1:]] == [90, 0]
        # not the loop: one file's
        assert blocks[1].video_params.loop_start is None

        manager.undo()
        assert blocks[1].video_params.rate == 1.0


class TestLoopControl:
    def test_a_time_set_before_the_length_is_known(self):
        block = SimpleNamespace(
            is_seekable=True,
            is_video_initialized=True,
            video_driver=SimpleNamespace(length=0),
            video_params=SimpleNamespace(loop_start=None, loop_end=None),
            loop_start_change=Mock(),
            loop_end_change=Mock(),
        )
        loop = LoopControl(block)

        loop.set_start_time(10_000)
        loop.set_end_time(20_000)

        params = block.video_params
        assert (params.loop_start, params.loop_end) == (10_000, 20_000)
        block.loop_start_change.emit.assert_called_once_with(0)
        block.loop_end_change.emit.assert_called_once_with(100.0)


class TestNotLoaded:
    """A video failed, stopped or still loading: what is saved with it set
    for it, what needs it loaded greyed out; Play loads it again."""

    def test_its_moves_greyed_but_play(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].is_video_initialized = False

        pick(manager, blocks[0])

        assert page.jump_card.isEnabled()
        assert page.play_pause_button.isEnabled()
        moves = (
            *page.seek_buttons.values(),
            *page.percent_buttons.values(),
            page.frame_on,
            page.go_to_box,
            page.random_time_button,
            page.add_bookmark_button,
        )
        assert not any(widget.isEnabled() for widget in moves)

    def test_its_speed_and_loop_greyed_out_its_source_not(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].is_video_initialized = False

        pick(manager, blocks[0])

        assert _shown(page.speed_card, page.loop_card) == [True, True]
        assert not page.speed_card.body.isEnabled()
        assert not page.loop_card.body.isEnabled()
        assert page.source_card.isEnabled()
        # the playlist's switches in their headings kept
        assert page.speed_sync.isEnabled()
        assert page.seek_sync.isEnabled()
        assert manager._window.state_line.text().startswith("Loading")

    def test_its_speed_left_as_it_is_with_others(self, files):
        manager, blocks = files
        blocks[1].is_video_initialized = False
        pick(manager, blocks[0], blocks[1])

        _page(manager).playback_set.emit("rate", 150)

        assert _rates(blocks[:2]) == [1.5, 1.0]
        assert manager._window.state_line.text().startswith("1 playing · 1 loading")

    def test_its_loop_not_reset(self, files):
        manager, blocks = files
        for block in blocks[:2]:
            block.video_params.loop_start = 10_000
        blocks[1].is_video_initialized = False
        pick(manager, blocks[0], blocks[1])

        _page(manager).card_resets["loop"].click()

        assert [b.video_params.loop_start for b in blocks[:2]] == [None, 10_000]

    def test_its_end_action_set(self, files):
        manager, blocks = files
        blocks[0].is_video_initialized = False
        pick(manager, blocks[0])

        _page(manager).playback_set.emit("end_action", VideoEndAction.NEXT_FILE)

        assert blocks[0].video_params.end_action == VideoEndAction.NEXT_FILE

    def test_no_note_with_all_loaded(self, files):
        manager, blocks = files

        pick(manager, blocks[0])

        assert manager._window.detail.text() == "Cell 1"


class TestTheTimeBar:
    def test_where_one_is(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].time = 15_000
        pick(manager, blocks[0])

        assert page.time_slider.value == 250
        assert not page.time_slider.is_mixed
        assert page.go_to_box.text() == "0:15.000"
        assert page.time_length.text() == "/ 1:00.000"

    def test_a_ring_for_each(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        blocks[0].time, blocks[1].time = 15_000, 30_000
        pick(manager, *blocks)

        # the live one has none
        assert page.time_slider.is_mixed
        assert page.go_to_box.text() == ""
        assert page.go_to_box.placeholderText() == MIXED_TEXT
        assert page.time_length.text() == "2 cells"

    def test_moved_it_goes_there(self, mixed):
        manager, blocks = mixed
        page = _page(manager)
        pick(manager, *blocks)

        page.time_slider._set_by_viewer(750)

        for block in blocks[:2]:
            assert block.seeks == [("seek.to_percent", 0.75)]
        assert blocks[2].seeks == []

    def test_greyed_out_for_one_not_loaded(self, files):
        manager, blocks = files
        blocks[0].is_video_initialized = False

        pick(manager, blocks[0])

        page = _page(manager)
        assert not page.time_slider.isEnabled()
        assert not page.go_to_box.isEnabled()
        assert page.time_length.text() == ""

    def test_the_box_follows_the_video(self, files):
        manager, blocks = files
        page = _page(manager)
        pick(manager, blocks[0])

        blocks[0].time = 5_250
        manager._refresh()

        assert page.go_to_box.text() == "0:05.250"

    def test_clicked_in_it_stays_to_be_typed_over(self, files):
        manager, blocks = files
        box = _page(manager).go_to_box
        pick(manager, blocks[0])

        box.focusInEvent(QFocusEvent(QEvent.Type.FocusIn))
        blocks[0].time = 5_000
        manager._refresh()

        assert box.text() == "0:00.000"

    def test_esc_puts_it_back(self, files):
        manager, blocks = files
        box = _page(manager).go_to_box
        pick(manager, blocks[0])
        box.focusInEvent(QFocusEvent(QEvent.Type.FocusIn))
        box.setText("0:30")
        blocks[0].time = 5_000
        manager._refresh()

        box.keyPressEvent(
            QKeyEvent(
                QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier
            )
        )

        assert box.text() == "0:05.000"
        assert blocks[0].seeks == []
        assert manager._window.isVisible()

    def test_enter_goes_and_it_follows_again(self, files):
        manager, blocks = files
        box = _page(manager).go_to_box
        pick(manager, blocks[0])
        box.focusInEvent(QFocusEvent(QEvent.Type.FocusIn))
        box.setText("0:30.5")

        box.returnPressed.emit()
        blocks[0].time = 30_500
        manager._refresh()

        assert blocks[0].seeks == [("seek.to", 30_500)]
        assert box.text() == "0:30.500"


class TestEachTime:
    def test_a_bar_and_a_time_for_each(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].time, blocks[1].time = 15_000, 30_500
        pick(manager, blocks[0], blocks[1])

        page.each.buttons["time"].click()

        panel = page.each.panels["time"]
        boxes = [panel.boxes[b.video_id].text() for b in blocks[:2]]
        assert boxes == ["0:15.000", "0:30.500"]
        assert panel.resets == {}

    def test_one_moved_alone(self, files):
        manager, blocks = files
        page = _page(manager)
        pick(manager, blocks[0], blocks[1])
        page.each.buttons["time"].click()

        page.each.panels["time"].sliders[blocks[1].video_id]._set_by_viewer(40_000)

        assert blocks[0].seeks == []
        assert blocks[1].seeks == [("seek.to", 40_000)]

    def test_shift_moves_each_from_where_it_is(self, files):
        manager, blocks = files
        page = _page(manager)
        blocks[0].time, blocks[1].time = 15_000, 58_000
        pick(manager, blocks[0], blocks[1])
        page.each.buttons["time"].click()

        page.each.panels["time"]._shift(5_000)

        assert blocks[0].seeks == [("seek.to", 20_000)]
        # held at its end
        assert blocks[1].seeks == [("seek.to", 60_000)]

    def test_none_where_seeks_are_synced(self, files):
        manager, blocks = files
        page = _page(manager)
        PlaylistSettings().set("playlist/seek_sync_mode", SeekSyncMode.PERCENT)
        pick(manager, blocks[0], blocks[1])

        assert not page.each.buttons["time"].isEnabled()

    def test_a_time_typed(self):
        box = TimeValueBox("Time", maximum=60_000)

        assert box.valueFromText("0:30.5") == 30_500
        assert box.valueFromText("45") == 45_000
        # no further than the video
        assert box.valueFromText("2:00") == 60_000
        assert box.validate("1:0", 3)[0] == QValidator.State.Acceptable
        assert box.validate("1:", 2)[0] == QValidator.State.Intermediate
        assert box.validate("1x", 2)[0] == QValidator.State.Invalid
        assert time_shift_text(-5_000) == "-0:05.000"


class TestTheTimeBoxLetGo:
    """Clicked in, the box stays as it is to be typed over; a jump made
    another way lets go of it, for it to follow the video again."""

    def _held(self, manager, blocks, monkeypatch):
        box = _page(manager).go_to_box
        pick(manager, blocks[0])
        monkeypatch.setattr(box, "hasFocus", lambda: True)
        let_go = []
        monkeypatch.setattr(box, "clearFocus", lambda: let_go.append(True))
        return let_go

    def test_by_random(self, files, monkeypatch):
        manager, blocks = files
        let_go = self._held(manager, blocks, monkeypatch)

        _page(manager).random_time_button.click()

        assert let_go == [True]

    def test_by_a_step(self, files, monkeypatch):
        manager, blocks = files
        let_go = self._held(manager, blocks, monkeypatch)

        _page(manager).seek_buttons["short", 1].click()

        assert let_go == [True]

    def test_not_by_its_own_enter(self, files, monkeypatch):
        manager, blocks = files
        let_go = self._held(manager, blocks, monkeypatch)
        box = _page(manager).go_to_box
        box.setText("0:30")

        box.returnPressed.emit()

        assert let_go == []
        assert blocks[0].seeks == [("seek.to", 30_000)]


class TestOpenedForOneNotLoaded:
    def test_on_playback(self, files):
        manager, blocks = files
        window = manager._window
        window.show_card("picture")
        blocks[2].is_video_initialized = False

        manager.open_for(blocks[2].video_id)

        assert window.tabs.current_index() == 0


def test_a_still_has_no_time_speed_or_loop_to_set():
    still = _Block(QWidget(), (0, 0, 100, 100))
    still.is_still = True
    video = _Block(QWidget(), (0, 0, 100, 100))

    assert not playback.is_seekable(still)
    assert playback.seekable([still, video]) == [video]


@pytest.mark.parametrize("name", ["rate", "is_start_random", "loop_start", "loop_end"])
def test_a_still_has_no_speed_or_loop(name):
    still = _Block(QWidget(), (0, 0, 100, 100))
    still.is_still = True

    assert not playback.applies(still, name)
    assert playback.applies(_Block(QWidget(), (0, 0, 100, 100)), name)


@pytest.mark.parametrize("is_paused", [True, False])
def test_one_loading_is_paused_or_played_with_the_others_picked(is_paused):
    block = Mock(is_video_initialized=False)

    playback.set_paused(block, is_paused)

    block.set_pause.assert_called_once_with(is_paused)
    block.play_pause.assert_not_called()
