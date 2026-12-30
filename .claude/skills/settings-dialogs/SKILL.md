---
name: settings-dialogs
description: How GridPlayer's Settings dialog and Playlist window are built, and what a setting needs - default, field, place on a page, binding, reset. Use before adding, renaming, moving or removing a setting, or changing how settings are shown, searched, saved or reset.
---

# Settings and their dialogs

The Settings dialog and the Playlist window
(`gridplayer/dialogs/playlist_settings.py`) are built in code on one shell
(`gridplayer/dialogs/paged_dialog.py`), from two places:

* `gridplayer/params/settings_fields/` says what a setting is: its kind of field,
  label, range, choices, tooltip, and the rules that grey it out or hide it
  (`enabled_when`, `shown_when`, `shown_if`, `unavailable`).
* `gridplayer/params/settings_pages.py` says where it is shown: groups, pages,
  sections and rows naming settings by key. Only the page owns display order. A
  `Slot("name")` is filled by `SettingsDialog._slot_<name>`, for what isn't a
  setting (buttons, the cookie list). `PLAYLIST_PAGE` and `VIDEO_PAGE` are the
  Playlist window's too; its Bookmarks and Lists pages are made by their managers,
  only once shown, and change as they go, Cancel putting them back.

`gridplayer/widgets/settings_form.py` builds a page;
`gridplayer/widgets/settings_editors.py` has an editor for each kind of field.

## Adding a setting

1. A default in `gridplayer/settings.py`, then `just typing-settings`.
2. A field, and a place on a page: `tests/test_settings_fields.py` checks that the
   three agree. One that doesn't take effect at once says when (`applies`):
   `RELOAD` has the videos opened again and `RESTART` tells the user to restart, as
   the Settings window closes.
3. If it is saved with a playlist, a binding in
   `gridplayer/params/settings_bindings.py` and a model field. Saving goes by the
   bindings, never by the fields.
4. What acts on its change lists it in `on_settings` (the `player-managers` skill).

## Saving and resetting

`SettingsForm.persistence_result()` is the contract for both dialogs: `SetValue`
writes a value, `ResetValue` removes it, and an absent key leaves storage alone.
`gridplayer/models/settings_draft.py` owns each field's stored value, first display
and pending edit or reset.

* Reset goes back to the factory default in the Settings dialog and to the global
  setting in the Playlist window. A setting saved at its default is removed from the
  ini (`Settings().reset`), not written.
* A playlist keeps only its own values, unless "Save all settings in the playlist"
  is on (`PlaylistSettings.keep_all`). An edit there makes an override, even back to
  the inherited value; a reset removes it.
* An untouched value that is shown rounded, clamped or as a fallback keeps its
  original. A reset restores the raw default, even if it can't be shown exactly; a
  later edit supersedes it. Retired languages are put to the default on purpose.

## Search

A field that fills its page (a list, a table) is found only through its page and
section titles, unless its editor implements `count_found` / `show_found`, as the
shortcuts do.

In tests: `dialog.widget("section/key")`, `dialog.pages["id"]`,
`dialog.forms["id"]`, and `dialog.search("text")`, which runs at once; typing into
the box waits for a pause.
