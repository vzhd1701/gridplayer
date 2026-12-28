"""The Subtitle Delay submenu: where it sits, what it is bound to, where it leads."""

import pytest

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from tests.support.blocks import is_block_command
from tests.support.managers import command_names
from tests.support.menus import make_action, submenu

SUBMENU = "Subtitle Delay"

ACTIVE_ROWS = [
    "subtitles.delay.set",
    "---",
    "subtitles.delay.later",
    "subtitles.delay.earlier",
    "subtitles.delay.reset",
]

ALL_ROWS = [
    "subtitles.delay.set.all",
    "---",
    "subtitles.delay.later.all",
    "subtitles.delay.earlier.all",
    "subtitles.delay.reset.all",
]


def _action(name, has_subtitles=True, delay="+150 ms"):
    return make_action(
        name,
        do=lambda command, *args: delay,
        ask=lambda command, *args: delay,
        has_subtitles=lambda: has_subtitles,
    )


class TestWhereItSits:
    def test_it_is_a_submenu_of_its_own_with_an_icon(self):
        assert SUBMENUS[SUBMENU]["icon"]

    def test_it_follows_the_track_list_rather_than_joining_it(self):
        subtitles = submenu("video_active", "Subtitles")
        names = [item[0] if isinstance(item, tuple) else item for item in subtitles]

        assert names.index(SUBMENU) == names.index("subtitles.track") + 1

    def test_it_lists_the_readout_then_the_three_moves(self):
        assert list(submenu("video_active", "Subtitles", SUBMENU)[1:]) == ACTIVE_ROWS

    def test_every_video_at_once_gets_the_same_submenu(self):
        all_subtitles = submenu("video_all", "[ALL]", "Subtitles")
        delay = next(
            item
            for item in all_subtitles
            if isinstance(item, tuple) and item[0] == SUBMENU
        )

        assert list(delay[1:]) == ALL_ROWS


class TestWhatItIsBoundTo:
    """G and H, which is what VLC moves subtitles with.

    They sit immediately left of the J and K the sound is moved with, in
    the same order, so the two pairs read across the home row as
    subtitle-earlier, subtitle-later, audio-earlier, audio-later.
    """

    @pytest.mark.parametrize(
        ("name", "key"),
        [
            ("subtitles.delay.earlier", "G"),
            ("subtitles.delay.later", "H"),
            ("subtitles.delay.earlier.all", "Shift+G"),
            ("subtitles.delay.later.all", "Shift+H"),
        ],
    )
    def test_the_key_it_answers_to(self, name, key):
        assert ACTIONS[name]["key"] == key

    def test_earlier_and_later_sit_the_same_way_round_as_the_sound(self):
        """Left is earlier and right is later, for both pairs."""

        pairs = [
            ("audio.delay.earlier", "audio.delay.later"),
            ("subtitles.delay.earlier", "subtitles.delay.later"),
        ]

        for earlier, later in pairs:
            assert ACTIONS[earlier]["func"][1].endswith("decrease")
            assert ACTIONS[later]["func"][1].endswith("increase")
            assert ACTIONS[earlier]["key"] < ACTIONS[later]["key"]


class TestWhereTheRowsLead:
    """A row pointing at nothing fails silently at the click."""

    @pytest.mark.parametrize("name", [row for row in ACTIVE_ROWS if row != "---"])
    def test_an_active_row_names_something_a_video_can_do(self, name):
        action = ACTIONS[name]

        assert action["func"][0] == "active_block.do"
        assert is_block_command(action["func"][1])
        assert action["show_if"] in command_names(ActiveBlockManager)

        if action.get("value_getter"):
            assert is_block_command(action["value_getter"][1])

    @pytest.mark.parametrize("name", [row for row in ALL_ROWS if row != "---"])
    def test_an_all_row_names_something_every_video_can_do(self, name):
        action = ACTIONS[name]
        func = action["func"]

        assert action["show_if"] in command_names(VideoBlocksManager)

        if isinstance(func, tuple):
            assert func[0] == "video_blocks.do"
            # cmd_all calls it on every block's subtitles
            assert func[1].startswith("subtitles.")
            assert is_block_command(func[1])
        else:
            # a dialog first, then every video: the manager's own command
            assert func == "video_blocks.ask_subtitle_delay"
            assert func in command_names(VideoBlocksManager)


class TestWhatTheRowsSay:
    def test_the_readout_carries_the_delay_in_force(self):
        action = _action("subtitles.delay.set", delay="+150 ms")
        action.adapt()

        assert action.text() == "Delay: +150 ms"

    @pytest.mark.parametrize("name", [row for row in ACTIVE_ROWS if row != "---"])
    def test_a_video_with_no_subtitles_has_nothing_to_move(self, name):
        assert _action(name, has_subtitles=False).is_skipped is True
        assert _action(name, has_subtitles=True).is_skipped is False
