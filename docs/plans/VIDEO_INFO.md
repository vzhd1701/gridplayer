# What a video is and how it plays: an Info tab and an on-screen panel

Postponed 2026-12-03. Not started; nothing decided yet.

## Where it came from

- **Issue #185**, "overlay Stream Info": the stream's bitrate, how many audio and video streams it has, and their
  codecs, shown over the cell. Today the codecs show only in the track menus. `ISSUES_REPORT.md` puts it after the
  architecture refactor (overlay wiring, item 18), at 2 to 3 days.
- **ROADMAP, "Playback stats for a cell"** (from the MPV plan, 10.31): a panel over a cell with dropped frames,
  what decodes the video (GPU or CPU, which decoder), frames a second and how much is cached. mpv's own stats
  script stays off: it needs mpv's key bindings, draws into the picture, and costs a thread a video.
- **The Parameters window's Info tab** (talked about 2026-12-03 while planning its other tabs, phase 9 of
  `PICTURE_EFFECTS.md`): moved here, to be built with the panel, as both show the same things.

## What other players show

Two kinds of thing:

- **What the file is:** VLC's Media Information (General, Metadata, Codec Details), MPC-HC's Properties
  (MediaInfo), Kodi's codec info, GNOME Videos' properties. Container, length, size; for each stream its codec,
  size, frame rate, pixel format, channels, sample rate, language.
- **How it is playing now:** mpv's stats (codec, size, frame rate, bitrate; audio's; A/V sync; dropped frames;
  cache fill and how many seconds; frame timings on another page), VLC's Statistics tab (input bitrate, demuxed,
  decoded, frames shown and lost; it reads 0 for some streams and was missing in some 3.0 builds), Kodi's player
  process and debug info (decoder, pixel format, deinterlace method, dropped frames), MPC-HC's Ctrl+J (the
  renderer's stats over the video), IINA's Inspector (tracks and a live status).

Seen in their reports: such counters miss some drops (IINA showed 0 dropped with a tick skipped), and mpv's stats
overlay itself made playback drop frames on a KDE setup. A panel of ours must cost little and say what it can't
know.

## What matters most in a grid

The second kind. The decoder is what limits a big grid (`docs/findings/MPV_PERFORMANCE.md`), and the question is
why one cell stutters or looks worse than the one beside it: a smaller size, a lower bitrate, decoded on the CPU,
frames dropped, a stream at a lower quality, HDR shown washed out.

Comparing cells is what no other player's info does, and what a grid needs.

## The Info tab (Parameters window)

- **Several picked: side by side**, a column per video under its number on the map, values that differ marked.
- **Source:** name, file or URL (Copy, Show in Folder / Open in Browser), size, length, container. A stream: the
  site, its channel and date where the list has them, the quality playing of those there are, what resolved it
  (yt-dlp, Streamlink).
- **Video:** codec and profile, size and shown shape, frame rate, bit depth, HDR or SDR, bitrate.
- **Audio:** codec, channels, sample rate, language; how many tracks. **Subtitles:** the tracks and languages.
- **Playing** (live, once a second, only while the tab is shown): decoding on the GPU or the CPU and with what, the
  driver and output, frames shown a second against the file's, dropped frames (since opened and lately), buffered
  ahead (streams), bitrate now.
- **Copy all as text:** for a bug report.
- **Left out:** a full MediaInfo dump (encoder settings, writing library) and music tags: noise here.

## The on-screen panel (#185, the roadmap's stats)

- Drawn by the app over the cell, as the overlay's other parts, not by mpv into the picture: works on every
  driver, no mpv key bindings, no thread a video.
- Short: the lines #185 asks for (bitrate, streams and their codecs) and the roadmap's (decoder, frames a second,
  dropped, cache). The tab has the rest.
- Turned on per cell (a menu item and a key) and for all ([ALL]).
- Read only while shown, so it costs nothing until then.

One source for both: a part of the block (`video_block_info.py`?) that asks the driver for a snapshot of what it
knows, polled only while the tab or a panel shows it.

## What each driver can say

- **MPV:** nearly all of it, as properties: `video-codec`, `hwdec-current` (already observed), `video-params`
  (pixel format, colour matrix, primaries, transfer, `sig-peak` for HDR), `container-fps`, `estimated-vf-fps`,
  `frame-drop-count`, `decoder-frame-drop-count`, `video-bitrate`, `audio-bitrate`, `audio-params`,
  `demuxer-cache-duration`, `cache-speed`, `file-size`. Ask only while shown, not observed all the time.
- **VLC:** the tracks (codec, size, frame rate, pixel shape, channels, rate, language, profile) and
  `libvlc_media_get_stats` (shown and lost pictures, input and demux bitrate; already used for the first
  picture, `_displayed_pictures`). The tracks' own bitrates are often 0. Whether hardware decoding is really on,
  or fell back to the CPU, VLC 3 doesn't say through libvlc: only the driver chosen is known.
- **The multi-process VLC drivers:** the figures come from the child process, so the request goes through the
  process's pipe like the other commands.
- A value a driver hasn't got is left out, not guessed (as elsewhere: asked of the player, never assumed from the
  platform).
- The List window's Get Info is a site's details (channel, views, date): reused for the stream lines only.

## To decide

1. Build both together, or the tab first and the panel after (or the other way).
2. What the panel shows, and how many lines before it covers too much of a small cell.
3. Before or after the architecture refactor (`ISSUES_REPORT.md` has #185 after it, for the overlay wiring).
4. Whether the panel replaces the roadmap item outright (then the roadmap points here).

## Sources

- mpv's stats: <https://www.mintlify.com/mpv-player/mpv/reference/stats> and its manual's STATS section
- VLC's statistics: <https://mailman.videolan.org/pipermail/vlc/2009-January/016616.html>,
  <https://forum.videolan.org/viewtopic.php?p=226236>
- Kodi: <https://kodi.wiki/view/Player_process_info>, <https://kodi.wiki/view/Player_debug_info>
- MPC-HC's Ctrl+J: <https://www.missingremote.com/?p=9330>
- IINA: <https://iina.io/release-note/1.3.2.html>, <https://git.tdem.in/iina/iina/discussions/4652>
- mpv's stats overlay dropping frames: <https://bugs.kde.org/show_bug.cgi?id=468823>
