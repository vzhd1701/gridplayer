"""Shuffle on Load: a playlist with it on opens shuffled each time, its order being no
matter. Turned on in Settings only, it leaves the playlists with no word on it their
order, open, saved or opened again."""

import json
from pathlib import Path

# by chance in the order saved once in so many tries: 1 in 6 to the power
TRIES = 12


def _order(d) -> str:
    ids = d.managers.grid.layout_order()
    blocks = d.player._context.video_blocks.blocks_for_ids(ids)

    return "".join(block.video_params.uri.stem for block in blocks)


def _order_saved(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    videos = json.loads(text[text.index("{") :])["videos"]

    return "".join(Path(video["uri"]).stem for video in videos)


def _orders_opened(d, path: Path) -> set[str]:
    orders = set()

    for _ in range(TRIES):
        d.managers.playlist.load_playlist_file(path)
        d.wait_until(lambda: len(d.cells) == 3, "opened")
        orders.add(_order(d))

    return orders


def scenario(d):
    playlist = d.managers.playlist
    path = Path(d.out) / "order.gpls"

    a, b, c = d.media.clips[:3]
    d.open(c, a, b)
    d.wait_until(lambda: len(d.cells) == 3, "three videos")
    playlist._set_saved_playlist(path)
    playlist.cmd_save_playlist()
    d.check("saved as they are", _order_saved(path) == "cab", _order_saved(path))

    d.change_setting("playlist/shuffle_on_load", True)
    d.check("the playlist isn't changed by it", not playlist._is_playlist_changed())
    playlist.cmd_save_playlist()
    d.check("nor its order as saved", _order_saved(path) == "cab", _order_saved(path))

    orders = _orders_opened(d, path)
    d.check("it opens as saved", orders == {"cab"}, sorted(orders))
    playlist.cmd_save_playlist()
    d.check("and is saved so again", _order_saved(path) == "cab", _order_saved(path))

    d.change_setting("playlist/shuffle_on_load", False)

    # its own, from the menu: trading places is no change to it
    d.act(d.cells[0], "grid.shuffle_on_load")
    playlist.cmd_save_playlist()
    orders = _orders_opened(d, path)
    d.check("its own: shuffled", len(orders) > 1, sorted(orders))
    d.managers.grid.cmd_shuffle_layout()
    d.check("shuffled again, no change", not playlist._is_playlist_changed())
