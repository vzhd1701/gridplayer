"""The Audio Delay submenu: where it sits, and that its rows lead somewhere."""

import pytest

from gridplayer.params.actions import ACTIONS
from gridplayer.params.menu import SUBMENUS
from gridplayer.player.managers.active_block import ActiveBlockManager
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from tests.support.blocks import is_block_command
from tests.support.managers import command_names
from tests.support.menus import make_action, submenu

SUBMENU = "Audio Delay"

ACTIVE_ROWS = [
    "audio.delay.set",
    "---",
    "audio.delay.later",
    "audio.delay.earlier",
    "audio.delay.reset",
]

ALL_ROWS = [
    "audio.delay.set.all",
    "---",
    "audio.delay.later.all",
    "audio.delay.earlier.all",
    "audio.delay.reset.all",
]


def _action(name, has_audio=True, delay="+150 ms"):
    return make_action(
        name,
        do=lambda command, *args: delay,
        ask=lambda command, *args: delay,
        has_audio=lambda: has_audio,
    )


class TestWhereItSits:
    def test_it_is_a_submenu_of_its_own_with_an_icon(self):
        assert SUBMENUS[SUBMENU]["icon"]

    def test_it_follows_the_track_list_rather_than_joining_it(self):
        """The track list is the packed one; another row would not help it."""

        audio = submenu("video_active", "Audio")
        names = [item[0] if isinstance(item, tuple) else item for item in audio]

        assert names[names.index("audio.track") + 1] == SUBMENU

    def test_it_lists_the_readout_then_the_three_moves(self):
        assert list(submenu("video_active", "Audio", SUBMENU)[1:]) == ACTIVE_ROWS

    def test_every_video_at_once_gets_the_same_submenu(self):
        all_audio = submenu("video_all", "[ALL]", "Audio")
        delay = next(
            item for item in all_audio if isinstance(item, tuple) and item[0] == SUBMENU
        )

        assert list(delay[1:]) == ALL_ROWS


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
        func = ACTIONS[name]["func"]

        if isinstance(func, tuple):
            assert func[0] == "video_blocks.do"
            # cmd_all calls it on every block's audio
            assert func[1].startswith("audio.")
            assert is_block_command(func[1])
        else:
            # a dialog first, then every video: the manager's own command
            assert func == "video_blocks.ask_audio_delay"
            assert func in command_names(VideoBlocksManager)


class TestWhatTheRowsSay:
    def test_the_readout_carries_the_delay_in_force(self):
        action = _action("audio.delay.set", delay="+150 ms")
        action.adapt()

        assert action.text() == "Delay: +150 ms"

    @pytest.mark.parametrize("name", [row for row in ACTIVE_ROWS if row != "---"])
    def test_a_video_with_no_sound_has_nothing_to_move(self, name):
        assert _action(name, has_audio=False).is_skipped is True
        assert _action(name, has_audio=True).is_skipped is False
