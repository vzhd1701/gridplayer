"""The subtitles on the mpv driver, through the app's own menus: the file's tracks,
files kept beside a video and a VobSub pair, what's picked coming back after a
reload, delays and character sets, what they look like changing as it plays, and
staying on show and the right way round whatever the view does to the picture.
mpv's own word is what's checked for the text, the picture for the rest. How it all
compares with VLC is in docs/findings/MPV.md.
"""

import shutil

from PyQt6.QtCore import QRect
from PyQt6.QtGui import QColor

from gridplayer.models.subtitle_selection import SubtitleExternal, SubtitleTrackId
from gridplayer.mpv_player import abilities
from gridplayer.params.static import VideoTransform
from tests.real_app.composed import is_direct
from tests.real_app.media import ffmpeg, pattern
from tests.real_app.support.cells import close_video, open_video, reload_video
from tests.real_app.support.corners import (
    corners_after,
    corners_clip,
    corners_of,
    corners_on_show,
)
from tests.real_app.support.pictures import grab_cell, take_screenshot
from tests.real_app.support.players import mpv_of

SETTINGS = {
    "player/video_driver": "mpv_hw",
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/initial_state": "playing",
}

# what's lit enough to be the line on a black picture
LIT = 300


def scenario(d):
    _the_files_tracks(d)
    _files_beside_it(d)
    _vobsub(d)
    _character_sets(d)
    _tracks_with_nothing_to_name_them(d)
    _style_as_it_plays(d)
    _kept_on_show(d)


def _says(d, b, text):
    # the lines leave half a second between them
    d.wait_until(
        lambda: str(mpv_of(b).sub_text or "").startswith(text), f"{text} shows"
    )


def _the_files_tracks(d):
    b = open_video(d, d.media.feature)

    d.check("nothing shows to begin with", b.subtitles.track_showing == -1)
    d.check("both tracks are listed", len(b.subtitles.tracks) == 2, b.subtitles.tracks)

    d.choose(b, "active_block.subtitle_track_menu", "French")
    _says(d, b, "Francais")
    reload_video(d, b)
    _says(d, b, "Francais")

    d.choose(b, "active_block.subtitle_track_menu", "Off")
    d.wait_until(lambda: not mpv_of(b).sub_text, "nothing shows")
    reload_video(d, b)
    d.check("still off", b.subtitles.track_showing == -1, b.subtitles.track_showing)

    # the file marks the first
    d.choose(b, "active_block.subtitle_track_menu", "Default")
    _says(d, b, "English")
    reload_video(d, b)
    _says(d, b, "English")

    b.subtitles.set_languages("fr")
    b.subtitles.apply_preference()
    _says(d, b, "Francais")
    reload_video(d, b)
    _says(d, b, "Francais")

    b.subtitles.set_languages("ja")
    d.wait_until(lambda: not mpv_of(b).sub_text, "none in the language asked for")

    d.act(b, "subtitles.delay.later")
    delay = b.video_params.subtitle_delay_ms
    d.wait_until(lambda: _is_delayed(b, delay), "mpv moves them")
    reload_video(d, b)
    d.check("and after a reload", _is_delayed(b, delay), mpv_of(b).sub_delay)
    d.act(b, "subtitles.delay.reset")
    d.wait_until(lambda: mpv_of(b).sub_delay == 0, "and back")

    close_video(d, b)


def _is_delayed(b, delay_ms) -> bool:
    return abs(mpv_of(b).sub_delay * 1000 - delay_ms) < 1


