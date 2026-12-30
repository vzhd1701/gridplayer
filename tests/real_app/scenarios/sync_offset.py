"""Sync with a time offset (#284, #321): a 60 s video and a 20 s one whose
0:00 is the first's 0:03.

Lined up where each is (Line Up Here), seeks synced by the time keep them 3 s
apart, the offset on the 20 s one's bar. A step of its offset moves it alone.
Sent before its start, it waits on its first frame, saying when it starts,
and starts on time; past its end, it stays on its last frame, and plays
again once back in; played to its end, it is held there too. Loaded again
while held, at its end or before its start, it stays held. A frame step and
Play line it up too. Seeks no longer synced by the time, nothing is held.
The Parameters window shows and sets the offset; Clear Offsets takes them
away.
"""

import time
from itertools import count
from statistics import median

from gridplayer.params.static import SeekSyncMode
from gridplayer.widgets.video_block_sync import SyncHold
from tests.real_app.support.parameters_window import open_parameters, type_in

SETTINGS = {"playlist/pause_sync": True}

# How far apart two videos in step may be, by their reported times, each
# taken on from when it was reported (VLC's can be 500 ms apart, MPV's 200):
# the middle of a few.
IN_STEP_MS = 400

# how long they have to get there: on a slow machine the app may catch a late
# one up twice, some 4 s in all
IN_STEP_WITHIN_S = 10


def _gap(lead, follow) -> int:
    """How far apart they are, by the shared time: 0 in step."""

    return follow.time + 3000 - lead.time


def _in_step(d, lead, follow, what):
    """A second or so of both playing, their times reported, in step, within
    IN_STEP_WITHIN_S: each where it is now, its last time on by as long as it
    was said. Not one whose time has not moved yet: a seek still landing, say."""

    said = {}

    def now_ms(cell):
        if cell not in said:
            said[cell] = (cell.time, None)
        elif said[cell][0] != cell.time:
            said[cell] = (cell.time, time.monotonic())

        time_ms, said_at = said[cell]
        if said_at is None:
            return time_ms
        return time_ms + (time.monotonic() - said_at) * 1000

    def is_in_step():
        return len(gaps) >= 6 and abs(median(gaps[-6:])) < IN_STEP_MS

    # 2.5 s to settle, then a gap taken every 250 ms, until the last 6 say so
    gaps = []
    give_up_at = time.monotonic() + IN_STEP_WITHIN_S
    for i in count():
        d.pump(0.01)
        gap = round(now_ms(follow) + 3000 - now_ms(lead))
        if i >= 250 and i % 25 == 24:
            gaps.append(gap)
        if is_in_step() or (len(gaps) >= 6 and time.monotonic() > give_up_at):
            break
    d.check(what, is_in_step(), gaps)


def scenario(d):
    d.open(d.media.feature, d.media.clips[0])
    lead = d.wait_for_cell("feature.mkv")
    follow = d.wait_for_cell("a.mp4")

    # paused on "the same moment": 0:10 and 0:07
    lead.play_pause()
    d.wait_until(
        lambda: lead.video_params.is_paused and follow.video_params.is_paused,
        "both paused",
    )
    lead.seek.to(10_000)
    follow.seek.to(7_000)

    d.part(_lined_up_where_they_are, lead, follow)
    d.part(_a_step_moves_it_alone, lead, follow, needs=_lined_up_where_they_are)
    d.part(_waits_before_its_start, lead, follow, needs=_lined_up_where_they_are)
    d.part(_held_past_its_end, lead, follow, needs=_waits_before_its_start)
    d.part(_held_at_its_end_not_looped, lead, follow, needs=_waits_before_its_start)
    d.part(_frame_step, lead, follow, needs=_waits_before_its_start)
    d.part(_play_lines_it_up_again, lead, follow, needs=_frame_step)
    d.part(_reloaded_at_its_end, lead, follow, needs=_waits_before_its_start)
    d.part(
        _reloaded_with_the_others_back_at_once,
        lead,
        follow,
        needs=_waits_before_its_start,
    )
    d.part(_reloaded_while_waiting, lead, follow, needs=_waits_before_its_start)
    d.part(_seeks_not_by_the_time, lead, follow, needs=_waits_before_its_start)
    d.part(_in_the_parameters_window, follow, needs=_lined_up_where_they_are)
    d.part(_cleared, lead, follow)


