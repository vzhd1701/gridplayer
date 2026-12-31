---
name: video-block
description: How a GridPlayer video cell is built - VideoBlock and its parts, VideoLoad, the moments parts are told of, guards, commands, dialogs. Use before changing gridplayer/widgets/video_block*.py, adding a part, or adding something a single video does, keeps or shows.
---

# Video block parts

`VideoBlock` (`gridplayer/widgets/video_block.py`) keeps the core: which video is
in it, playback, rate and its Qt events. Everything else lives in a part, a
`VideoBlockPart` subclass in its own `video_block_<part>.py`, kept on the block as
an attribute and listed in `video_block_parts.py`, nowhere else.

* A part reaches its block through `self._block`, by its public names only. What
  it changes of the block's own is a method there. Moving a method into a part,
  every `self.x` that is the block's becomes `self._block.x`, and a bare `self`
  passed on (to a dialog, a signal, `ctx.commands`) `self._block` too: a test with
  a `Mock` block will not notice.
* `block.video_params` and `block.video_driver` raise where the cell has no video,
  or none opened: ask `has_video` / `has_driver` first, never `is None`.
* Where the cell has got to with its video (stopped, waiting, loading, reconnecting,
  ready, failed, closing) is its `phase` (`cell_phase.py`), changed by `enter()` alone
  and never worked out from the player, a timer or a flag. What the viewer wants, to
  play or be paused, is apart: `playback_state`. A new timer belongs to a phase and
  stops as it is left. A step that makes no sense fails the tests: `test_cell_phase.py`
  has what each thing asked does in every phase.
* Whether the video stands still is `block.is_paused`; `video_params` says only what
  the viewer wants of it, which is saved. What the app pauses for a while it holds,
  `block.hold(CellHold.AWAY)`, and lets go of: nothing to remember and play again.
* What belongs to one load of the video (what its site said, the stream and files
  its player was opened with) goes in `VideoLoad` (`video_block_load.py`), read as
  `block.load.x`: made anew as a load starts and as another video is put in the
  cell, so nothing in it is ever cleared by hand. A plugin keeps its own in its
  part, from `load_started`.
* The block tells every part of nine moments (see `VideoBlockPart`,
  `video_block_guards.py`): what a part does then goes in its method of that name,
  not in a call from the block. None may count on another part's having run: where
  the order matters, the block calls the one by name. What sets a value on the
  video (`audio.set_volume`) is a plain call too.
* Parts are made in `VideoBlock.__init__`, in the order listed; `opening`, whose
  link resolver connects to others as it is made, after those.
* What a block may use of `ctx`, and which commands, is typed in
  `video_block_context.py`: one it starts to call goes in there.
* While the active video loads, or shows a network error, only a command marked
  `@while_loading` runs. The `only_initialized` / `only_seekable` / ... guards work
  on part methods as well; they ask the block.
* Commands name part methods with a dot: `("active_block.do", "navigation.next")`,
  `manual_seek("bookmarker.seek", i)`.
* A part that acts on a setting's change lists it in its own `on_settings`, as a
  manager does; the slot is called on that part of every video open.
* What the seek bar marks is what each part's `seek_marks()` gives: override it,
  and call `self._block.update_seek_marks()` when the marks change.
* A window it opens is asked for through `ctx.dialogs`
  (`gridplayer/dialogs/block_dialogs.py`), as dialogs are a layer above: a new one
  is a method there. What asks gives `None` on Cancel, which changes nothing. A
  question asked of one video and of all is one method for both.
* What asks goes through `self._block.ask(lambda: ...)`: the video plays on under the
  window, and may be closed or another by the time it is answered, which gives `None`
  too. `is_of_cell=True` for a setting every video put in the cell goes by.

Stand-ins for tests are in the `unit-tests` skill.