def _files_beside_it(d):
    folder = d.out / "beside"
    shutil.copytree(d.media.feature.parent, folder)
    video = folder / d.media.feature.name

    german = folder / "feature.de.srt"
    italian = folder / "feature.it.srt"
    italian.write_text(_srt("Italiano"), encoding="utf-8")

    # told apart by more than the name without its extension
    twin_srt, twin_vtt = folder / "twin.srt", folder / "twin.vtt"
    twin_srt.write_text(_srt("Twin srt"), encoding="utf-8")
    twin_vtt.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:01:00.000\nTwin vtt\n", encoding="utf-8"
    )

    b = open_video(d, video)

    d.choose(b, "active_block.subtitle_track_menu", "Detect Subtitle Files")
    d.wait_until(lambda: b.subtitles.discovered_files, "German is found")

    at = b.time
    d.choose(b, "active_block.subtitle_track_menu", "German")
    _says(d, b, "Deutsch")
    d.check("with no reload and no jump", b.time >= at, (at, b.time))
    d.check(
        "it's known by its file",
        list(b.subtitles.external_tracks.values()) == [german],
        b.subtitles.external_tracks,
    )

    reload_video(d, b)
    _says(d, b, "Deutsch")

    d.choose(b, "active_block.subtitle_track_menu", "French")
    _says(d, b, "Francais")
    b.subtitles.show_external(str(german))
    _says(d, b, "Deutsch")

    b.subtitles.add_external([italian])
    _says(d, b, "Italiano")
    reload_video(d, b)
    _says(d, b, "Italiano")
    b.subtitles.show_external(str(german))
    _says(d, b, "Deutsch")

    d.choose(b, "active_block.subtitle_track_menu", "Remove External Subtitles")
    d.wait_until(lambda: not b.video_params.external_subtitles, "they're let go of")
    d.wait_until(lambda: b.is_playable, "it plays on after the reload")
    d.check("back to its own two", len(b.subtitles.tracks) == 2, b.subtitles.tracks)

    b.subtitles.add_external([twin_srt, twin_vtt])
    d.wait_until(lambda: len(b.subtitles.external_tracks) == 2, "both on")
    b.subtitles.show_external(str(twin_vtt))
    _says(d, b, "Twin vtt")
    reload_video(d, b)
    _says(d, b, "Twin vtt")
    b.subtitles.remove_external()
    d.wait_until(lambda: b.is_playable, "they're gone")

    # the video plays on as it was
    broken = folder / "broken.srt"
    broken.write_bytes(b"\x00\x01\x02 nothing anyone could read")
    b.subtitles.add_external([broken])
    d.stays(
        "a file with no subtitles in it", lambda: not b.subtitles.external_track_ids, 1
    )
    d.check("it still plays", b.is_playable)
    reload_video(d, b)
    d.check("nor does it stop a load", b.is_playable)

    close_video(d, b)


def _srt(text):
    return f"1\n00:00:00,000 --> 00:01:00,000\n{text}\n"


def _vobsub(d):
    folder = d.out / "vobsub"
    folder.mkdir(exist_ok=True)

    video = _black_clip(d, folder / "dvd.mkv", "640x360")
    index = folder / "dvd.idx"
    _write_vobsub(index, ("en", "de"))

    b = open_video(d, video)

    if not abilities.known().reads_subtitle_file(index):
        _greyed_out(d, b, index)
        close_video(d, b)
        return

    b.subtitles.add_external([index])
    d.wait_until(lambda: len(b.subtitles.external_track_ids) == 2, "its two tracks")
    d.wait_until(lambda: _lit(b) > 0, "its first shows")

    _, second = b.subtitles.external_track_ids

    b.subtitles.set_track(second)
    selection = b.video_params.subtitle_selection
    d.check(
        "the second of the file is what's remembered",
        selection == SubtitleExternal(file=index, track=1),
        selection,
    )

    reload_video(d, b)
    d.check("and picked again", mpv_of(b).sid == second, mpv_of(b).sid)
    # told only when it's opened with the video: mpv forgets it for a file added later
    d.check("it says what it is", b.subtitles.external_track_name(second) == "German")
    d.wait_until(lambda: _lit(b) > 0, "and shown")

    close_video(d, b)


def _greyed_out(d, b, file):
    """A file beside the video this libmpv can't read (VobSub in MPVKit's, on macOS):
    offered, greyed out."""

    d.run(b, "active_block.do", "subtitles.set_external_autodiscover", True)
    d.wait_until(lambda: file in b.subtitles.offered_files, f"{file.name} is offered")

    rows = [row for _, row in d._menu(b, "active_block.subtitle_track_menu") if row]
    row = next(r for r in rows if r["func"][2:] == (str(file),))
    d.check(f"{file.name}: greyed out", not d.ctx.commands.resolve(row["enable_if"])())


