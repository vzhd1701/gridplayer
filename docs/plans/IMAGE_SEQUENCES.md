# Image sequences (#247): parked

Parked 2026-12-13: only one ask so far. Build it once someone besides #247's
author asks.

Numbered frames (`frame_0001.png`…) played as a video at a set frame rate:
3D and VFX renders compared with each other or with a reference video,
time-lapse photos, stop-motion, frames from science cameras. Today they
make a video first: `ffmpeg -framerate 24 -i frame_%04d.png -c:v libx264
-crf 12 out.mp4`.

About 2½–3 days, medium: nothing in it is hard, but it touches many places.

## What stands now

Pictures open in a cell (docs/findings/PICTURES.md): a still, or a GIF or
WebP played from memory, drawn by Qt in `VideoFramePicture`, not by a
player. A sequence is a picture file by its name, so it has to be steered
away from that frame to MPV, and not taken for a still.

## How

Only on MPV: `mf://` plays a list of pictures as a video, seekable, and its
glob works on Windows. VLC 3 has nothing like it: greyed out there, "Needs
MPV". The Mac package's libmpv reads no PNG or TIFF (JPEG, HEIC and AVIF
only), so JPEG sequences only there, or greyed out.

1. **Measure first (½ day):** how fast MPV decodes 1080p and 4K PNG, TIFF,
   JPEG and EXR frames, against 24 fps. mpv opens each picture as a file of
   its own; if 4K PNG can't keep up, the feature is for smaller frames.
2. **Finding the run:** the picked frame's name split into prefix, number
   and extension; the siblings with the same prefix and extension sorted
   by number. A rule for gaps in the numbering and frames of other sizes.
3. **How a cell holds it:** not an `mf://` link, since anything shaped like
   a link goes to the stream resolvers (yt-dlp, Streamlink). The first
   frame's path, and a frame rate saved with the video in the playlist
   (model field). The engine choice sends it to the player, not the
   picture frame. At load MPV gets `mf://@list`, a file of the frames in
   the cache folder, so `[ ]` in names don't act as a glob, with `mf-fps`.
4. **Menu and settings:** "Add Image Sequence…" with its file picker; a
   frame rate per cell (default 24, presets and Other…) and its [ALL]
   form; icons.
5. **Where it meets what is there:** Next and Previous in a folder skip
   the rest of the run instead of stepping through its frames as
   pictures; Play from folder; lists and their thumbnails; Get Info; the
   cell's title (`frame_####.png`); an older GridPlayer opening a playlist
   with one.
6. **Tests and checks:** unit tests and an MPV real-app scenario on
   Windows, the Ubuntu VM and the Mac VM.

## Open decisions

* How it starts: the menu item only, or also when a file opened or dropped
  looks like part of a numbered run (asked, or at once)?
* Where the frame rate is set: the cell menu, the Parameters window's
  Playback tab, or both?
* Gaps in the numbering: the frames there are played, or the last one held
  over a missing one?
* VLC: greyed out, or small sequences drawn by the picture frame, any
  driver; their frames must fit its 64 MB a cell, a few seconds of 1080p.
