---
name: vlc-mpv
description: Rules for GridPlayer code that touches libVLC or libmpv - releasing VLC objects and buffers, vlc.pyi, the oldest libmpv taken, builds that lack features, shaders, PipeWire hangs. Use before changing gridplayer/vlc_player/, gridplayer/mpv_player/ or a video frame/driver, or when chasing a leak or a hang there.
---

# libVLC and libmpv

What was found out about each is in `docs/findings/` (`VLC.md`, `MPV.md` and those
beside them): look there before measuring again.

## Letting go of VLC objects

* Python never frees anything of `vlc.py`'s: every media, list or player made needs
  its `release()`. Each holds the VLC instance, so one kept keeps the instance, its
  threads and its memory.
* `vlc.py` caches `event_manager()` in a dict of the class, for good. An object whose
  events were asked for stays, with every callback attached and what they reach;
  `forget()` (`gridplayer/vlc_player/player_event_manager.py`) takes them out once
  released.
* `ctypes.cast(array, c_void_p)` puts the array in its own `_objects`, a cycle only
  the garbage collector frees. For a buffer that stays, use
  `c_void_p(ctypes.addressof(array))` and keep the array yourself.
* A leak shows in `tests/real_app/bench/churn.py` (the `real-app` skill).
* `gridplayer/vlc_player/vlc.pyi` has the types of what the app uses of `vlc.py`:
  something new used of it goes in there too.

## libmpv versions

* 0.37 is the oldest taken (client API 2.2, Ubuntu 24.04): `MIN_CLIENT_API` in
  `gridplayer/mpv_player/libmpv.py`. Don't add fallbacks for anything older.
* What 0.37 lacks of a newer one is asked of mpv once it's made (`option_info`, as
  `SubtitleLimits` does), not by version: an option it doesn't have, given at the
  start, stops mpv starting.
* Builds differ as much as versions: the Mac package's libmpv has a small FFmpeg and
  no zimg, the Flatpak's no Lua (so no `ytdl`). What a feature needs is asked of the
  libmpv loaded, once a run (`gridplayer/mpv_player/abilities.py`), and what it hasn't
  got is greyed out or left out, never assumed from the platform.
* A user shader is read once per file name and kept for good, and 0.40's OpenGL
  renderer refuses `//!PARAM`: write the values into the shader and give each text a
  file of its own (`_effects_shader_file`).
* With no PipeWire server, libmpv 0.41 (Ubuntu 26.04) can hang for good giving up on
  PipeWire's output: opening the sound, or listing the devices (`audio-device-list`
  tries every output). Nothing waits on that list without a time limit, and
  PipeWire's output is left out of `ao` then.

How the Shared output is drawn is in the `qt-traps` skill.