def _character_sets(d):
    folder = d.out / "sets"
    folder.mkdir(exist_ok=True)

    video = _black_clip(d, folder / "text.mkv", "320x180")

    for name, codec, encoding, text in (
        ("cyrillic.srt", "cp1251", "Windows-1251", "Привет"),
        ("japanese.srt", "iso2022_jp_2", "ISO-2022-JP-2", "こんにちは"),
    ):
        file = folder / name
        file.write_bytes(_srt(text).encode(codec))

        _in_character_set(d, video, file, encoding, text)


def _in_character_set(d, video, file, encoding, text):
    b = open_video(d, video)

    b.subtitles.add_external([file])
    d.wait_until(lambda: b.subtitles.external_track_ids, f"{file.name} is on")
    b.subtitles.set_encoding(encoding)
    d.wait_until(
        lambda: b.is_playable and encoding in mpv_of(b).sub_codepage, "read again"
    )
    _says(d, b, text)

    close_video(d, b)


def _tracks_with_nothing_to_name_them(d):
    folder = d.out / "unnamed"
    folder.mkdir(exist_ok=True)

    for number in (1, 2):
        (folder / f"{number}.srt").write_text(_srt(f"Track {number}"), encoding="utf-8")

    ffmpeg(
        *pattern(60, "320x180", "color"),
        "-i", "1.srt", "-i", "2.srt", "-map", "0:v", "-map", "1", "-map", "2",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:s", "srt", "plain.mkv",
        cwd=folder,
    )  # fmt: skip

    b = open_video(d, folder / "plain.mkv")

    second = list(b.subtitles.tracks)[1]
    b.subtitles.set_track(second)
    _says(d, b, "Track 2")

    selection = b.video_params.subtitle_selection
    d.check(
        "it's where it comes that's kept",
        isinstance(selection, SubtitleTrackId) and selection.position == 1,
        selection,
    )

    reload_video(d, b)
    _says(d, b, "Track 2")

    # what a playlist saved on VLC has, which counts every kind of track together
    b.video_params.subtitle_selection = SubtitleTrackId(id=4, position=1)
    reload_video(d, b)
    _says(d, b, "Track 2")

    close_video(d, b)


def _showing_the_line(d, size):
    folder = d.out / f"line_{size}"
    folder.mkdir(exist_ok=True)

    b = open_video(d, _black_clip(d, folder / "line.mkv", size, "A line of text"))
    b.subtitles.set_track(next(iter(b.subtitles.tracks)))
    d.wait_until(lambda: _lit(b) > 0, "the line shows")

    return b


def _style_as_it_plays(d):
    from gridplayer.models.subtitle_style import SubtitleStyle

    b = _showing_the_line(d, "640x360")
    mpv_before = mpv_of(b)

    b.subtitles.set_style(SubtitleStyle(color="#ff0000"))
    d.wait_until(lambda: _is_line(b, QColor("#ff0000")), "it turns red")
    d.check("with no reload", mpv_of(b) is mpv_before)

    b.subtitles.set_style(SubtitleStyle())
    d.wait_until(lambda: _is_line(b, QColor("#ffffff")), "and back")

    small = _lit(b)
    b.subtitles.set_style(SubtitleStyle(size=200))
    d.wait_until(lambda: _lit(b) > small * 2, "bigger")
    b.subtitles.set_style(SubtitleStyle())

    d.check("still with no reload", mpv_of(b) is mpv_before)

    close_video(d, b)


