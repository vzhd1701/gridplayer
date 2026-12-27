# Pictures: what VLC, libmpv and Qt make of them

Measured 2026-12-12 for `docs/plans/IMAGES.md` (step 0), with test pictures
made by Pillow and ffmpeg into `build/test-media/pictures`: a chart with a
white square top left (rotation), JPEGs with EXIF orientation 3, 6 and 8,
full-range gray steps (0 16 64 128 192 235 255), see-through PNG and GIF
(the hidden pixels green, to tell blending from ignoring), photos of 12, 24,
36 and 48 MP and a 24000 px panorama, animated GIF, APNG and WebP.

Two ways: the library alone (a script loading each package's libvlc and
libmpv, `vout=dummy` / `vo=null`), and the real app with the extension
filter let through for the run (`tests/real_app`, Fit, captured as drawn).
Then Qt's own reader, `QImageReader` and `QMovie`, in each package: [Qt](#qt).

## What opens where

✓ shown, ✗ not shown: in the app the usual error.

| | Win VLC 3.0.24 | Win libmpv 0.42 (FFmpeg git) | AppImage VLC 3.0.24 | AppImage libmpv 0.39 (FFmpeg 7.1) | Flatpak VLC 3.0.23 | Flatpak libmpv 0.42 (FFmpeg 7.1) | Ubuntu 24.04, Snap: VLC 3.0.20 | Ubuntu 24.04, Snap: libmpv 0.37 (FFmpeg 6.1) | Mac VLC 3.0.24 | Mac libmpv 0.41 (MPVKit) |
|---|---|---|---|---|---|---|---|---|---|---|
| JPEG | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| PNG | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |
| GIF | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |
| BMP | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ |
| TIFF | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ | ✓ | ✗ |
| WebP | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ | ✓ | ✗ |
| HEIC | ✗ ³ | ✓ | ✗ ³ | ✓ ¹ | ✗ | ✓ ⁴ | ✗ | ✗ | ✗ ³ | ✓ |
| AVIF | ✗ ³ | ✓ | ✗ ³ | ✓ | ✗ | ✓ | ✗ ³ | ✓ | ✗ ³ | ✓ |
| JPEG XL | ✗ | ✓ | ✗ | ✓ | ✗ | ✗ | ✗ | ✓ | ✗ | ✗ |
| Animated GIF | ² | ✓ | ² | ✓ | ² | ✓ | ² | ✓ | ² | ✗ |
| APNG | first picture | ✓ | first picture | ✓ | first picture | ✓ | first picture | ✓ | first picture | ✗ |
| Animated WebP | ✗ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ |

¹ not marked as a picture (`image` no), and its rotation left out.
² first picture only, unless opened with `:demux=avformat`: then it animates,
its own length. A one-picture GIF opened so ends after 100 ms.
³ decoded, then the file ends at once.
⁴ its rotation left out.

* The Mac's libmpv reads JPEG, HEIC and AVIF and nothing else of these:
  MPVKit's FFmpeg has no PNG, GIF, BMP, TIFF or WebP. MPV is the Mac's
  default (12 and later). It also gives a JPEG a length of 1 s and one
  frame, where the others give 0.
* In the app, a picture VLC can't open (HEIC, AVIF, WebP on Windows) is the
  usual error, "Video stopped before initialization".
* VLC opens pictures with its `image` demuxer and decodes them to RGB
  (RV24, RGBA, BGRA; I420 for WebP), sent again `image-fps` times a second
  (10) for `image-duration` seconds (10; -1 for good). The length is that
  time, the clock runs, it seeks.
* libmpv shows a still and keeps it for `image-display-duration`. Its time
  stays 0. The length is 0 on 0.39 and later, but **-1 on 0.37**, which the
  app takes for a live stream today: on Ubuntu's libmpv, and the Snap's, no
  still picture showed in the app. Animated ones have their own length and
  frame count, and `image` no.
* A still is told apart by mpv's `image` (yes for stills, no for animated
  ones), except the AppImage's HEIC (no, length 0, no frames).

## Rotation (EXIF orientation)

