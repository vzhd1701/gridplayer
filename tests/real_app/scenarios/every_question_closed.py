"""Every window that asks something of a video, answered once the video has closed: none raises."""

from tests.real_app.support.every_action import answer_every_question


def _closed(cell):
    cell.close()


def scenario(d):
    answer_every_question(d, _closed)