def _lined_up_where_they_are(d, lead, follow):
    d.stays(
        "nothing to clear",
        lambda: not d.managers.actions.by_id["sync.offset.clear_all"].is_enabled,
        0.8,
    )
    d.act(lead, "sync.offset.line_up")
    d.check(
        "lined up where they are",
        (lead.sync.offset, follow.sync.offset) == (0, -3000),
        [lead.sync.offset, follow.sync.offset],
    )
    d.check(
        "seeks synced by the time",
        d.ask("video_blocks.is_seek_sync", SeekSyncMode.TIMECODE),
    )
    d.check(
        "the offset on its bar",
        follow.overlay.offset_tag.text == "-0:03"
        and lead.overlay.offset_tag.text == "",
        [follow.overlay.offset_tag.text, lead.overlay.offset_tag.text],
    )
    follow.overlay_control.show()
    d.pump(0.3)
    d.shot("offset-on-the-bar", follow)


def _a_step_moves_it_alone(d, lead, follow):
    """A step moves it alone. Needs the offset, both paused where they were lined up."""

    d.act(follow, "sync.offset.forward.100_ms")
    d.wait_until(lambda: abs(follow.time - 7100) < 60, "moved by the step")
    d.check("the other stays", abs(lead.time - 10_000) < 60, lead.time)
    d.act(follow, "sync.offset.back.100_ms")
    d.check("back to -0:03", follow.sync.offset == -3000, follow.sync.offset)


def _waits_before_its_start(d, lead, follow):
    """Sought before its start: it waits, then starts on time. Needs the offset, both
    paused."""

    lead.play_pause()
    d.wait_until(lambda: not lead.video_params.is_paused, "playing")
    lead.manual_seek("seek.to", 1000)
    d.wait_until(lambda: follow.sync.hold == SyncHold.WAITING, "waiting")
    d.check_soon(
        "says when it starts",
        lambda: follow.overlay.label_info.text.startswith("Starts in"),
        lambda: follow.overlay.label_info.text,
        timeout=0.5,
    )
    d.wait_until(lambda: not follow.sync.is_held, "started", timeout=5)
    d.check("started at its start", follow.time < 700, follow.time)
    _in_step(d, lead, follow, "in step once started")


def _held_past_its_end(d, lead, follow):
    """Past its end: held on its last frame. Needs the offset, both playing."""

    lead.manual_seek("seek.to", 40_000)
    d.wait_until(lambda: follow.sync.hold == SyncHold.ENDED, "held at its end")
    d.pump(1.5)
    d.check(
        "still on its last frame",
        follow.is_video_initialized
        and follow.sync.is_held
        and follow.video_params.is_paused
        and 19_000 < follow.time < 20_000,
        d.state(follow),
    )

    # back in: playing again
    lead.manual_seek("seek.to", 12_000)
    d.wait_until(
        lambda: not follow.sync.is_held and not follow.video_params.is_paused,
        "back in, playing",
    )
    _in_step(d, lead, follow, "in step back in")


def _held_at_its_end_not_looped(d, lead, follow):
    """Played to its end as the other plays on: held there, not looped. Needs the
    offset, both playing."""

    lead.manual_seek("seek.to", 21_500)
    d.wait_until(
        lambda: follow.sync.hold == SyncHold.ENDED,
        "held at its end, played there",
        timeout=6,
    )
    d.pump(0.8)
    d.check(
        "on its last frame, not looped",
        follow.video_params.is_paused and follow.time > 19_000,
        d.state(follow),
    )
    lead.manual_seek("seek.to", 12_000)
    d.wait_until(
        lambda: not follow.sync.is_held and not follow.video_params.is_paused,
        "back in after its end, playing",
    )


def _frame_step(d, lead, follow):
    """A frame step. Needs the offset, both playing."""

    d.act(lead, "seek.next_frame")
    d.pump(0.5)
    d.act(lead, "seek.next_frame")
    d.wait_until(
        lambda: lead.video_params.is_paused and follow.video_params.is_paused,
        "both paused by the step",
    )
    d.pump(1.0)
    d.check("a step followed", abs(_gap(lead, follow)) < 300, _gap(lead, follow))


def _play_lines_it_up_again(d, lead, follow):
    """Put elsewhere alone, then played: lined up again. Needs the offset, both
    paused."""

    follow.seek.to(15_000)
    d.pump(1.0)
    lead.play_pause()
    d.wait_until(
        lambda: not lead.video_params.is_paused and not follow.video_params.is_paused,
        "both playing",
    )
    _in_step(d, lead, follow, "Play lined it up")


