"""The subtitles a site has for a video: a page with a video and a subtitle
track on it, read by yt-dlp. Picking them from the menu, keeping them through
a reload, turning them off, and the languages asked for finding them."""

import shutil

from gridplayer.models.subtitle_selection import SubtitleSite
from gridplayer.utils.players.media_libs import MediaLib
from tests.real_app.support.cells import reload_video
from tests.real_app.support.players import mpv_of

SETTINGS = {
    # yt-dlp reads the page; Streamlink knows nothing of one
    "streaming/resolver_priority": "yt_dlp",
    "video_defaults/initial_state": "playing",
}

PAGE = """<!doctype html>
<html><head><title>Site video</title></head><body>
<video controls src="{video}">
  <track kind="subtitles" srclang="en" label="English" src="en.vtt">
</video>
</body></html>
"""

LINE = "Site line"


def scenario(d):
    site = d.out / "site"
    site.mkdir(exist_ok=True)
    shutil.copy(d.media.folder / "a.mp4", site / "clip.mp4")
    (site / "en.vtt").write_text(_vtt(20), encoding="utf-8")

    # the page as a page, the video a piece at a time, as a player needs it
    pages = d.serve(site)
    video = f"{d.serve_with_ranges(site)}/clip.mp4"
    (site / "page.html").write_text(PAGE.format(video=video), encoding="utf-8")

    d.open(f"{pages}/page.html")
    b = d.wait_for_cell("page.html")

    offers = b.subtitles.site_offers
    d.check(
        "the site's subtitles are listed",
        [(o.language, o.kind, o.ext) for o in offers] == [("en", "own", "vtt")],
        offers,
    )

    d.menu(b, "active_block.subtitle_track_menu")
    d.choose(b, "active_block.subtitle_track_menu", "English")
    _shows(d, b, "they show")
    d.shot("site_subtitles", b)

    d.check(
        "remembered as the site's",
        b.video_params.subtitle_selection == SubtitleSite(language="en"),
        b.video_params.subtitle_selection,
    )

    reload_video(d, b)
    _shows(d, b, "they show again after a reload")

    d.choose(b, "active_block.subtitle_track_menu", "Off")
    d.wait_until(lambda: b.subtitles.track_showing == -1, "nothing shows")

    b.subtitles.set_languages("en")
    d.choose(b, "active_block.subtitle_track_menu", "Preferred")
    _shows(d, b, "the languages asked for find them")

    reload_video(d, b)
    _shows(d, b, "and find them again after a reload")


def _shows(d, b, what):
    # CI's Mac runner has taken over 20 s
    english = SubtitleSite(language="en")
    d.wait_until(lambda: b.subtitles.site_showing == english, what, timeout=60)

    if b.has_driver and b.video_driver.media_lib == MediaLib.MPV:
        mpv = mpv_of(b)
        d.wait_until(
            lambda: str(mpv.sub_text or "").startswith(LINE),
            f"{LINE} shows",
            timeout=60,
        )


def _vtt(seconds):
    cues = "".join(
        f"00:00:{s:02}.000 --> 00:00:{s + 1:02}.900\n{LINE} {s}\n\n"
        for s in range(seconds - 1)
    )
    return f"WEBVTT\n\n{cues}"
