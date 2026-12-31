"""Every window that asks something of a video, answered once the video has failed: none raises."""

from tests.real_app.support.every_action import answer_every_question


def _failed(cell):
    cell.video_driver.error_emit("Player error", ())


def scenario(d):
    answer_every_question(d, _failed)
