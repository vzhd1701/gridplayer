---
name: ui-strings
description: Which translation context a GridPlayer UI text takes, and when it needs a translator note. Use before adding or rewording any text the user sees - menu item, action, setting label, tooltip, dialog, status line. Not for updating the translations themselves (docs/TRANSLATIONS.md).
---

# Texts the user sees

`pylupdate6` only takes out `translate("Context", "Text")` or `self.tr("Text")` with
the texts written out in the call: no wrapper such as `_t(text)`, no context in a
constant, none inside an f-string. Translate first, then format.

A table made as its module is imported (`gridplayer/params/actions/`,
`gridplayer/params/menu.py`) has no translator yet. A title there is
`later.translate("Context", "Text")` (`gridplayer/utils/later.py`), read with
`later.shown()`; `later.choice(names, key)` is for a setting's choice,
`later.fill("{}: %v", text)` for a text set into another.

## Context

* A choice or toggle shown both in the menu and in the settings form uses one
  context named after the setting (`Transform`, `When Finished`, `Playlist
  Settings`); one shown in the menu and the Parameters window, `Video Parameters`.
* Other menu texts use `Actions`; others of the settings form `SettingsDialog`.
* The same English with two meanings in one context needs a disambiguation
  argument, not a note.

## Translator notes

A note (`#: ...` on the line above the call; inside a call split over lines, right
above `translate(`) says what the translator can't see in the text itself. The same
text in one context has the same note everywhere. Write one only for:

* a word or two that reads more than one way: "Check", "Every", "soon" (a verb or a
  noun? a button or a value?);
* a placeholder whose content its name doesn't make clear: say what fills it, with
  an example (`WHEN is as "in 5 minutes"`);
* a fragment set into another text, or one another text is set into;
* something to keep as it is: `%%`, a file filter's patterns;
* text shown only on one system, when that changes its wording (macOS's "menu
  bar").

None for a full sentence that reads clearly on its own, a plain menu item or label,
or the English said again in other words. Keep it short and plain.