def _kept_on_show(d):
    b = _showing_the_line(d, "640x360")

    d.player.resize(1200, 300)
    d.act(b, "view.mode.fill")
    d.wait_until(lambda: _lit(b) > 0, "in a wide cell, Fill cutting off the bottom")

    # the frame's source goes by a shape the frame isn't in once turned
    b.set_transform(VideoTransform.ROTATE_90)
    d.wait_until(lambda: b.is_playable and _lit(b) > 0, "turned, and much more cut off")
    b.set_transform(VideoTransform.NONE)
    d.wait_until(lambda: b.is_playable and _lit(b) > 0, "and back")

    d.act(b, "view.mode.fit")
    d.player.resize(960, 540)
    d.wait(0.5)

    # it's only the frame's size that waits for a zoom to be over; MPV's Direct
    # output has no frame of the app's to wait for
    settle = getattr(b.video_driver, "_settle_timer", None)
    if settle is not None:
        settle_ms = settle.interval()
        settle.setInterval(60_000)

    for _ in range(4):
        d.act(b, "view.zoom.in")

    # Where mpv places the picture in a window over the part on show (Direct, zoomed
    # in far, or on X11), it lays the line out in that window: nothing to keep up
    if not _is_placed(b):
        d.wait_until(lambda: mpv_of(b).sub_scale < 1, "they keep up as it zooms")
        # past what it takes, mpv would refuse it and leave the line as wide as the
        # picture
        d.wait_until(lambda: mpv_of(b).sub_margin_x > 25, "kept to what's on show")
    if settle is not None:
        settle.setInterval(settle_ms)
        settle.start()

    d.wait_until(lambda: _lit(b) > 0, "zoomed in")
    d.act(b, "view.zoom.reset")

    close_video(d, b)

    # a flip is of the picture, and the picture here is black
    b = _showing_the_line(d, "640x360")
    d.wait(0.5)
    plain = grab_cell(b)

    b.set_transform(VideoTransform.HFLIP)
    d.wait_until(lambda: b.is_playable and _lit(b) > 0, "flipped")
    d.wait(0.5)
    difference, lit = _difference(plain, grab_cell(b)), _lit(b)
    d.check("the line isn't", difference < lit / 20, (difference, lit))

    close_video(d, b)

    _flips_with_a_line(d)

    # a small picture drawn big, to keep the text sharp only while there is some;
    # mpv draws at its window's size on Direct
    b = _showing_the_line(d, "160x90")
    if is_direct(b):
        close_video(d, b)
        return

    surface = b.video_driver.video_surface
    d.wait_until(lambda: surface.frame_size()[0] > 160, "as big as the cell")

    d.choose(b, "active_block.subtitle_track_menu", "Off")
    d.wait_until(lambda: surface.frame_size()[0] == 160, "only as big as it is")

    close_video(d, b)


def _flips_with_a_line(d):
    """Whether mpv flips the picture or it's painted flipped, it comes out the same."""

    line = d.out / "corners_line.srt"
    line.write_text(_srt("A line"), encoding="utf-8")

    for file_turn in (VideoTransform.NONE, VideoTransform.ROTATE_90):
        b = open_video(d, corners_clip(d, file_turn))
        b.subtitles.add_external([line])
        d.wait_until(lambda b=b: b.subtitles.external_track_ids, "the line is on")

        for transform in (VideoTransform.HFLIP, VideoTransform.TRANSPOSE):
            what = f"file {file_turn.name}, {transform.name}"
            expected = corners_after(transform, file_turn)

            b.set_transform(transform)
            d.wait_until(
                lambda b=b, t=transform: (
                    b.is_playable and b.video_params.transform == t
                ),
                f"{what} is on",
            )
            surface = b.video_driver.video_surface
            # on Direct mpv always flips it, line or not
            is_flipped_by_mpv = is_direct(b)

            if not is_flipped_by_mpv:
                d.wait_until(
                    lambda s=surface: s._is_flip_in_mpv, f"{what}: mpv flips it"
                )
            d.wait_until(
                lambda b=b, e=expected: corners_on_show(b) == e,
                f"{what}: with the line, as it should be",
            )

            image = take_screenshot(d, b)
            whole = QRect(0, 0, image.width(), image.height())
            d.check(
                f"{what}: and the screenshot",
                corners_of(image, whole) == expected,
                (corners_of(image, whole), expected),
            )

            d.choose(b, "active_block.subtitle_track_menu", "Off")
            if not is_flipped_by_mpv:
                d.wait_until(
                    lambda s=surface: not s._is_flip_in_mpv, f"{what}: painted"
                )
            d.wait_until(
                lambda b=b, e=expected: corners_on_show(b) == e,
                f"{what}: with none, as it should be",
            )

            b.subtitles.show_external(str(line))
            if not is_flipped_by_mpv:
                d.wait_until(lambda s=surface: s._is_flip_in_mpv, f"{what}: mpv again")

        close_video(d, b)


def _is_placed(b) -> bool:
    """Whether mpv places the picture in a window over the part on show: see
    WindowPicture."""

    frame = b.video_driver

    return is_direct(b) and frame._surface_view().window_picture is not None