Both players report it: VLC as the track's orientation (stored size, so
360x640 for a turned 640x360), libmpv as `video-params/rotate` (90, 180, 270),
not as `demux-rotation`, which stays empty for a JPEG.

| Output | Turned photos |
|---|---|
| VLC software, VLC hardware (Windows D3D11, Linux GL) | Right |
| MPV Copy, Shared, Direct (GPU) | Turned right by mpv, but the app sizes the picture by the stored size: a 90° one is squeezed into a tall box. 180° is right. |
| MPV software | Not turned at all: the app turns by `demux-rotation` only |

So MPV needs the rotation from `video-params/rotate` where `demux-rotation`
is empty, for the size and for the software renderer's filters.

## Colours

Gray steps came out exact on every output tried: Windows VLC software and
hardware, MPV Copy, Shared, Direct and software, Ubuntu VLC software and GL.
The full-range video stretch seen before on Linux GL doesn't happen:
VLC decodes a picture to RGB, not J420.

## Transparency

| Output | See-through PNG | See-through GIF |
|---|---|---|
| VLC software, Windows and Linux; VLC GL | Blended over black | Shown white |
| VLC hardware, Windows | Over black, half see-through darker (64 for 128) | Black |
| MPV GPU outputs | Checkerboard | Checkerboard |
| MPV software | Alpha ignored: the hidden colour shows | Shown white |

mpv's default backdrop is a checkerboard: `background=tiles` on 0.39 and
later, `alpha=blend-tiles` (with `background` a colour) on 0.37. Black is
`background=color` with `background-color=#000000` on the newer, `alpha=blend`
on 0.37: asked of mpv by option, as the libmpv rule says. The software
renderer needs the alpha taken out before it (premultiplied onto black, not
tried yet).

## Big photos

| | VLC (any build) | libmpv |
|---|---|---|
| Wider or taller than 8192 px | Decoded, never shown | Shown (24000 px panorama, Windows) |
| 48 MP (8000x6000) | Not decoded: "Video stopped before initialization" | Shown |

One picture in one cell, Windows, the app's whole process tree, settled:

| Picture | VLC software | VLC hardware | MPV Direct | MPV Copy |
|---|---|---|---|---|
| 640x360 | 146 MB, 7% of a core | 274 MB, 7% | 189 MB, 5% | 198 MB, 1% |
| 12 MP | 782 MB, 35% | | | |
| 24 MP | 1372 MB, 70% | 1313 MB, 63% | 220 MB, 6% | |
| 36 MP | 1988 MB, 88% | 1851 MB, 92% | 247 MB, 6% | |
| 48 MP | fails | fails | 257 MB, 7% | 270 MB, 0% |

VLC keeps several copies of the whole decoded picture and sends one again
ten times a second. `:image-fps=1` with `:image-duration=-1` halves it (12 MP
444 MB, 22%; 24 MP 752 MB, 41%; four pictures of 12, 24 and two small 1085
MB, 56%), still far from MPV. `0.2` gains little more.

## Qt

`QImageReader` (stills) and `QMovie` (animated), with Qt's image plugins as
each package has them: PyQt6's own (gif, jpeg, tiff, webp, svg, ico, tga,
icns, wbmp) on Windows, in the AppImage and in the Snap; the same plus
macOS's ImageIO reader (heic, heif, jp2) in the PyQt6 wheel on the Mac; the
KDE runtime's, with KImageFormats, in the Flatpak (Qt 6.11.3).

| | Windows, AppImage, Snap | Mac | Flatpak |
|---|---|---|---|
| JPEG, PNG, BMP | ✓ | ✓ | ✓ |
| TIFF, WebP, GIF | ✓ ¹ | ✓ ¹ | ✓ |
| HEIC | ✗ | ✓ ¹ | ✓ |
| AVIF | ✗ | ✗ | ✓ |
| JPEG XL | ✗ | ✗ | ✓ |
| Animated GIF, WebP (`QMovie`) | ✓ ¹ | ✓ ¹ | ✓ |
| APNG | first picture | first picture | first picture |

