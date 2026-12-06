"""The subtitle style, each video's own: New Videos' as a video is made, a
change to New Videos leaving the videos open as they are; one video's
changed as it plays, its font too, the other not; New Videos' changed in the
Playlist window and given to the videos here as asked. Told to each video's
player, none opened again. On VLC bold and the font, which its text
renderer reads as it is made, show once the output opens again: the
player's own blink, as for a CPU filter."""

import sys

from gridplayer.models.subtitle_style import SubtitleStyle

# one that every machine running these has, and that looks unlike the usual
FONT = "DejaVu Serif" if sys.platform.startswith("linux") else "Courier New"

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/subtitle_size": 130,
}


def scenario(d):
    d.open(d.media.feature, d.media.feature)
    d.wait_until(
        lambda: len(d.cells) == 2 and all(c.is_playable for c in d.cells),
        "the videos are open",
    )
    a, b = d.cells
    for cell in (a, b):
        d.wait_until(lambda c=cell: len(c.subtitles.tracks) >= 2, "tracks")
        english = next(
            tid for tid, t in cell.subtitles.tracks.items() if t.language == "eng"
        )
        cell.subtitles.set_track(english)
    d.pump(1.5)

    if _told(a) is None:
        d.note("a player in a process of its own: what it was told isn't seen")
    players = [_player_of(c) for c in (a, b)]

    # New Videos', from the start
    d.check(
        "made with New Videos'", [c.subtitles.style.size for c in (a, b)] == [130] * 2
    )
    _wait_told(d, (a, b), (False, 130), "New Videos' told to both")

    # New Videos changed: those open keep theirs
    d.change_setting("video_defaults/subtitle_size", 110)
    d.pump(0.5)
    _wait_told(d, (a, b), (False, 130), "the videos open keep theirs")

    # one video's own, as it plays, its font too
    a.subtitles.set_style(SubtitleStyle(size=220, bold=True, font=FONT))
    _wait_told(d, (a,), (True, 220), "one video's own")
    if _font(a) is not None:
        d.wait_until(lambda: _font(a) == FONT, "its font")
        d.check("the other's not", _font(b) in ("", "sans-serif"), _font(b))
    _wait_told(d, (b,), (False, 130), "the other as it was")
    d.pump(2.5)
    d.shot("1-own", d.player)

    # New Videos changed in the Playlist window, given to those here too
    playlist = d.player._managers_inst["playlist"]
    playlist._give_videos_here({"video_defaults/subtitle_bold": True})
    _wait_told(d, (a, b), (True, None), "given to both")
    d.check(
        "only bold given",
        [c.subtitles.style.size for c in (a, b)] == [220, 130],
    )
    d.check("none opened again", [_player_of(c) for c in (a, b)] == players)
    d.pump(2.5)
    d.shot("2-given", d.player)


def _wait_told(d, cells, wanted, what):
    """wanted: (bold, size), a None for either one's own."""

    if _told(cells[0]) is None:
        return

    def is_told(cell):
        told = _told(cell)
        return all(w is None or w == t for w, t in zip(wanted, told, strict=True))

    d.wait_until(lambda: all(is_told(c) for c in cells), what)


def _player_of(block):
    """Its player, which a reload makes anew."""

    frame = block.video_driver
    name = type(frame).__name__
    if name.startswith("VideoFrameMpv"):
        return frame.video_driver._player
    if name in ("VideoFrameVLCSWSP", "VideoFrameVLCHWSP"):
        return frame.video_driver.player._media_player
    return None


def _told(block):
    """Bold and the size its player was told, as (True, 130); None for a
    player in a process of its own."""

    frame = block.video_driver
    name = type(frame).__name__
    if name.startswith("VideoFrameMpv"):
        player = frame.video_driver._player
        options = player._subtitle_options
        plain = float(player._subtitle_view.height)
        return (
            options["sub-bold"] == "yes",
            round(float(options["sub-scale"]) / plain * 100),
        )
    if name in ("VideoFrameVLCSWSP", "VideoFrameVLCHWSP"):
        told = frame.video_driver.player._subtitle_vars._told
        return (told.get("freetype-bold"), told.get("sub-text-scale"))
    return None


def _font(block):
    """The font its player was told; None for one in a process of its own."""

    frame = block.video_driver
    name = type(frame).__name__
    if name.startswith("VideoFrameMpv"):
        return frame.video_driver._player._subtitle_options["sub-font"]
    if name in ("VideoFrameVLCSWSP", "VideoFrameVLCHWSP"):
        return frame.video_driver.player._subtitle_vars._told.get("freetype-font")
    return None
