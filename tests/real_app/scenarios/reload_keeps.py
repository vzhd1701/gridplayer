"""Reload All opens the same videos again: the snapshots, the grid's undo and
Single Mode stay as they were, with the same video shown big, in the strip
too, and the others playing again once Single Mode is left."""

from PyQt6.QtCore import QCoreApplication, QEvent


def _ids(d):
    return [c.video_id for c in d.cells]


def _reload(d):
    old = list(d.cells)
    d.act(old[0], "video.reload.all")
    d.wait_until(lambda: len(d.cells) == 3 and not set(old) & set(d.cells), "new cells")
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "loaded again")
    # the old ones gone for good, as they are in the app's own event loop
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    d.pump(0.5)


def _shown(d):
    return [c.video_id for c in d.cells if c.isVisible()]


def _paused(d):
    return [c.video_id for c in d.cells if c.video_params.is_paused]


def scenario(d):
    commands = d.ctx.commands

    d.open(*d.media.clips)
    d.wait_until(lambda: len(d.cells) == 3, "three cells")
    d.wait_until(lambda: all(c.is_playable for c in d.cells), "loaded")
    d.wait_until(lambda: not _paused(d), "playing")
    ids = _ids(d)

    d.act(d.cells[0], "snapshots.save.1")
    before = d.managers.grid.grid_state().copy()
    d.act(d.cells[0], "grid.mode.free_tiles")
    d.pump(0.3)
    d.check("something to undo", d.managers.grid.can_undo())

    _reload(d)
    d.check("the same videos", _ids(d) == ids, _ids(d))
    d.check("in sight", _shown(d) == ids, _shown(d))
    d.check("the snapshot kept", d.ask("snapshots.has", 1))
    d.check("undo kept", d.managers.grid.can_undo())

    d.act(d.cells[0], "grid.undo")
    d.pump(0.3)
    d.check(
        "undone",
        d.managers.grid.grid_state().mode == before.mode,
        d.managers.grid.grid_state().mode,
    )
    d.act(d.cells[0], "snapshots.load.1")
    d.pump(0.5)
    d.check("the snapshot loads", len(d.cells) == 3)

    big = ids[1]
    d.act(d.cells[1], "single_mode.toggle")
    d.pump(0.5)
    others = [i for i in ids if i != big]
    d.check("the others paused", _paused(d) == others, _paused(d))

    sizes = [c.height() for c in d.cells]
    _reload(d)
    d.check("still Single Mode", d.managers.single_mode.is_on)
    # those out of sight too: a stream picks its size by it
    d.check("as big as they were", [c.height() for c in d.cells] == sizes, sizes)
    d.check(
        "the same one big", d.managers.single_mode.single_mode_video().video_id == big
    )
    d.check("only it in sight", _shown(d) == [big], _shown(d))
    d.check("the others still paused", _paused(d) == others, _paused(d))
    d.shot("single")

    d.act(d.cells[1], "single_mode.toggle")
    d.wait_until(lambda: not _paused(d), "all playing once left")
    d.check("all in sight", _shown(d) == ids, _shown(d))

    d.act(d.cells[1], "single_mode.toggle")
    d.act(d.cells[1], "single_mode.strip.swap")
    d.pump(0.5)
    _reload(d)
    d.check("Single Mode with the strip", d.managers.single_mode.is_on)
    d.check(
        "the big one again", d.managers.single_mode.single_mode_video().video_id == big
    )
    d.check("the strip in sight", _shown(d) == ids, _shown(d))
    d.shot("strip")

    # left at once, the others still loading
    d.act(d.cells[1], "single_mode.strip.off")
    d.pump(0.5)
    d.check("the others paused again", _paused(d) == others, _paused(d))
    commands.resolve("video_blocks.reload")()
    d.check("still loading", not any(c.is_playable for c in d.cells))
    loads = []
    for c in d.cells:
        c.load_video.connect(lambda _media, i=c.video_id: loads.append(i))
    commands.resolve("single_mode.toggle")()
    _all_play(d, "left while loading")
    d.check("no load begun over another", not loads, loads)

    # paused as the window was minimized, reloaded, and brought back
    if not d.ask("window_state.is_pause_minimized"):
        commands.resolve("window_state.toggle_pause_minimized")()
    d.player.showMinimized()
    d.pump(0.5)
    d.check("paused in the background", _paused(d) == ids, _paused(d))
    _reload(d)
    d.check("reloaded paused", _paused(d) == ids, _paused(d))
    d.player.showNormal()
    _all_play(d, "brought back")


def _all_play(d, when):
    d.wait_until(lambda: all(c.is_playable for c in d.cells), f"loaded, {when}")
    d.pump(1)
    times = [c.time for c in d.cells]
    d.wait_until(
        lambda: all(c.time != t for c, t in zip(d.cells, times, strict=True)),
        f"every video moving, {when}",
    )
    d.check(f"none paused, {when}", not _paused(d), _paused(d))