¹ with PyQt6's plugins as they come. The Windows and Mac packages leave
out the GIF, TIFF and WebP readers today (`del_bins` in
`scripts/pyinstaller/`), and the Mac one macOS's HEIC reader too; the
AppImage and the Snap keep them.

* EXIF orientation: `setAutoTransform(True)` turns JPEGs (90, 180, 270) and
  HEIC (Mac, Flatpak) upright; `transformation()` says which way before
  reading.
* The frame count is known before anything is decoded (`imageCount()`,
  `supportsAnimation()`): a one-picture GIF is 1, an animated one 20. The
  Mac's HEIC reader says 0.
* Colours: gray steps exact. Transparency: the image keeps its alpha, so
  what is behind is the drawing's to choose.
* Big photos (Windows; Flatpak and Mac within 30%):

  | Picture | Read whole | Read scaled to 1920x1080 (`setScaledSize`) |
  |---|---|---|
  | 12 MP | 39 ms, 46 MB | |
  | 24 MP | 75 ms, 92 MB | 1620x1080, 23 ms |
  | 36 MP | 120 ms, 137 MB | 1920x1080, 21 ms |
  | 48 MP | 178 ms, 183 MB | 1440x1080, 28 ms |
  | 24000x3000 | refused: over the 256 MB `allocationLimit()` | 1920x240, 28 ms |

  A JPEG read scaled is decoded scaled (libjpeg's DCT scaling), so it is
  faster than the whole and about 6–8 MB in memory. PNG, TIFF, BMP and WebP
  are decoded whole, then scaled: a 12000x8000 one (384 MB) is refused even
  scaled, under the 256 MB limit, and read in 0.3–0.6 s at 1 GB. Qt may hold
  1 GB as it reads one (`_DECODE_LIMIT_MB`); a picture is still read no
  bigger than 256 MB (`_READ_LIMIT_MB`).

## In the app (2026-12-12, after steps 1–5 of plans/IMAGES.md)

Measured on Windows (VLC 3.0.24 software, offscreen, unless said), with
the Ubuntu and Mac VMs running the same `pictures` scenario.

* A still drawn by Qt costs nothing while on show (0% of a core). The
  first read now waits for the cell to be laid out: cells opened together
  are sized after they are made, and were first read at 100x56, then again.
* Animated GIF and WebP, every frame read at the cell's size and played
  from memory (not `QMovie`, which decodes on the GUI thread):

  | 16 cells of | Loaded in | Memory | Playing |
  |---|---|---|---|
  | GIF 480x270, 100 frames at 25 fps | 1.0 s | +380 MB (24 MB a cell at 320x180) | 3% of a core |
  | WebP 1280x720, 120 frames at 15 fps | 6.7 s | +476 MB | 4% of a core |

  One such WebP alone loads in 0.7 s. The time is decoding: every frame
  is decoded whole whatever size it is read at. A cell keeps at most
  64 MB of frames (`ANIMATION_BUDGET_BYTES`); a longer one is read smaller,
  down to a quarter of the cell's size.
* VLC with `:image-duration=-1` says a length of 0 for a picture, but its
  clock runs on (7 s after 7 s): a still's time is no measure, and the
  cell goes by its own timer. The app took VLC's 0 for "not known yet",
  waited 3 s and called the picture live; for a picture file the 0 is
  final now.
* VLC opens an AVIF through avformat (`av01`): one frame, then the media
  ends, and the media list's repeat starts it over and over, at 131–158%
  of a core. Kept on show by turning the repeat off once loaded, it was
  1%; but on Hardware VLC the end comes while the cell waits for its
  output window, and a stopped input takes that window, and the picture,
  with it. Opening such pictures in VLC's Software output on Hardware
  cells worked too. Both were dropped (2026-12-12, the user's call: MPV
  is the default, and VLC can't show HEIC or JPEG XL anyway): VLC isn't
  given AVIF, HEIC, HEIF or JPEG XL at all (`VLC_UNSHOWN_PICTURE_EXT`),
  the cell says "VLC can't show this picture" and that MPV can.
* APNG on VLC: its first picture, as a still, 4–7% of a core.
* libmpv marks a picture's track `image`: a still, its length 0, kept on
  show by `image-display-duration=inf`. The AppImage's libmpv opens HEIC
  unmarked, so a picture file with no length counts as a still too.
* The Windows package rebuilt with the spec change has `qgif`, `qtiff`
  and `qwebp` (it had only `qico`, `qjpeg`, `qsvg`).

## Picture effects (2026-12-13, step 6)

A picture shown by Qt has no player to change it: `utils/video/picture_effects.py`
does mpv's shader's sums (`mpv_player/picture.py`) with Qt on the CPU.
Not with GL: Qt has none on X11 (`QT_XCB_GL_INTEGRATION=none`) nor on the
offscreen platform.

* Against those sums, a pixel at a time, every effect and adjustment, and
  mixes of them, are within 2.5 levels of 255 (`tests/test_picture_effects.py`).
  Posterize after another effect can be a step off: a level off on the way
  tips it into the next.
* The same on the Flatpak's Qt 6.11.3 (the tests run inside it), the Ubuntu
  VM and the Mac VM (Qt 6.12). The effects scenario passes in the Flatpak
  (VLC, MPV), on the Ubuntu VM (VLC, MPV Hardware and Software) and on the
  Mac VM (VLC, MPV). The Flatpak's pictures are Windows' to 7 levels in the
  middle, as its JPEG reader reads them.
* Time per picture on the Windows development machine, one thread:

  | size      | brightness | hue + saturation | sepia | grain | sharpen | six of them |
  |-----------|-----------:|-----------------:|------:|------:|--------:|------------:|
  | 960x540   | 9 ms       | 3 ms             | 4 ms  | 3 ms  | 15 ms   | 33 ms       |
  | 1920x1080 | 30 ms      | 16 ms            | 23 ms | 12 ms | 68 ms   | 132 ms      |
  | 3840x2160 | 153 ms     | 74 ms            | 89 ms | 56 ms | 273 ms  | 544 ms      |

  Done on the readers' threads, in bands of a megapixel. A picture is read
  at its cell's size, so it is the first two rows mostly; a screenshot is
  of all of it.
* What Qt does and doesn't, found on the way (PyQt6 6.12):
  * `QColorSpace` takes no primary whose X, Y or Z is below 0, and none at
    all for a matrix with no inverse: a hue turned is done by two made-up
    spaces whose primaries are all of a kind it takes (see `_mixed`), and
    grayscale as a saturation of 0.3%.
  * `QColorSpace(white, red, green, blue, table)` is never valid from
    PyQt; `withTransferFunction(table)` is.
  * QPainter's Plus with an opacity cuts off at white before it takes the
    share: 255 at a third over a third gives 36237 of 65535, not 43690.
* An animation's frames are changed one at a time as each is shown, and
  kept: a change is seen at once (1–6 ms a frame at a cell's size), where
  reading it again and changing every frame took 0.3–0.5 s for 60 frames
  at 640x360, a slider's steps queuing up behind each other. With values
  on, its frames are kept twice, as read and changed: up to 128 MB a cell.
* Whether it keeps up, played in a 1920x1080 window: frames shown of those
  due, the first time round, and with brightness dragged (a step each
  16 ms) over the rest. A long GIF is read small to fit the budget, so its
  frames change fast; only a short one shown big lags, with sharpen.

  | GIF, frames as read | sharpen | five of them | dragged, five of them |
  |---|---|---|---|
  | 100 at 50 fps, 546x307 | 100% (3.5 ms a frame) | 100% (6.5 ms) | no frame late |
  | 4 cells of 100 at 25 fps, 546x307 | 100% | 100% | 8 of 206 late, by 30 ms at most |
  | 15 at 25 fps, 1410x793 | 87% (30 ms) | 60% (45 ms), then 82% | 73%, 3 late |

## Not checked

* Anything drawn on a Mac: the Mac VM draws no video. Only the libraries
  were tried there.
* Big photos on Linux and the Mac.
* The software renderer's alpha fix, and VLC's white GIF backdrop's cause.
* Animations on Linux and the Mac beyond the scenario's small GIF, and on
  a slow machine.
