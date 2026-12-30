# Roadmap

Ideas kept for later. Nothing here is planned yet or promised. Each one says where it came from. What's built but not
yet tried on some hardware is in `NEEDS_TESTING.md`.

## Playback stats for a cell

From the MPV plan, 10.31 (2026-11-11). A panel over a cell with dropped frames, what decodes the video, frames a
second and how much is cached. Since 2026-12-03 part of `docs/plans/VIDEO_INFO.md`, with the stream info overlay
(#185) and the Parameters window's Info tab.

Already decided: mpv's scripts don't become a setting. None of them can be reached in the app. Users' own scripts stay off,
as they would seek and change tracks behind the app's back, once for each video.

## Restart Now

Talked about 2026-11-19. Some settings work only after a restart (the video driver or MPV's output, when it changes
whether MPV draws with GL; the window system; the language). The "Restart to apply" message only says so. When what
draws the videos is what waits for the restart, the videos already open stay as they are until then rather than being
made again twice, once as a stand-in and once after the restart; the ones opened next take the new settings.

A "Restart Now" button beside it would start the app again with the same playlist and cells, unsaved changes kept as
unsaved. Left for later because it has to work in every package: the Windows exe and installer, the `.app`, the
AppImage, the Flatpak and Snap sandboxes, and from source. And the new copy must wait for the old one to close, or the
single-instance check hands it back to the old one.

## Our own window frame on GNOME

From the move to Qt 6 (`docs/archive/QT6_PLAN.md`, 2026-11-19). GNOME draws no frames for apps on Wayland. Qt draws
its own then: on Qt 6 its adwaita decoration, in GNOME's colours and light or dark as GNOME is, not as the app's theme
is, with a line of ours under its header. That's why Auto in Window system stays on X11 there
(`utils/system/wayland_frames.py`).

The app could draw a frame of its own: a thin border, its own title bar (title, minimize, maximize, close,
double-click to maximize, moved and resized by the desktop), and a shadow. Qt 6 can tell the desktop where the window
really ends inside the shadow, so maximizing and tiling leave no gaps. Every dialog needs the same frame. Then Auto
could take Wayland on GNOME too.

It would also end a glitch of Qt 6.12's frame: with MPV Shared, the header jumps up and down a few pixels as the window
is resized (Qt's bug, not in 6.11; `docs/findings/KNOWN_ISSUES.md`). Qt's development branch draws the frame apart from the window
from 2026-11-09, which should end it too: try each Qt release.

Another way is the QAdwaitaDecorations plugin, GNOME's look for Qt's frame, but a packaged app has its own Qt and the
plugin must be built for exactly that one: a compiled part to keep up for every Qt release and CPU.

## Looking for files beside a video in the background

From the Parameters window's Audio tab (2026-12-03). The audio and subtitle files beside a video are found by listing
its folder on the GUI thread: every 2 s while the Audio or Subtitles tab is shown (`OfferedFiles`), and each time the
cell's menu opens. That takes 1 ms for 200 files and 20 ms for 5000 on a warm SSD, 0.2-0.3 s for 50000, and far longer
on a network share or a disk that has to spin up, all of it with the window frozen.

- List the folder on another thread, kept in the block's audio and subtitles parts: as the tab is shown, the picked
  video changes, the track list opens, and after Detect, Add File or Remove Files. The 2 s timer goes.
- The list opens at once with what is known; files found meanwhile are added at its end.
- The cell's menu uses the same result.

## A better editor for shortcuts and menus

Asked for 2026-12-24, while the first plugins were made: each adds items to the menus, and nobody uses all of them.

- The shortcuts editor made more convenient to use.
- Menu items switched off and on again, plugins' too.
- Menu items moved around: within their menu, and to another one.

To think about first:

- One editor for both, or a page each. Both list the same actions, so an action's row could have its shortcuts and
  where it is in the menus.
- What is saved is only what was changed, as with shortcuts, so that items added by a new version or a plugin still
  show up, in their own place.
- The menus are laid out in `params/menu.py`, and a plugin says after which item its own go (`api.menu`): that has to
  work when the item is off or moved.
- An item that is off keeps its shortcut. Settings can't be switched off, or there is no way back.

## After the architecture refactor

The refactor that `docs/reviews/ARCHITECTURE_REVIEW.md` asked for was done from 2026-12-21 to 2026-12-27: what the app
is made of is declared and mapped (`docs/wiring/`), its layers are kept, the biggest classes are split, and a feature can be
a plugin. Type safety is done too: every function of the app has its types, and `ty check` finds nothing.
Left for when its area is worked on, by the review's numbers:

- **Drivers (6):** a registry of the video drivers, and one package for each.
- **Platforms (14):** what each system does its own way behind one interface.
- **Models (7):** what a playlist holds that this version doesn't know is lost as it is saved: kept, once a plugin saves
  something of its own there.
- **Which track shows:** the player picks the subtitle and audio tracks as it loads, and the cell puts it right after. Most bugs
  of the site subtitles came from two places deciding. The cell alone should, when subtitles or audio tracks are next worked on.

## Tests

Left by the rework of the test suite (2026-12-28 to 2026-12-30). None is a job of its own but the first two, should
they be seen again:

- **Not explained:** the scenario `audio_effects` failed once on GitHub's Intel Mac, on VLC (2026-12-29). Levelling, Night
  Mode and Rock were chosen one right after the other, and Night Mode was never set. Not once in 69 tries on Windows and
  74 on a Mac of ours.
- **Not explained:** a worker crashed in `test_theme::test_apply_theme_sets_app_palette` (heap corruption, 0xc0000374),
  once for sure and maybe once more, in about 45 full runs on Windows. Not brought back by a theme change after every file,
  nor by an overloaded machine.
- 29 scenarios have a `scenario()` of over 60 lines: cut one into parts (`d.part`) when next working on it.
- Fixed waits before a screenshot: wait for what it is to show.
- GitHub is short of arm64 Macs now and then, and cancels a job it has no machine for in 15 minutes. If that goes on, one
  job for both the unit tests and the scenarios, so that a push asks for one Mac.

## Plugins

The app's own are plugins since 2026-12-24: SponsorBlock and opening copied links (`gridplayer/plugins/`, `plugin_api.py`).
What other people's forks would need is in `docs/findings/FORKS.md`.

**Installed ones** wait until the app's own have shown what a plugin needs (2026-12-23):

- A folder `plugins/` in the user's data, an "Open Plugins Folder" button, and a page in `docs/` on writing one. They
  are loaded as the app's own are, with no warning that a plugin can do anything the app can.
- They are promised `plugin_api` only, and of a video block what SponsorBlock uses of it (`plugins/sponsorblock/part.py`).
- Not guarded yet: the functions in a settings field (`choices`, `tooltip`...), a default its field can't show, and Qt's
  calls into a plugin's own dialogs answered wrongly.
- The packages have only the parts of Qt the app uses, and their own Python: a fork's sessions broke there for want of
  QtNetwork. A plugin with compiled libraries runs only from source.
- A link pattern set to a resolver that is gone shows the first one in its list, and becomes that once saved.

**Each when a plugin needs it:** a button on a cell, data of its own in the playlist, a say in what plays next, kinds of
links of its own, and its settings' texts translated as they are shown, as the menus' are.

## Control from outside

From the forks and #61, #206 (2026-12-23). Commands have names now (`grid.undo`), so a script could send them over the
socket that hands files to the player already open. It needs no plugin. Only from the same machine: one fork's server
listens on every network interface.

## Maybe some day

Ideas talked about and put aside. None is wanted soon; they're here so they aren't lost.

### A read-ahead cache for streams on VLC

From the VLC read-ahead notes (2026-10). mpv's demuxer cache reads ahead, keeps what was played and knows which parts
are loaded; VLC 3 has none of that, and libVLC doesn't say how far ahead it has read. Every stream already goes through
the app's own proxy (all but `direct`), a plain relay with no cache, so that is where one would go:

- The proxy keeps the segments it fetched, and reads ahead of the one playing, so a seek back is instant.
- The seek bar shows what the proxy has, as mpv's cache ranges are shown.

Not measured: whether VLC's own `:adaptive-maxbuffer` would read further ahead through the playlists the proxy makes.

### Gamepad hotkeys

Planned 2026-10-07, not started. The plan is in `docs/plans/GAMEPAD.md`:

- SDL2 through `pysdl2` (Qt 6 has no gamepad module), behind an interface so SDL3 can replace it.
- A pad button is a fourth kind of key in the keymap (`Pad LB+A`), beside keyboard, mouse and the mouse drag keys, so
  saving, conflicts and the shortcuts editor work as they do.
- Phases: a spike in every package first, then the bindings, then moving through menus and dialogs, then the sticks.
- Six questions in the plan to answer before building: the library, on by default, default bindings, chords, menus
  in the first phase, the binding format.

### Split mode

Talked about 2026-11-03. A grid mode like tmux or i3: each new video
splits a tile in two, and dragging a line between tiles resizes both sides. Put aside until someone asks for it: most
of its layouts can be made already (Fixed Grid with spans and templates, Free Tiles with snapping, Mosaic), and it
costs a whole mode that works against the videos' shapes.

### An endless canvas for Free Tiles

From the On Window Resize work (2026-10-31). Free Tiles on a page bigger than the window: zoom in and pan around the
tiles, zoom out no further than all of them fitting, Shift and the middle button to pan.

### Lining videos up by the time they were recorded

From the sync offset work (#284, #321, 2026-12). Sync offsets are set by hand or by Line Up Here; cameras write the
time they started recording into the file, which could set them by itself. Put aside: VLC 3 can't read those tags,
and phones write them only to the second.

Keeping synced videos in step as they play was put aside too: two played synced for 10 minutes stayed within 10 ms of
each other, on VLC and on MPV (synthetic 11-minute clips). Measure again before building it, should someone see them
drift.

### More for the cell overlay

From the overlay work (2026-12-13, `docs/findings/OVERLAY.md`). Left for when someone asks:

- Keep Up on one cell: its overlay never hides, saved with the playlist.
- Show All Overlays, an action with no default key: every overlay up until chosen again or Esc.
- More marks: audio and subtitle delay, stream quality, a locked tile.
- One control bar at the window's edge for the cell under the pointer, so cells carry nothing (for walls of 16 and
  more, but it changes how people work).
- Full controls popping out beside a tiny cell: a new popup window, with the macOS, mixed-DPI and Wayland placement
  traps.
- Clicking parts of the overlay on the cell to hide them.
- Edge bands: the top of the cell shows the title, the bottom the controls. Hard for new users to find.

Turned down: gestures on the picture (they clash with pan, zoom to selection and drag to swap), a press-and-hold
radial menu (it clashes with click to pause), and a colour taken from the picture (no cheap frame pixels with
hardware video, and it would flicker).
