"""Free Tiles: Fill Space, undone, Fit Tile to Video and Lock Tile, from
the video menu and from the tile's own overlay buttons."""

from gridplayer.utils.layout.free_tiles import Rect
from tests.real_app.support.cells import click_overlay, open_videos

SETTINGS = {"playlist/overlay_show": "always"}


def _px(d, cell) -> tuple:
    page = d.managers.grid.free_page()
    r = page.tiles.rects(page.rect.width(), page.rect.height())[cell.video_id]
    return tuple(round(v) for v in r)


def _buttons(cell) -> dict:
    o = cell.overlay
    return {
        name: (
            not getattr(o, name).isHidden(),
            getattr(o, name).is_available,
            getattr(o, name).is_down,
        )
        for name in ("fill_space_button", "fit_video_button", "lock_tile_button")
    }


def scenario(d):
    # c big enough for its overlay's size buttons (see OverlayLayout.FULL)
    a, b, c = open_videos(d, *d.media.clips, size=(1600, 1000))
    d.pump(0.5)
    d.act(a, "grid.mode.free_tiles")
    d.pump(0.5)

    page = d.managers.grid.free_page()
    width, height = page.rect.width(), page.rect.height()
    d.managers.grid.set_free_tiles(
        {
            a.video_id: Rect(0, 0, width / 2, height / 2),
            b.video_id: Rect(width / 2, 0, width, height / 2),
            c.video_id: Rect(width * 0.5, height * 0.55, width * 0.9, height * 0.9),
        },
        width,
        height,
    )
    d.pump(0.5)
    d.note(f"page {width}x{height}; c {_px(d, c)}")

    for cell in d.cells:
        cell.overlay_control.show()
    d.pump(0.3)
    c.cell_size.sync_steps()
    d.note(f"c buttons {_buttons(c)}")
    d.check(
        "tile buttons shown",
        all(shown for shown, _, _ in _buttons(c).values()),
        _buttons(c),
    )
    d.shot("before")

    # from the overlay button
    click_overlay(d, c, "fill_space_button")
    d.pump(0.5)
    filled = _px(d, c)
    d.note(f"filled {filled} buttons {_buttons(c)}")
    d.check(
        "filled to the room below the top two",
        filled == (0, round(height / 2), width, height),
        filled,
    )
    d.check(
        "no room left: fill button off",
        not _buttons(c)["fill_space_button"][1],
        _buttons(c),
    )
    d.shot("filled")

    # undone, back where it was
    d.act(c, "grid.undo")
    d.check_soon(
        "undone",
        lambda: (
            _px(d, c)
            == (
                round(width * 0.5),
                round(height * 0.55),
                round(width * 0.9),
                round(height * 0.9),
            )
        ),
        lambda: _px(d, c),
    )

    # from the menu
    d.act(c, "tiles.fill_space")
    d.check_soon("filled from the menu", lambda: _px(d, c) == filled, lambda: _px(d, c))

    d.act(c, "tiles.fit_to_video")
    d.pump(0.5)
    fit = _px(d, c)
    shape = c.picture_shape
    d.note(f"fit {fit} shape {shape}")
    d.check(
        "the tile its video's shape",
        abs((fit[2] - fit[0]) / (fit[3] - fit[1]) - shape) < 0.02,
        (fit, shape),
    )
    d.shot("fit")

    click_overlay(d, c, "lock_tile_button")
    d.pump(0.5)
    d.note(f"locked buttons {_buttons(c)}")
    d.check("locked", d.managers.tiles.is_locked(c.video_id))
    d.check(
        "locked: lock down, fill and fit off",
        _buttons(c)["lock_tile_button"][2]
        and not _buttons(c)["fill_space_button"][1]
        and not _buttons(c)["fit_video_button"][1],
        _buttons(c),
    )
    d.shot("locked")

    # out of Free Tiles, the tile buttons go
    d.act(a, "grid.mode.rows_first")
    d.check_soon(
        "no tile buttons out of Free Tiles",
        lambda: not any(shown for shown, _, _ in _buttons(c).values()),
        lambda: _buttons(c),
    )
