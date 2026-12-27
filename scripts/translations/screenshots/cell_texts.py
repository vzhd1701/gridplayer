"""What a cell says for a moment, for the screenshots run: the notes over
its picture (a bookmark added, a screenshot saved, an effect on), the time
left of a picture, the hint of Zoom to Selection. Each made by the app's
own code, the cell shot with its overlay up.

Called by scenario.py with its capture(name, widget).
"""

from scripts.translations.screenshots.prompts import _set

# where on the clip a bookmark is added and taken away again, and a time
# before it
BOOKMARK_MS = 7000
EARLY_MS = 1000
# a sync offset said, then put back
OFFSET_MS = 2000
# where the run holds every cell (scenario's _hold_still)
HELD_MS = 5000
# the time left a picture's bar shows
STILL_LEFT_MS = 4000


def cell_notes(d, capture, block):
    """block a cell playing a clip, paused, with no bookmark of its own
    at BOOKMARK_MS: left as it was found."""
    from gridplayer.params.static import VideoEndAction
    from gridplayer.widgets.video_block_still import still_txt
    from gridplayer.widgets.video_block_sync import SyncHold

    def shot(name, make):
        """The cell's overlay up, then make() says its piece."""
        block.overlay_control.show()
        make()
        d.pump(0.3)
        capture(f"note-{name}", block)
        block.overlay._hide_info_label()
        d.pump(0.1)

    bookmarker = block.bookmarker

    # one bookmark of the run's own, none past it nor before the start
    block.seek.to(BOOKMARK_MS)
    d.pump(0.5)
    before = list(block.bookmarks)
    shot("bookmark-added", bookmarker.add)
    shot("bookmark-already", bookmarker.add)
    added = [b for b in block.bookmarks if b not in before]
    shot("bookmark-no-next", bookmarker.next)
    block.seek.to(EARLY_MS)
    d.pump(0.5)
    shot("bookmark-no-previous", bookmarker.previous)
    if added:
        index = list(block.bookmarks).index(added[0])
        shot("bookmark-removed", lambda: bookmarker.remove(index))
    shot(
        "bookmark-end-held", lambda: bookmarker.tell_end_held(VideoEndAction.NEXT_FILE)
    )

    shot_part = block.screenshot
    shot("screenshot-saved", lambda: shot_part._saved(None))
    with _set(shot_part, "_is_quiet", True):
        shot("screenshot-failed", lambda: shot_part._report_failure(""))

    picture = block.picture
    shot("effect-on", lambda: picture.toggle("sepia"))
    shot("effect-off", lambda: picture.toggle("sepia"))
    shot("picture-reset", picture.reset)

    sync = block.sync
    offset = block.video_params.sync_offset_ms
    shot("sync-offset", lambda: sync.take_offset(OFFSET_MS, is_silent=False))
    sync.take_offset(offset)
    for hold, name in ((SyncHold.WAITING, "starts-in"), (SyncHold.ENDED, "ended")):
        with _set(sync, "hold", hold):
            shot(f"sync-{name}", lambda: sync._tell(STILL_LEFT_MS))

    shot("added-to-list", lambda: block.navigation.tell_added_to_list(3))

    # a picture's time left, in place of the time on its bar
    overlay = block.overlay
    for action in (
        VideoEndAction.PAUSE,
        VideoEndAction.NEXT_FILE,
        VideoEndAction.STOP,
        VideoEndAction.CLOSE,
    ):
        text = still_txt(action, STILL_LEFT_MS)
        shot(
            f"still-{action.name.lower()}",
            lambda text=text: overlay.set_still_txt(text, True),
        )
    overlay.set_still_txt(None, True)

    zoom = d.player._managers_inst["zoom_select"]
    d.make_active(block)
    zoom.arm()
    d.pump(0.3)
    capture("zoom-select-hint", block)
    zoom.arm()
    d.pump(0.2)

    # back where the run holds every cell
    block.seek.to(HELD_MS)
    d.pump(0.5)
