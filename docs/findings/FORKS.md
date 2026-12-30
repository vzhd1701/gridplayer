# What the forks of GridPlayer do

Read 2026-12-23, to see what a plugin would have to be able to do. The plugins there are now came of it: opening
copied links is Owlz71's idea. Taking anything over credits its author (`AGENTS.md`, Commits).

GitHub lists 217 forks, 6 of them gone. 34 have commits of their own; read by their commits and diffs, nothing run.
Left out below: three of no use here (a licence badge, a renamed file, a revert).

## Could be plugins: 11 forks

| Fork | What | What it had to change in the app |
| --- | --- | --- |
| nomayooo (224 commits, 38,600 lines, still going) | Favourites library with covers looked up on sites, loops exported by ffmpeg, file search through Everything, sessions, cells moved to a new window | 36 new files, 7 of them managers, a settings page, menus that fill themselves, pictures over a cell, fields on `Video` |
| Franisz | Camera archive on a NAS: days, motion, one 24-hour seek bar over many clips | 36 files: a dialog, a block part, buttons, the seek bar's scale, playlist fields, a step while a playlist opens |
| froggy35 | Queue: a long list fed through N cells; one video in every cell, spread in time | A manager, the end of a video taken over, buttons, new videos led to it first |
| Owlz71 | Opens links as they are copied; keeps streams on disk | A manager and a setting; a step before a link is resolved, a button |
| byeongdu | Lab cameras by EPICS (`pva://`, `pv://`), a crosshair | A frame of its own by the link's scheme, drawing over the picture, `pvapy` / `pyepics` / numpy |
| foobra | Crop steps read from a panorama stream; play position served over HTTP | Two actions, a step on load and on time, a server |
| thomasdesr | A script driving a video wall from outside | The single-instance socket, used on macOS too; settings from another file |
| westom13 | Sound panned by the cell's place in the grid | An action, a field on `Video`, told of grid changes, a pan the drivers don't offer |
| oprog | Sorting files: OK / Review renames, Delete, Next as buttons | Four buttons, a rename without reopening, the shuffle's choice |
| x4Cx58x54 | Writes every video's time to a CSV on a key | An action, a setting |
| Duckz289 | Each video plays for a set time, then the next (#351, PR #353 open) | A block part, a setting, positions kept in the playlist |

**In the app by now:** MPV (Brick2892, mjdelro, Areo-RGB), a list in one cell (HyuckMe), retry after a network error
(xdujiang), sync offset by hand (Brzjomo; theirs also lines up by sound, ours doesn't), subfolders and shuffle (Jadrie,
ar-ct), picture controls (ar-ct), cells of several sizes (Batesoooooo), no overlay (Jester9986).

**The app's own look or window, not a plugin's:** UI size and a title bar that hides (tathagatamishra), a borderless
window (Owlz71), full screen over every screen (froggy35), next / previous playlist (bogstoica-netizen), several A-B
loops, a picture over the seek bar and picking several cells (nomayooo). Each is for the user to take or not.

**Fixes, builds and keys only:** kayaal34 (merged), sjuxax, pedoc, dxdxdt, MikeInCa, LiberiFatali, harskish, zachstr2.

**Asked for without a fork:** driving the app from a script (#206) or the command line (#61), subtitles read aloud
(#211). bendy101's browser extension (#348) needs a helper program only as the app has no `gridplayer:` link.

## What a plugin needs, by how many of the 11 use it

| Need | Forks | On 2026-12-23 |
| --- | --- | --- |
| Actions with a key and a place in the menu | 8 | `ACTIONS` and the menu are read-only |
| Settings, most with a field to set them | 8 | `_default_settings`, fields and pages are closed |
| Told of each video: loaded, time, closing | 7 | `VideoBlockPart` has the six moments; the list of parts is closed |
| A button on a cell | 6 | None can be added |
| Its own data in the playlist | 5 | Unknown keys are lost on the next save |
| A say in what plays next | 4 | `EndingControl.reach` decides by itself |
| Drawing over a cell or on the seek bar | 3 | `seek_marks()` for marks; nothing for the picture |
| Links and sources of its own | 2 | Resolvers have `register()`; schemes and frames are closed |
| Driven from outside | 2, and 3 issues | The socket takes files to open, nothing else |

- **A manager and a block part are the two shapes** nearly all of them take, as the review said. New to the review's
  list: buttons on a cell, a say in what plays next, control from outside.
- **Control from outside may be the cheapest gain:** commands have names now (`grid.undo`), so a script could
  send them over the socket there is. It needs no plugin code in the app, so no trust or packaging question. Local only:
  foobra's server listens on every network interface.
- **Packaged builds do bite:** nomayooo's Save Session broke as QtNetwork isn't in the Windows and macOS builds. byeongdu's
  needs compiled libraries, so it can only run from source.
- **What stays out of reach of a small API:** the camera archive's seek bar, the library's covers, the EPICS frame. As
  plugins kept in the repo they could use more of the app, since a rename changes them too.

## Since then

What the app gives, looked at 2026-12-27: a plugin can now add actions with a key and a place in the menu, settings with a page of their own,
a manager, and a part of each video block, which is told of each video (`plugin_api.py`). It still can't add a button on
a cell, keep data in the playlist, have a say in what plays next, draw over the picture or add a kind of link. What is
planned of that is in `docs/ROADMAP.md`, "Plugins".
