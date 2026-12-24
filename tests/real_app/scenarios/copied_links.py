"""A link to a video, or a file's path, opened as it is copied, and what isn't
one left alone."""

SETTINGS = {"plugins/copied_links": True, "copied_links/paths": True}


def scenario(d):
    from PyQt6.QtWidgets import QApplication

    manager = d.managers.copied_links
    # the run's own clipboard: nothing else copies to it
    manager._reader._is_own_copy = lambda: False

    base = d.serve_with_ranges(d.media.root)
    link = f"{base}/{d.media.feature.relative_to(d.media.root).as_posix()}"
    copy = QApplication.clipboard().setText

    copy(f"{base}/page.html")
    d.pump(0.5)
    d.check("a page is left", not d.cells)

    copy(str(d.media.root / "no such.mp4"))
    d.pump(0.5)
    d.check("a path to nothing is left", not d.cells)

    copy(link)
    b = d.wait_for_cell("feature.mkv")

    copy("")
    copy(link)
    d.pump(0.5)
    d.check("not opened twice", len(d.cells) == 1)

    copy(f'"{d.media.clips[0]}"')
    d.wait_until(lambda: len(d.cells) == 2, "the file is opened by its path")

    d.check("ticked in the menu", d.ask("copied_links.is_watching"))
    d.act(b, "copied_links.watch")
    d.check("unticked", not d.ask("copied_links.is_watching"))

    copy(link + "?again")
    d.pump(0.5)
    d.check("nothing opened while it is off", len(d.cells) == 2)
