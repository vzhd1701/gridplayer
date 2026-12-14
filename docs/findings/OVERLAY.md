# The cell overlay: what was decided, measured and found

From the overlay work of 2026-12-13 and 14 (commits `ae63aa6` to `1de38dd`). The overlay was made calmer (shown when
the pointer stops, faded, hidden as it leaves), the user picks its parts, and its layout follows the cell's size. What
follows is what a later change should know: what was turned down and why, what it costs, and the traps met on the way.

## What was decided

- **No opaque overlay.** Over VLC Hardware or MPV Direct on X11 with no compositor, the overlay window was made
  opaque and cut to its boxes' shapes. It went (`ae63aa6`): every change to the overlay had to work twice. There,
  VLC Hardware now plays as VLC Software and MPV Direct as Copy; Settings greys VLC Hardware out ("Needs a
  compositor") and leaves Direct off the buttons. Fake overlay invisibility and KWin's 0.999 opacity stay.
- **Nothing per video.** Every overlay setting is the playlist's. A grid whose cells fade at different speeds or
  strengths reads as broken.
- **No presets** (Minimal / Standard / Full): the user found them confusing. The playlist picks the parts itself
  ("Show on overlay"), and a part left out goes only over a playing video. Stopped, loading and failed cells show
  what they offer.
- **No Layout box.** Merging the size and tile buttons into one button that opens a menu was turned down: buttons
  that are seen stay buttons.
- **The volume stays as it was**, a vertical bar on the right. Drawing the level inside the speaker box, with a
  short bar beside it, was built and dropped.
- **Layouts by size** (logical pixels, a 16 px slack so a dragged grid line doesn't flicker them): Full from
  560x300, Compact from 300x160 (all but the size and tile buttons), Strip from 160x90 (title, Parameters and
  Close; Play, Previous, Next and the bar), Mini below (Play, Previous, Next, Close and a seek line on the bottom
  edge).
- **Off by default:** the progress line and the marks that stay when the overlay hides, and the pop-up when a video
  loads ("Show on load and play/pause", which also fires on play, pause and stop).
- **The buffering spinner is not part of the overlay's settings.** It shows whatever they say, Never too, as
  loading and errors do. It is told by the video's own time standing still for 1 s while playing (or 2.5 frames of
  a slow slideshow), the same for every player and output, rather than by the players' own signals.
- **Next and Previous keep the buttons where they were** while the next video loads, Play/Pause dimmed; the time,
  bar and volume hidden until it is there.
- **MPV Direct shows a gray cell for 0.4-0.5 s on Next**, where Copy and Shared keep the last picture. Keeping it
  was built and dropped as not worth its code: an async `screenshot-raw window` (20-65 ms), the old output marked
  as going at once (new Direct outputs must wait for closed ones, see `MPV_DIRECT_CRASHES.md`), about 33 ms more per
  switch. Don't build it again unless asked.

## What it costs

Measured 2026-12-14: 16 cells, every overlay shown and then put away at once, six to eight times, with the
fade and without. A 10 ms timer on the GUI thread says how late it ran.

| | How late, idle | Showing 16 | Hiding 16 | The fade |
|---|---|---|---|---|
| Windows, VLC Hardware (child windows) | 10 ms at most | 21 ms (14 without the fade) | 17 ms | about 80 steps a second |
| Windows, MPV Direct, Shared, Copy | 9-32 ms | 16-22 ms | 18-48 ms | about 80 steps a second |
| Linux VM, GNOME on X11, VLC Hardware and MPV Direct (floating windows) | 2-5 ms | 27-49 ms, 86 ms the first time; 26-64 ms without the fade | 25-35 ms | 45-60 steps a second |
| macOS VM, VLC Hardware (floating windows), after `1de38dd` | 26-34 ms | 90-115 ms | 90-170 ms | 40-47 steps a second |

- On Windows the window was on another virtual desktop, which the compositor doesn't draw: what reaching the screen
  costs isn't in it. The Linux and macOS VMs have no GPU.
- On Linux, putting 16 windows up costs about the same with the fade as without. The fade only slows its own steps.
- Paint time of the overlays for the first 0.4 s of a fade in: 23-47 ms in all, over 16 cells.

## Found

- **macOS: hiding a window of ours held the GUI 17-33 ms.** The floating overlay is a `Qt.Tool` window, which AppKit
  gives its own fade, and it takes a picture of the window first. 16 overlays going at once stalled every video
  about 480 ms, with or without our fade. Fixed in `1de38dd`: `OverlayBlockFloating.showEvent` calls
  `without_window_animation`, as the tooltip and the drag marks do, and 16 go in about 50 ms.
- **`QStackedLayout.removeWidget` hides the widget it takes out.** Something kept on show after it has to be shown
  again.
- **A 99% `QGraphicsOpacityEffect` on a native window** (the loading status over a Direct video, an old VLC
  workaround) keeps painting what it had before. Look at what is composed (a `PrintWindow` capture, the order of
  the windows), not at the widgets' state.

## Checking the overlay in the real app

- `tests.real_app.composed.grab_composed` takes the overlays and loading statuses off before capturing, on purpose;
  `_grab_composed` keeps them.
- On GNOME, `org.gnome.Shell.Screenshot.ScreenshotArea` shows the floating overlays as composed, but the D-Bus call
  holds the GUI thread up to 2 s: don't read stalls around it as the app's.
- `QCursor.setPos` drives the pointer checks offscreen, on X11 and on macOS. A window on another Windows desktop
  can't be pointed at.
- On the macOS VM, run from a copy on its own disk: VMware's shared-folder driver brought the VM down twice under
  a real-app run.
