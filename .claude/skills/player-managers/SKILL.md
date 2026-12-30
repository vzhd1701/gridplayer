---
name: player-managers
description: How GridPlayer's managers (gridplayer/player/) fit together - commands named by actions and menus, signal connections and their order, settings they are told of, event filters, start and stop, work off the GUI thread. Use before adding or changing a manager, a command, an action or menu item, a signal between managers, a grid mode, or what a setting's change does.
---

# The player's managers

`gridplayer/player/managers/base.py` says what a manager declares, and
`docs/wiring/MANAGERS.md` and `docs/wiring/COMMANDS.md` map what they come to.
Read the maps rather than searching for who calls what. `just wiring` makes them
again, and tests fail while they are out of date. Read their diff: a slot moved
within a signal is a change of behaviour.

## Making one

* It goes in `player.MANAGERS` and `gridplayer/player/app.py`. Managers are made,
  started and connected in that order, so it is also the order of a signal's
  slots: where one must come before another, say so with `after`, not by its
  place in the list.
* `start()` runs once all are made and connected: other managers can be called
  from then on, not in `__init__`. `stop()` runs in the reverse order as the
  player closes, before the process ends: let go there, don't connect to
  `window_state.closing`.
* What others read of it is a property, or a method if it is worked out:
  `self._app.grid.grid_state()`. The context (`self._ctx`) is only for what video
  blocks read.
* Something slow with one answer runs on `OffThread`
  (`gridplayer/utils/off_thread.py`), not on a thread started by hand: it answers
  on the GUI thread, with the error where it raised one. `mostly_waits=True` for
  what waits on a disk or a server.

## Calls and commands

* A manager calls another's public method through `self._app`, written in full
  each time: `self._app.closed_videos.remember(...)`. Under another name or by
  `getattr` the map can't see it.
* An action or a menu names a command with its manager, `grid.undo`. The manager
  gives it, without the prefix, in `does` (what is chosen), `asks` (a tick, a
  value, whether an item is there: `is_`, `has_`, `can_`, `get_`...) or `menus`
  (what fills a menu: `..._menu`). What turns something on or off is `toggle_x`,
  what opens a dialog for a value `ask_x`.
* A video's own command is an argument: `("active_block.do", "navigation.next")`,
  `("video_blocks.do", ...)` for all, `("active_block.ask", ...)` for a value.
* A video block and its parts have no `_app`: what they call is in the manager's
  `commands`, by a bare name (`ctx.commands.lock_tile(...)`), and nothing else is.

## Signals

* A connection to another manager's signal is declared in `connections`, never
  made in code, or the map would miss it: the scenario `wiring` fails on one
  (`wiring.undeclared_slots`, also handy on a running app). A signal named with a
  leading `_` is its manager's own.
* Only `VideoBlocksManager` has `block_connections`, made as each block is:
  `("block.sync_view", "sync_view(block)")`, the `(block)` for a slot told which
  one. Another manager hears of a block by one of its signals
  (`picture_shape_changed`).

## Settings

* A manager that acts on a setting's change lists it in `on_settings` with the
  slot to call. The slot gets nothing and reads what it needs from
  `PlaylistSettings()`, or from `Settings()` where no playlist can have its own.
  It is told when the value in effect changes, whatever changed it: set the
  value, don't call the slot too.
* `Settings().set` alone tells nobody: only what the Settings window changes that
  way is told, once it closes.
* Keep no copy of a setting, in the context or on a manager: read it each time.
* All players open at once save to one file: each goes by the settings as it
  started, and what it changed (`Settings().hold()`). One that players are to
  have in common goes in `SHARED_SETTINGS` (`gridplayer/settings.py`), read anew
  each time.

## Actions

* One goes into its domain's module in `gridplayer/params/actions/`. Its id is
  `domain.action` (`audio.delay.later`), with `.all` at the end for `[ALL]` and
  for nothing else.
* Users' keymaps are saved by the ids: **change one released only with the old
  one led to the new** (`OLD_ACTION_NAMES`, `gridplayer/params/action_ids.py`).
  No test can tell that one was renamed.

## The grid

What a grid mode does in its own way is a method of its kind of grid (`GridKind`,
`gridplayer/player/managers/grid_kind.py`), which `GridManager` calls of the kind
it is in: add no `if` on the mode there, but where one mode turns into another.
