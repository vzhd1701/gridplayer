"""Every window that asks something of a video, answered once the next video is in its cell: none raises."""

from tests.real_app.support.every_action import answer_every_question


def _next(cell):
    cell.navigation.next()


def scenario(d):
    answer_every_question(d, _next)
