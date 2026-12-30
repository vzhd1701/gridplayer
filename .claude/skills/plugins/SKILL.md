---
name: plugins
description: How GridPlayer plugins work - what the app may know of them, the guard that switches a failing one off, their settings and switch. Use before changing gridplayer/plugin_api.py, gridplayer/plugins/ or gridplayer/utils/plugin_guard.py, writing a plugin, or giving plugins a new way into the app.
---

# Plugins

`gridplayer/plugin_api.py` says what a plugin adds and how; those of the app's own
are in `gridplayer/plugins/`, listed in its `__init__.py`.

* Nothing in the app imports a plugin or names one: what it needs of the app
  becomes something any plugin can have. Only a setting saved under an older name,
  from before it was a plugin, is led to the new one in `gridplayer/settings.py`
  (`_migrate_legacy_keys`).
* Everything it adds starts with its id: `load` refuses the whole plugin over one
  wrong name.
* Its classes are guarded: what a method raises goes to the log and switches the
  plugin off, so a test that calls one through the player sees no exception. The
  unit tests and the real-app driver fail on a plugin that failed instead. One
  meant to fail sets `MAY_PLUGINS_FAIL` in a scenario, or takes it with
  `plugin_guard.failures.take()`.
* Once it fails, its manager's `stop()` is still called, once, and nothing else is:
  what it holds outside itself (a file, a hook) is let go there.
* A new way for the app to call a plugin gets a place in `tests/broken_plugins.py`,
  for the `plugins_fail` scenario to fail at. An answer the app goes on with is
  checked in the guard too (`_PART_CHECKS`, `_MANAGER_CHECKS` in `plugin_api.py`):
  a wrong one would raise in the app's own code, and end it.
* Its settings are on one page of its own (`api.page`), opened from its row on the
  Plugins page, never among the app's pages, and are there while it is off too: its
  `settings` function is always called, `register` for real only once it is on.
  Off, `register` is called as the Settings window opens, to tell what it would add
  to the menu: it does nothing but call the api.
* Its switch on the Plugins page is the only one: no "use it" setting on its page.
* Its manager can't have `block_connections`: its part of the video block connects
  to the block.
