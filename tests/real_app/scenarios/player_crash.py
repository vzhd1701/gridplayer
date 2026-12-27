"""A player broken in a way the app can't go on from is said in the window its own
exceptions are, whichever told of it: the cell, or the process its player ran in, from
that one's thread. Nothing is raised on the way."""

from threading import Thread

from gridplayer.dialogs import excepthook

SETTINGS = {"player/video_driver": "vlc_sw"}


def scenario(d):
    clip = d.media.clips[0]
    d.open(clip)
    cell = d.wait_for_cell(clip.name)

    said = []
    excepthook.fatal = said.append

    cell.video_driver.video_driver.crash.emit("a cell's player")
    d.wait_until(lambda: said == ["a cell's player"], "the cell's crash is said", 5)

    (process_manager,) = d.managers.video_driver._process_managers.values()
    said.clear()

    # as its loop does, less taking the processes down
    Thread(target=process_manager.crash.emit, args=("a process",)).start()
    d.wait_until(lambda: said == ["a process"], "the process's crash is said", 5)

    d.pump(0.3)
    d.check("each once", len(said) == 1, said)