def _reloaded_at_its_end(d, lead, follow):
    """Loaded again while held at its end, 0.25 s before it: still held, back in with
    the others. Needs the offset, both playing."""

    lead.manual_seek("seek.to", 40_000)
    d.wait_until(lambda: follow.sync.hold == SyncHold.ENDED, "held at its end")
    d.act(follow, "video.reload")
    d.wait_until(lambda: follow.is_video_initialized, "reloaded at its end", timeout=15)
    d.wait_until(lambda: follow.video_params.is_paused, "paused there again")
    d.stays(
        "still held at its end, paused",
        lambda: follow.sync.hold == SyncHold.ENDED and follow.video_params.is_paused,
        0.5,
        lambda: d.state(follow),
    )
    lead.manual_seek("seek.to", 12_000)
    d.wait_until(
        lambda: not follow.sync.is_held and not follow.video_params.is_paused,
        "back in after the reload, playing",
    )


def _reloaded_with_the_others_back_at_once(d, lead, follow):
    """The same with the others back at once, its pause still on its way: a few
    times, as it is a matter of milliseconds. Needs the offset, both playing."""

    for turn in range(1, 5):
        lead.manual_seek("seek.to", 40_000)
        d.wait_until(lambda: follow.sync.hold == SyncHold.ENDED, "held once more")
        d.act(follow, "video.reload")
        d.wait_until(lambda: follow.is_video_initialized, "reloaded", timeout=15)
        lead.manual_seek("seek.to", 12_000)
        d.check_soon(
            f"back in at once, playing, {turn}",
            lambda: not follow.sync.is_held and not follow.video_params.is_paused,
            lambda: d.state(follow),
        )


def _reloaded_while_waiting(d, lead, follow):
    """Loaded again while waiting, the others paused: still waiting, and starting
    with them. Needs the offset, both playing."""

    lead.manual_seek("seek.to", 0)
    d.wait_until(lambda: follow.sync.hold == SyncHold.WAITING, "waiting")
    lead.play_pause()
    d.wait_until(lambda: lead.video_params.is_paused, "the others paused")
    d.act(follow, "video.reload")
    d.wait_until(lambda: follow.is_video_initialized, "reloaded", timeout=15)
    d.wait_until(lambda: follow.video_params.is_paused, "paused again, reloaded")
    d.stays(
        "still waiting, paused",
        lambda: follow.sync.hold == SyncHold.WAITING and follow.video_params.is_paused,
        0.5,
        lambda: d.state(follow),
    )
    lead.play_pause()
    d.wait_until(
        lambda: not follow.sync.is_held and not follow.video_params.is_paused,
        "started after the reload",
        timeout=8,
    )
    _in_step(d, lead, follow, "in step after the reload")


def _seeks_not_by_the_time(d, lead, follow):
    """Seeks no longer by the time: nothing held, Play and Pause for all again. Needs
    the offset, both playing."""

    lead.manual_seek("seek.to", 40_000)
    d.wait_until(lambda: follow.sync.hold == SyncHold.ENDED, "held at its end")
    d.act(lead, "sync.seek.off")
    d.check("let go", not follow.sync.is_held)
    d.wait_until(lambda: not follow.video_params.is_paused, "playing on its own")
    d.check("its offset off the bar", follow.overlay.offset_tag.text == "")
    d.act(lead, "sync.seek.timecode")
    lead.manual_seek("seek.to", 12_000)
    d.wait_until(
        lambda: not follow.video_params.is_paused and abs(_gap(lead, follow)) < 300,
        "lined up again",
    )


def _in_the_parameters_window(d, follow):
    """The Parameters window. Needs the offset."""

    window = open_parameters(d, follow, "jump")
    page = window.playback_page
    d.check(
        "it shows the offset", page.offset_box.text() == "-0:03", page.offset_box.text()
    )
    d.shot("parameters-offset", window)

    type_in(d, page.offset_box, "-0:02")
    d.check_soon(
        "set there", lambda: follow.sync.offset == -2000, lambda: follow.sync.offset
    )
    window.close()


def _cleared(d, lead, follow):
    d.act(lead, "sync.offset.clear_all")
    d.check("cleared", not any(cell.sync.offset for cell in d.cells))
    d.check("off its bar", follow.overlay.offset_tag.text == "")
