"""What is set for every video at once from a window: asked for once, given to
each, and nothing given on Cancel."""

from unittest.mock import Mock

import pytest

from gridplayer.player.managers import video_blocks
from gridplayer.player.managers.video_blocks import VideoBlocksManager
from gridplayer.playlist_settings import PlaylistSettings
from tests.support.blocks import is_block_command, stand_in_dialogs


@pytest.fixture
def to_each(mocker):
    """What each video is told, once the window has answered this."""

    def _to_each(command, answered):
        for dialog in ("SetAudioDelayDialog", "SetSubtitleDelayDialog"):
            mocker.patch.object(
                getattr(video_blocks, dialog), "get_delay_ms", return_value=answered
            )
        manager = Mock(spec=VideoBlocksManager)
        manager._ctx = Mock(
            dialogs=stand_in_dialogs(
                ask_fail_wait=answered,
                ask_picture_time=answered,
                ask_play_time=answered,
            )
        )
        getattr(VideoBlocksManager, command)(manager)
        manager.dialogs = manager._ctx.dialogs
        return manager

    return _to_each


COMMANDS = {
    "cmd_set_audio_delay": "audio.set_delay",
    "cmd_set_subtitle_delay": "subtitles.set_delay",
    "cmd_set_picture_time": "still.set_time",
    "cmd_set_play_time": "rotation.set_time",
    "cmd_set_list_fail_wait": "recovery.set_fail_wait",
}


# zero is an answer too
@pytest.mark.parametrize("answered", [0, 250])
@pytest.mark.parametrize(("command", "told"), COMMANDS.items())
def test_each_is_given_what_was_set(to_each, command, told, answered):
    assert is_block_command(told)

    to_each(command, answered)._to_each.assert_called_once_with(told, answered)


@pytest.mark.parametrize("command", COMMANDS)
def test_cancelled_none_is(to_each, command):
    to_each(command, None)._to_each.assert_not_called()


@pytest.mark.parametrize(
    ("command", "ask", "setting", "value"),
    [
        ("cmd_set_picture_time", "ask_picture_time", "picture_time", 17),
        ("cmd_set_play_time", "ask_play_time", "play_time", 45),
        ("cmd_set_list_fail_wait", "ask_fail_wait", "list_fail_wait", 19),
    ],
)
def test_the_window_opens_on_the_playlist_s_own(to_each, command, ask, setting, value):
    PlaylistSettings().set(f"video_defaults/{setting}", value)

    manager = to_each(command, None)

    assert getattr(manager.dialogs, ask).call_args.args[1] == value
