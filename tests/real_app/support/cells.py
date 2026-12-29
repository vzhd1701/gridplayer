"""Videos opened in cells, closed, loaded again, their overlays' buttons clicked."""

from tests.real_app.support.mouse import click


def open_videos(d, *paths, size=None) -> list:
    """Each in a cell of its own, loaded, its picture's shape known; the window of
    that size first."""

    if size is not None:
        d.player.resize(*size)
        d.pump(0.3)

    d.open(*paths)
    d.wait_until(lambda: len(d.cells) == len(paths), f"{len(paths)} cells")
    d.wait_until(
        lambda: all(c.is_playable and c.picture_shape for c in d.cells), "all loaded"
    )

    return d.cells


def open_video(d, path):
    d.open(path)
    return d.wait_for_cell(path.name)


def close_video(d, block) -> None:
    d.act(block, "video.close")
    d.wait_until(lambda: block not in d.cells, "the cell is closed")


def reload_video(d, block, what="loaded again") -> None:
    # its old player is gone by the time this returns: it can't be taken for the new
    block.reload()
    d.wait_until(lambda: block.is_video_initialized, what)


def cell_named(d, name):
    """The cell of the file of this name."""

    return next(b for b in d.cells if b.video_params.uri.name == name)


def names_in_order(d) -> list[str]:
    """The videos' file names, in the order of their places in the grid."""

    blocks = d.ctx.video_blocks.blocks_for_ids(d.managers.grid.layout_order())
    return [b.video_params.uri.name for b in blocks]


def click_overlay(d, cell, name: str) -> None:
    """A button over the video clicked, by its name in the overlay. The overlay is up
    first, as the pointer coming over the video has it."""

    button = getattr(cell.overlay, name)
    cell.overlay_control.show()
    d.wait_until(button.isVisible, f"the overlay's {name} is shown", timeout=5)
    click(d, button)
