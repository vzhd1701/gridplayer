# A file's own settings, and what a cell keeps on another file

Postponed 2026-12-10. Not started; the decisions below are open.

## Where it came from

Talked about 2026-12-10, while building the sync offset (`SYNC_OFFSET.md`). A cell moving to another file (the next
or the previous in its folder or on its list) used to keep the audio and subtitle delays set for the file before: set to
fit one file, wrong for the next, with nothing on screen to say so. They now go back to 0 there, as the loop, the
position, the sync offset and the audio and subtitle files added do.

Two questions came out of it:

- Should the viewer choose what a cell keeps when it moves to another file?
- Should a file remember what was set for it, and have it back when it is played again?

## What there is today

A cell's settings come in two layers: the New Videos defaults, taken once when the cell is made, and the cell's own
changes, which it takes along to every file it plays (`Video` in `models/video.py`).

`NavigationControl.switch_to` (`widgets/video_block_navigation.py`) puts another file in the cell. It resets:

- the loop and the position;
- the sync offset (`sync.forget_offset`);
- the audio and subtitle files added (`_forget_files_of_previous_video`);
- the audio and subtitle delays;
- the title (the bookmarks come with the file, from the playlist's registry).

All the rest goes on to the next file: volume, mute, maximum volume, audio effects, audio device, the track picks,
speed, the picture (brightness and the rest), zoom, crop, shape, position of the picture, rotation, deinterlace,
the subtitle look, the end action, stream quality, network retries, colour.

The bookmarks are already kept by file: `BookmarksRegistry` (`player/managers/bookmarks.py`), in the playlist, keyed by
`file_key` (`utils/bookmarks.py`: a path as Windows compares it, a YouTube video by its id), shared by the cells
playing the file or each cell's own (`playlist/bookmarks_shared`).

## What other players do

- **Kodi** keeps each file's video and audio settings (delays, picture, zoom, the tracks) in its database, and offers
  "Set as default for all media" to make them everyone's.
- **mpv** writes a file's position and the options changed to its watch-later folder when quitting with it
  (`Shift+Q`, or `save-position-on-quit`), and reads them back when the file is opened again. Options changed while
  playing otherwise go on to the next file unless named in `reset-on-next-file`.
- **VLC** remembers where a file was left, not its settings.

## The idea in short

Build the second first. Once a file has its settings back, what a cell keeps on another file mostly stops
mattering: what was set for the file before doesn't follow it out to the next.

## A file's own settings

### What a file remembers

Only what was changed for it, never a copy of every setting: an override over what the cell takes along, as the
playlist keeps only its own values over the global ones (`PlaylistSettings`).

What a file is likely to need on its own, and remembers:

- audio delay, subtitle delay;
- the audio and subtitle track picked (by track: the same file has the same tracks);
- the audio and subtitle files added beside it;
- crop and crop shape (its own black bars), its shape (aspect ratio), deinterlace;
- the loop (already reset on another file).

What belongs to the cell, and is not remembered by file: volume and mute, speed, zoom and the picture's position,
the picture (brightness and the rest), audio effects, the subtitle look, the end action, colour, stream and network
settings.

Not remembered at all:

- **The sync offset:** it means something only against the other videos, not by a file on its own.
- **The position:** the playlist already saves where each cell was left; a "resume where left" by file is a feature of
  its own.

### Where it is kept

In the playlist, by `file_key`, as the bookmarks are: a playlist is what a viewer opens again, and it comes with what
was set for its files.

Not app-wide, in a database of the user's folder:

- it would grow with every file ever played;
- files are moved and renamed, and paths change between machines;
- many links carry a token that changes every time, so the link names nothing for long.

Links are left out, or only those with a lasting key (a YouTube id, as `file_key` reads it). Streams from a channel
provider, which hands out a new link each time, never.

### When it is taken and when it is written

- **Taken:** as a file is loaded in a cell. In order: what the file remembers, else what the cell takes along, else
  the New Videos defaults.
- **Written:** as soon as one of the settings above is changed for the file, from the menu, a key or the Parameters
  window. Kodi does it this way; asking every time would be a nuisance.
- **The same file in two cells:** shared, as the bookmarks are by default. Changed in one, the other follows? Or only
  the next time it is loaded? (Open.)

### Seen, not hidden

A file opening with an audio delay of +0.3 s that nobody remembers setting is the surprise the reset on another
file just took away. So:

- **A short note as it loads,** in the cell, as "Audio delay: +0.3 s" is: "Remembered: audio delay, crop".
- **In the Parameters window:** a value the file remembers is marked as such, beside its reset.
- **Forget This File's Settings** in the cell menu, and in the Parameters window.
- **A switch** to turn it all off: in the New Videos settings, or the Playlist settings. On by default? (Open.)

## What a cell keeps on another file

A list of every setting to tick is too much: some 25 settings, most never looked at, each to understand. If it is
wanted at all, a few groups, each kept or not, in the New Videos settings:

- **Picture:** zoom, crop, shape, position, the picture's settings. Kept.
- **Sound:** volume, effects. Kept.
- **Speed.** Kept.
- **Tracks:** the audio and subtitle picks. Kept.

What fits one file always resets: the delays, the loop, the position, the sync offset, the files added.

Build it only if people ask, after a file's own settings: with those, the reason to stop the zoom going on to the
next file (the next needs another) is gone.

## Open decisions

1. On by default, or a switch to turn on? And where: New Videos settings, Playlist settings, or both?
2. The same file in two cells: one entry they share (as the bookmarks by default), or one each?
3. A change in one cell reaches the other cells playing the file at once, or the next time it loads?
4. Links: left out, or YouTube and other sites with a lasting id in?
5. The list's tags (an m3u's aspect ratio and crop for an item): are they under a file's remembered settings, or
   over them?
6. "Make This Everyone's", as Kodi's "Set as default for all media": copy a file's settings to the New Videos
   defaults? Or leave it out.
7. The groups of "what a cell keeps": wanted at all?

## Stages

1. **The registry:** a file's settings by `file_key` in the playlist, saved and read with it; old playlists without
   it read as before. A model of the overrides (which settings, their values), its own tests.
2. **Taken on load:** `set_video` / `switch_to` put the file's settings over the cell's; the note as it loads.
3. **Written on change:** each remembered setting's setter writes it to the registry (the audio and subtitle parts,
   the view, the crop).
4. **Seen:** Forget This File's Settings in the menu; the marks and the button in the Parameters window; the switch.
5. **What a cell keeps** (only if wanted): the groups, in the New Videos settings, read by `switch_to`.

## Testing

- Unit tests for the registry and the overrides, as the bookmarks' (`tests/test_bookmarks*.py`).
- A real-app scenario: a folder of three files, a delay and a crop set on the second, on to the third and back:
  the second has them, the third doesn't; saved and opened again, the same.
- Lists and folders, a file in two cells, a file in two playlists, a link with a YouTube id, a channel stream, a file
  renamed or gone.

## Size

Medium: the load path, the switch to another file, the playlist's format, the Parameters window and the menu. Some
days, most of it the setters writing to the registry and the window's marks.
