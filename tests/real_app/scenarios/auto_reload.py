"""Auto Reload is a live stream's: it reloads it, and nothing the cell plays or is after
it. Cancel in the window for all videos leaves their timers."""

# in place of the minutes the timer goes by
SOON_MS = 1500
MINUTES_MS = 7 * 60 * 1000


def _players_seen(d, cell, seconds: float) -> int:
    """How many players the cell had, one after the other."""

    seen = []

    def look():
        driver = cell.video_driver
        if driver is not None and (not seen or seen[-1] is not driver):
            seen.append(driver)

    for _ in range(round(seconds / 0.05)):
        look()
        d.pump(0.05)

    return len(seen)


def _reload_soon(d, cell):
    timer = cell.stream._reload_timer
    d.check("its timer runs", timer.isActive())
    timer.setInterval(SOON_MS)


def scenario(d):
    live = d.serve_live(d.media.hls / "v0")
    d.open(live.url)
    cell = d.wait_for_cell("live.m3u8")
    cell.stream.set_reload_timer(7)

    d.through_modal(
        lambda: d.act(cell, "stream.auto_reload.all"), "QCustomSpinboxInput"
    )
    d.check(
        "Cancel for all: still 7 minutes",
        cell.video_params.auto_reload_timer_min == 7,
        cell.video_params.auto_reload_timer_min,
    )

    before = cell.video_driver
    _reload_soon(d, cell)
    d.check_soon(
        "the live stream is opened again",
        lambda: cell.has_driver and cell.video_driver is not before,
        timeout=20,
    )
    # not opened yet again until it plays: that takes longer on a slow machine
    cell.stream._reload_timer.setInterval(MINUTES_MS)

    d.wait_until(lambda: cell.is_video_initialized, "the live stream plays")
    _reload_soon(d, cell)
    cell.navigation.switch_to(d.media.clips[0])
    d.wait_until(lambda: cell.is_video_initialized and not cell.is_live, "a file plays")
    players = _players_seen(d, cell, 4)
    d.check("a file after it isn't opened again", players == 1, players)

    cell.navigation.switch_to(live.url)
    d.wait_until(lambda: cell.is_video_initialized and cell.is_live, "live again")
    _reload_soon(d, cell)
    d.act(cell, "playback.stop")
    # as a site names it
    cell.title = "The site's title"
    d.stays(
        "a stopped one keeps its title", lambda: cell.title == "The site's title", 4
    )
    d.check("and stays stopped", cell.is_stopped and not cell.has_driver)
