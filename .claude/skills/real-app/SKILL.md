---
name: real-app
description: Run and drive the real GridPlayer offscreen (tests/real_app) to see a change working, chase a bug, take screenshots or measure speed and memory. Use before running or launching the app for a check, before writing any harness of your own, and when writing, changing or debugging a scenario or a benchmark.
---

# Driving the real app

`tests/real_app` runs the real player offscreen, with VLC, driven through its
menus. Use it rather than a harness of your own.

Write a scenario (in your scratchpad for a one-off) and run it:

```bash
uv run python -m tests.real_app.run path/to/scenario.py --out some/dir
```

It prints each step as a line of JSON and leaves `report.json`, `app.log` and
the screenshots in the folder. A scenario is `def scenario(d)`, with optional
`SETTINGS`: the docstring of `tests/real_app/run.py` has an example,
`tests/real_app/driver.py` is what `d` does, and the docstring of
`tests/real_app/media.py` says what media there are (made by ffmpeg into
`build/test-media/` the first time).

The scenarios in `tests/real_app/scenarios` are tests too: `just test-real-app`,
and jobs of their own in CI; a plain `uv run pytest` leaves them out. A bug one
shows goes in `KNOWN_BUGS` in `test_scenarios.py` until it is fixed.

## Writing a scenario

* Wait for state, not for time. `d.check_soon(what, question)` is for what was
  just done and takes a moment, `d.stays(what, question, seconds)` for nothing
  coming to change it. What was so before it was done passes `check_soon` at
  once, so that is one for `stays`. Both ask many times: a question changes
  nothing itself.
* A `check_soon` that passes at once gives what is asked next no time: what the
  player has been told gets one of its own, as VLC may be on a thread or in a
  process of its own.
* Cut a long one into parts, functions given `d` and run by `d.part(_name, ...)`:
  one that raises doesn't stop those after it. A part gets what it needs again
  from `d`, not from the one before; `needs=_other` is for one that can do
  nothing if the other failed.
* A question of the app's that nobody answers in 10 seconds fails the run:
  answer it in `d.through_modal`.
* Look in `tests/real_app/support/` before writing a helper, and put there what
  two scenarios need. `click` (`mouse`), `click_overlay` (`cells`), `choose` and
  `type_in` (`parameters_window`) act as the viewer does, and fail on what is
  greyed out, hidden or covered.
* What can't be checked on this machine or driver is told with
  `d.left_out(what)`, never skipped in silence.
* Media of a scenario's own are made with `media.ffmpeg(...)`, in `d.out`.
* The managers are `d.managers` (`player.app`), their context
  `player._context`.

## How the app behaves in one

* Tracks, sizes and languages are listed only once a video has loaded, and
  choosing an audio file, a size or a language reloads it.
* A seek takes a moment to land, and `time` is the old one until it has
  (`chapters.playing` already goes by where it is arriving): wait for the time
  before judging from it.
* VLC's clock steps back a few milliseconds on a track change.
* Streamlink reads only the default audio of an HLS stream; for dubs, set
  `streaming/resolver_priority` to `yt_dlp`.
* Audio and subtitle files beside a video are offered only after "Detect Audio
  Files" / "Detect Subtitle Files".

## Going round the driver

It takes care of these:

* `grab()` can't see into MPV's Direct output, mpv's own window: `d.shot` takes
  such a cell from what Windows composes (`tests/real_app/composed.py`), which
  needs a real window (`tests/real_app/bench/away.py`).
* The app picks the xcb platform itself, whatever `QT_QPA_PLATFORM` says; set
  `gridplayer.params.env.QT_PLATFORM`.
* Hardware video needs an X11 window: offscreen takes the `vlc_sw_sp` driver.
* On Windows a checkout finds libmpv only through `GP_LIBMPV_PATH`
  (`build\libmpv-win64\libmpv-2.dll`); without it a run on an MPV driver stops
  at the start.
* Closing the player asks "do you want to save?", which nobody answers (set
  `playlist/unsaved_changes` to `discard`), and ends the process with
  `os._exit`.
* `GP_USER_DATA_DIR` under the output folder keeps settings, cookies and caches
  apart from the user's.

## Benchmarks

* See `tests/real_app/bench/README.md`. They take real footage, cut by
  `tests/real_app/bench/make_media.sh` into `build/bench-media/` (`CLIPS=mix` /
  `small`). Test with these or with clips made the same way, never with videos
  found elsewhere on the machine.
* On Windows 11, with none of its windows seen, the app is throttled a few
  seconds in: every timer 15.6 ms apart. Measure frame rates with the bench,
  whose `away.py` opts out.
* A leak of VLC's shows in `tests/real_app/bench/churn.py`: with every video
  closed, its checkpoints should come back to the threads and memory of the
  start.
