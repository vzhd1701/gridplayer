"""The processes VLC plays in, told of a setting changed."""

from unittest.mock import MagicMock

from gridplayer.vlc_player.instance import InstanceProcessVLC, ProcessManagerVLC


def test_every_process_is_told_of_vlcs_log_level(mocker):
    instances = [MagicMock(spec=InstanceProcessVLC) for _ in range(2)]
    mocker.patch.object(ProcessManagerVLC, "active_instances", instances)
    manager = ProcessManagerVLC.__new__(ProcessManagerVLC)

    manager.set_log_level_vlc(20)

    for instance in instances:
        instance.request_set_log_level_vlc.assert_called_once_with(20)
