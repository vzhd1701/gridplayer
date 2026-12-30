---
name: qt-traps
description: PyQt6 and window-system traps GridPlayer has hit on Windows, macOS, X11 and Wayland - enums and signals, stale events, app-wide event filters, popups, drags, mixed-DPI screens, GL composition and grabs. Use when working on events, drags, overlays, popups, windows, screens or painting, or chasing a crash, freeze or glitch there.
---

# Qt traps

Glitches caused outside the app are listed in `docs/findings/KNOWN_ISSUES.md`: look
there before chasing one, and add one found.

## PyQt6

* Where the C++ takes an int, PyQt6 refuses a plain enum: pass `.value`
  (`postEvent`'s priority, `QDBusArgument`'s type). Modifiers, drop actions and
  `QDialogButtonBox` buttons are `enum.Flag`s, which no int equals: a key code is
  `modifiers.value | key`.
* A plain enum sent through `pyqtSignal(int)` arrives as an address: type the
  signal with the enum.
* A class of two bases that are both `QObject`s has only the signals of the first.
  What goes before a widget's class in the bases is a plain class, given the
  widget's types under `if TYPE_CHECKING:` (see
  `gridplayer/widgets/video_surface_sw.py`).
* PyQt can give an event filter or `event()` an event as the object of an old one
  that was at its address, should that be still held (#349). The app's first filter
  gives each event its own object (`gridplayer/utils/stale_events.py`): a filter for
  the whole app put in once it runs goes in with `filter_app_events`.
* An app-wide event filter keeps no Python reference to a window Qt made itself (a
  combo box's list): it can go without Python knowing. Keep its address
  (`sip.unwrapinstance`) and look it up in `topLevelWidgets()`.
* An exception in a slot or an event handler ends the process.

## macOS

* Hiding a `Qt.ToolTip` window or a popup blocks the GUI thread for hundreds of
  milliseconds while AppKit snapshots it for its fade. A window of ours shown over
  the player calls `without_window_animation`
  (`gridplayer/utils/system/macos_window.py`) as it is shown.
* There is no mouse grab: a drag's moves and release go to the window that got the
  press, and are lost once it is hidden. A window the press may have reached goes
  see-through during a drag instead (`set_out_of_sight`).

## Windows

* Qt places a see-through child window (the overlay over a hardware video) as if it
  were a top-level one, on every paint: off its cell on a scaled screen that doesn't
  start at 0. And moved by another program to a screen of another scale, it scales
  child windows twice. Both are taken care of
  (`gridplayer/utils/system/win32_layered_child.py`,
  `gridplayer/utils/system/win32_child_dpi.py`).
* To try more than one screen with one monitor, add virtual ones with a virtual
  display driver, each with its own scaling.

## MPV's Shared output

One GL surface draws all of a window's videos, under the cells
(`gridplayer/widgets/video_surface_gl.py`); a cell's own surface is a see-through
hole.

* A window drawn with GL is put together at most once a screen refresh
  (`gridplayer/utils/gl_window_size.py`), and a `repaint()` may wait for the next:
  to paint before something that holds the GUI up, use `repaint_now(widget)`.
* `grab()` or `render()` of a cell shows a hole where its video is, unless done
  inside `GLVideoSurface.grabbing()` (`VideoFrameMpv.grab` and the real-app driver's
  `shot` do).
* On Wayland with Qt's own header (GNOME), Qt 6.12 makes the header jump a few
  pixels as the window is resized: Qt's bug, not ours to chase.
