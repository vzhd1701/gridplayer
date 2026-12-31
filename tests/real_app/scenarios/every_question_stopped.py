"""Every window that asks something of a video, answered once the video is stopped: none raises."""

from tests.real_app.support.every_action import answer_every_question


def _stopped(cell):
    cell.stop_playback()


def scenario(d):
    answer_every_question(d, _stopped)