def _black_clip(d, path, size, line="A line"):
    srt = path.with_suffix(".line.srt")
    srt.write_text(_srt(line), encoding="utf-8")

    ffmpeg(
        *pattern(60, size, "color"),
        "-i", srt.name, "-map", "0:v", "-map", "1", "-c:v", "libx264",
        "-preset", "ultrafast", "-c:s", "srt", "-metadata:s:s:0", "language=eng",
        path.name, cwd=path.parent,
    )  # fmt: skip

    srt.unlink()

    return path


def _every_other_pixel(image):
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            yield x, y


def _lit(b) -> int:
    image = grab_cell(b)

    return sum(
        1
        for x, y in _every_other_pixel(image)
        if _brightness(image.pixelColor(x, y)) > LIT
    )


def _brightness(color) -> int:
    return color.red() + color.green() + color.blue()


def _is_line(b, color) -> bool:
    """Whether the brightest of what's on show is this colour."""

    image = grab_cell(b)
    brightest = max(
        (image.pixelColor(x, y) for x, y in _every_other_pixel(image)),
        key=_brightness,
    )

    return (
        abs(brightest.red() - color.red()) < 50
        and abs(brightest.green() - color.green()) < 50
        and abs(brightest.blue() - color.blue()) < 50
    )


def _difference(one, other) -> int:
    return sum(
        1
        for x, y in _every_other_pixel(one)
        if abs(_brightness(one.pixelColor(x, y)) - _brightness(other.pixelColor(x, y)))
        > LIT
    )


# -- a VobSub pair, by hand: ffmpeg can't make pictures out of text

_SECTOR = 2048
_PALETTE = ", ".join(["000000", "ffffff"] + ["808080"] * 14)
_BOX_AT, _BOX_W, _BOX_H = 100, 256, 32
_SHOWN_S = 60


def _picture_packet() -> bytes:
    """A white box for a minute: every line one run to its end, in colour 1."""

    lines = b"\x00\x01" * (_BOX_H // 2)
    picture_at = 4
    control_at = picture_at + len(lines) * 2
    right, bottom = _BOX_AT + _BOX_W - 1, _BOX_AT + _BOX_H - 1

    def span(first, last):
        return bytes((first >> 4, (first & 15) << 4 | last >> 8, last & 255))

    start = (
        b"\x01"  # show
        b"\x03\x11\x11"  # every colour is the palette's white
        b"\x04\xff\xff"  # all of it opaque
         b"\x05" + span(_BOX_AT, right) + span(_BOX_AT, bottom)
        + b"\x06" + picture_at.to_bytes(2, "big")
        + (picture_at + len(lines)).to_bytes(2, "big")
        + b"\xff"
    )  # fmt: skip

    stop_at = control_at + 4 + len(start)
    delay = int(_SHOWN_S * 90000 / 1024)

    body = (
        lines * 2
        + b"\x00\x00" + stop_at.to_bytes(2, "big") + start
        + delay.to_bytes(2, "big") + stop_at.to_bytes(2, "big") + b"\x02\xff"
    )  # fmt: skip

    return (picture_at + len(body)).to_bytes(2, "big") + control_at.to_bytes(2, "big") + body  # fmt: skip


def _sector(stream: int) -> bytes:
    """One packet of MPEG-PS, at time 0, padded to the size they come in."""

    pack = b"\x00\x00\x01\xba\x44\x00\x04\x00\x04\x01\x00\x00\x03\xf8"
    time_zero = b"\x21\x00\x01\x00\x01"

    payload = b"\x80\x80\x05" + time_zero + bytes((0x20 + stream,)) + _picture_packet()
    packet = pack + b"\x00\x00\x01\xbd" + len(payload).to_bytes(2, "big") + payload

    padding = _SECTOR - len(packet) - 6

    return packet + b"\x00\x00\x01\xbe" + padding.to_bytes(2, "big") + b"\xff" * padding


def _write_vobsub(index, languages) -> None:
    lines = ["# VobSub index file, v7", "size: 720x480", f"palette: {_PALETTE}", ""]
    pictures = b""

    for stream, language in enumerate(languages):
        lines += [
            f"id: {language}, index: {stream}",
            f"timestamp: 00:00:00:000, filepos: {len(pictures):09x}",
            "",
        ]
        pictures += _sector(stream)

    index.write_text("\n".join(lines), encoding="ascii")
    index.with_suffix(".sub").write_bytes(pictures)
