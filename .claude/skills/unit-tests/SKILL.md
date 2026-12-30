---
name: unit-tests
description: How GridPlayer's unit tests are written - the fixtures and stand-ins there are (settings, video blocks, managers, dialogs, network), waiting, and letting windows go. Use before writing, changing or reworking a test in tests/, or when one fails only in the full run or in another order.
---

# Unit tests

For the real app's scenarios see the `real-app` skill.

`uv run pytest` runs the tests on every core, a file's tests all in one process;
up to three files named on the command line run without workers. `-n 0` runs
everything in one process, in order.

## What a test is

* One behaviour, named for it: what the app does, not how. Only what is outside
  the app is stood in for.
* No check is dropped or weakened while a test is reworked: one that looks
  needless or wrong is told to the user. Break the app on purpose, and see the
  reworked test fail as the old one did.
* A test counts on nothing left by one before it: the files run in any order.
  Something new it changes app-wide (theme, names, keys held) is put back in
  `_app_as_it_was` (`tests/conftest.py`).
* A test on the source (a rule no linter has) goes in `tests/test_code_rules.py`
  or `tests/test_test_rules.py`, with one that sees it catch a violation.

## What there is

Look in `tests/support/` (by what it stands in for) and `tests/conftest.py`
(fixtures) before writing a stand-in, and put there what two test files need.

* Settings: `Settings()` starts with nothing set and saves to a file of the
  test's own, so set what the test needs there, with no stand-in for it. What
  the app set is `settings_set()` (`settings.py`). `make_settings_dialog()`, a
  fixture, makes the Settings window.
* A real video block: `make_video_block()`, a fixture; its `ctx`:
  `block_context(...)` (`blocks.py`). A mocked one: `mock_block_parts(block)`
  gives a `Mock(spec=VideoBlock)` its parts, and `StandInCell` has
  `video_params` and `video_driver`. A `Mock` can't be the parent of a part's
  `QTimer(block)`: patch `gridplayer.widgets.video_block_<part>.QTimer`.
* The windows a block asks for: `stand_in_dialogs(ask_timecode=3000)`
  (`blocks.py`).
* Other managers: `app=app_of(closed_videos={"remember": ...})`
  (`managers.py`). `tell_of_settings(manager)` has one made on its own told of
  the settings it lists.
* A player of no VLC: `BareVlcPlayer` (`vlc.py`). A host to ask: `QuietHandler`
  (`net.py`).
* What is in the menus: `submenu(...)`; an action of theirs: `make_action(...)`
  (`menus.py`).

## Waiting and letting go

* Wait for a state with `wait_until(lambda: ...)` (`tests/support/qt.py`), which
  fails the test where it never comes. A fixed wait is only for seeing that
  nothing happens.
* Wait for what a test started off the GUI thread before its window goes.
* A window is given to `deleteLater()`, not only closed, and so is the parent it
  was made with: one left alive is restyled at every theme change after it.
  `delete_after(SettingsDialog(None))`, a fixture, does it.
* An exception raised in a Qt slot or event handler fails the test it was in,
  and so does a plugin that failed: one meant to is taken with
  `plugin_guard.failures.take()`.
