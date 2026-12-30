# AGENTS.md

GridPlayer is a cross-platform PyQt6 desktop app for playing multiple videos
side-by-side, backed by MPV and VLC. Python 3.11+, using `uv` and `just`.

## Hard boundaries

* **Do not create commits or push changes unless explicitly requested by the user.**
* **Do not edit `CHANGELOG.md` unless the user explicitly asks to.**
* **Updating translations is a job of its own, done only when the user asks for it**
  (`docs/TRANSLATIONS.md`). While doing anything else, even work that adds or rewords
  strings, do not run `just translations-*` or `tr.py`, do not edit
  `resources/translations/*.ts`, `gridplayer/params/languages_progress.py` or
  `gridplayer/params/languages_contrib.py`, and do not send anything to Crowdin. A
  translations update is committed on its own.
* `gridplayer/resources/` is made by `just generate-resources` from `resources/`: don't
  edit it by hand.

## Commits

* Everything about building and packaging (Flatpak, Snap, AppImage, PyInstaller, the
  installers) is `build:`. `fix:` is only for fixes to the app's own code.
* A feature taken from someone else's fork or pull request, as code or as an idea,
  credits them: at least its first `feat` commit ends with a `Co-authored-by:` line for
  that author, beside any other trailers. Use the address they commit with, or their
  GitHub noreply address (`<id>+<login>@users.noreply.github.com`, the id from
  `gh api users/<login> --jq .id`).

## Commands

```bash
uv sync
just typing-qt  # once, for ty (the commit hook does it too)
uv run gridplayer
uv run pytest   # on every core; up to three files named run without workers
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run lint-imports
just test-real-app  # the real app's scenarios, which pytest leaves out
```

All of these are clean, with no baseline and nothing let off: keep it so. Where one
fails, its message says what to do; move or mend the code rather than adding an
exception.

## Skills

What each part of the app goes by is in `.claude/skills/<name>/SKILL.md`. Load the
skill, or read the file, before working on that part:

* `player-managers`: managers, commands, actions, menus, signals, grid modes, and
  what a setting's change does.
* `video-block`: a video cell and its parts.
* `settings-dialogs`: adding or changing a setting, the Settings and Playlist windows.
* `ui-strings`: any text the user sees: its context, translator notes.
* `plugins`: the plugin API, the guard, the app's own plugins.
* `vlc-mpv`: code on libVLC or libmpv.
* `qt-traps`: events, drags, overlays, windows, screens, GL.
* `unit-tests`: fixtures, stand-ins, waiting.
* `real-app`: seeing a change work in the real app, scenarios, benchmarks.

## Code

* `importlinter.toml` sets the app's layers and which package of `gridplayer/utils/`
  may import which. A new module there goes into the package it belongs to, beside them only
  if it is a helper for anything.
* `Any` only where anything really is taken. What may be None but is there by the time
  it is used is a property giving `there(thing, "The frame has no video loaded")`
  (`gridplayer/utils/there.py`), which raises where there is none. For Qt's own:
  `running_app()`, `window_of()` and `parent_of()` (`gridplayer/utils/qt.py`).
* Where `typings/` says that Qt may give None and it never does, a line in
  `scripts/type_safety/qt_typings.py` is the answer, not a check in the app; and only
  where Qt's documentation or source says so.
* The Flatpak runs on the KDE runtime's Qt 6.11, older than PyQt6's wheels: use nothing
  newer than 6.11.

## Tests

* No check is dropped or weakened to make a test pass or while one is reworked: one
  that looks needless or wrong is told to the user.
* Test with the clips `tests/real_app` makes, never with videos found elsewhere on the
  machine.
