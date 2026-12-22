"""Duplicate: the video again in a new cell after its own, where it is,
paused as it is, zoomed as it is, and muted, the first one keeping its
sound. In Fit Shapes the copy comes in with Reorder to Fit left on. A full
Fixed Grid says there is no room; one with room puts the copy after the
cell copied. In Single Mode it comes in as any new video does, leaving
Single Mode. In Free Tiles with no room, arranging the tiles is asked for,
and turned down, no copy is made; with room, the copy gets a tile of its
own. Where the tiles are as Arrange left them, or in Mosaic, they are
arranged anew without asking.
"""

from PyQt6.QtWidgets import QLabel

from gridplayer.models.grid_state import GridState
from gridplayer.params.static import GridMode


def _names(d):
    return [
        b.video_params.uri.name
        for b in d.ctx.video_blocks.blocks_for_ids(d.managers.grid.layout_order())
    ]


def _by_name(d, name):
    return next(b for b in d.cells if b.video_params.uri.name == name)


def _copies(d, name):
    return [b for b in d.cells if b.video_params.uri.name == name]


def _says(text):
    def inspect(window):
        said = " ".join(label.text() for label in window.findChildren(QLabel))
        assert text in said, said

    return inspect


def _asked(d, do) -> list[str]:
    """The windows that came up while doing it, closed at once."""

    from PyQt6.QtCore import QTimer

    asked = []
    before = set(d.windows())

    def look():
        for window in d.windows():
            if window not in before:
                asked.append(type(window).__name__)
                window.close()

    QTimer.singleShot(500, look)
    do()
    d.pump(0.7)
    return asked


def scenario(d):
    d.open(*d.media.clips)
    d.wait_until(lambda: len(d.cells) == 3, "three cells")
    d.wait_until(lambda: all(c.is_video_initialized for c in d.cells), "loaded")

    # Fit Shapes, reordered: a copy doesn't turn Reorder to Fit off, as a
    # drop on a place does
    d.managers.grid.cmd_set_grid_mode(GridMode.AUTO_SHAPES)
    if not d.managers.grid.is_reordered():
        d.managers.grid.cmd_switch_is_grid_reorder()
    d.pump(0.3)

    # the middle one: halfway, paused, zoomed in, with its sound
    middle = _by_name(d, "b.mp4")
    d.act(middle, "seek.to_percent.50")
    d.run(middle, "active_block.do", "set_pause", True)
    d.wait_until(lambda: middle.video_params.is_paused, "paused")
    if middle.video_params.is_muted:
        d.act(middle, "audio.mute_unmute")
    d.act(middle, "view.zoom.in")
    d.pump(0.5)
    position = middle.time

    d.act(middle, "video.duplicate")
    d.wait_until(lambda: len(d.cells) == 4, "copied")
    copy = next(b for b in _copies(d, "b.mp4") if b is not middle)
    d.check("Reorder to Fit still on", d.managers.grid.is_reordered())
    d.wait_until(lambda: copy.is_video_initialized, "the copy loaded")
    # as the player has it, once it has had time to say
    d.pump(1.0)
    d.check("paused", copy.video_params.is_paused)
    d.check("where it was", abs(copy.time - position) < 500, (copy.time, position))
    d.check(
        "zoomed as it is",
        copy.video_params.scale == middle.video_params.scale > 1,
        (copy.video_params.scale, middle.video_params.scale),
    )
    d.check("the copy muted", copy.video_params.is_muted)
    d.check("the first one keeps its sound", not middle.video_params.is_muted)
    d.shot("1_fit_shapes")

    # a Fixed Grid 2x2, full: no room, said so
    d.managers.grid.apply_grid_config(
        GridState(mode=GridMode.FIXED, rows=2, cols=2, preallocate=True)
    )
    d.pump(0.5)
    d.through_modal(
        lambda: d.act(copy, "video.duplicate"),
        "2_no_room",
        inspect=_says("No room for a copy. Make the grid bigger."),
    )
    d.check("still four", len(d.cells) == 4, len(d.cells))

    # 2x3, with room: right after the one copied
    d.managers.grid.apply_grid_config(
        GridState(mode=GridMode.FIXED, rows=2, cols=3, preallocate=True)
    )
    d.pump(0.5)
    before = _names(d)
    d.act(_by_name(d, "a.mp4"), "video.duplicate")
    d.wait_until(lambda: len(d.cells) == 5, "copied in the Fixed Grid")
    after = _names(d)
    at = before.index("a.mp4")
    d.check(
        "right after a.mp4",
        after[at : at + 2] == ["a.mp4", "a.mp4"],
        (before, after),
    )
    d.shot("3_fixed")

    # Single Mode, the grid's last cell free: in as a new video, which
    # leaves Single Mode, as any video added or closed does
    d.act(d.cells[0], "single_mode.toggle")
    d.pump(0.5)
    d.check("Single Mode", d.managers.single_mode.is_on)
    d.act(d.managers.active_block.block, "video.duplicate")
    d.wait_until(lambda: len(d.cells) == 6, "copied in Single Mode")
    d.pump(0.5)
    d.check("out of Single Mode", not d.managers.single_mode.is_on)
    d.shot("4_after_single_mode")

    # Free Tiles, the six filling the window: asked to arrange them, and
    # with that turned down, no copy
    d.managers.grid.cmd_set_grid_mode(GridMode.FREE)
    d.pump(0.5)
    d.through_modal(
        lambda: d.act(_by_name(d, "c.mp4"), "video.duplicate"),
        "6_free_tiles_no_room",
        inspect=_says("No room for the new videos."),
    )
    d.pump(0.5)
    d.check("still six", len(d.cells) == 6, len(d.cells))

    # one closed: room for a tile of its own
    d.act(_by_name(d, "c.mp4"), "video.close")
    d.wait_until(lambda: len(d.cells) == 5, "one closed")
    d.act(_by_name(d, "b.mp4"), "video.duplicate")
    d.wait_until(lambda: len(d.cells) == 6, "copied in Free Tiles")
    d.pump(0.5)
    d.check("three of b.mp4", len(_copies(d, "b.mp4")) == 3)
    d.shot("7_free_tiles")

    # tiles as Arrange left them, or Mosaic: nothing placed by hand to
    # lose, so all arranged anew without asking
    d.act(d.cells[0], "tiles.arrange")
    d.pump(0.5)
    d.check(
        "not asked, arranged",
        not _asked(d, lambda: d.act(_by_name(d, "a.mp4"), "video.duplicate")),
    )
    d.wait_until(lambda: len(d.cells) == 7, "copied in arranged Free Tiles")
    d.managers.grid.cmd_set_grid_mode(GridMode.MOSAIC)
    d.pump(0.5)
    d.check(
        "not asked, Mosaic",
        not _asked(d, lambda: d.act(_by_name(d, "a.mp4"), "video.duplicate")),
    )
    d.wait_until(lambda: len(d.cells) == 8, "copied in Mosaic")
    d.pump(0.5)
    d.shot("8_mosaic")
