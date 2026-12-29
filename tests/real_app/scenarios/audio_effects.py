"""The Audio tab's Effects card: what is set there reaches the player, as it
plays and on a reload. VLC has its three filters in its chain from the
start, only their settings changed after; mpv its chain set anew, the
equalizer's bands moved where they are. The video plays on through it. What
this libmpv hasn't got (the Mac package's: Even Out Volume and Night Mode) is
greyed out."""

from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QScrollArea

from gridplayer.models.audio_effects import AudioEffects, Levelling
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import NEEDED_FILTERS, unavailable_effects
from gridplayer.vlc_player import core_vars
from gridplayer.vlc_player.audio_effects import CHAIN

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/muted": False,
}


def _is_mpv(block) -> bool:
    return type(block.video_driver).__name__.startswith("VideoFrameMpv")


def _told(block) -> dict:
    """What the player has: VLC's chain and bands, or mpv's chain."""

    if _is_mpv(block):
        player = block.video_driver.video_driver._player
        if player is None:
            return {}
        filters = player.mpv._get_property("af") or []
        return {"af": " ".join(str(f) for f in filters)}

    vlc_player = block.video_driver.video_driver.player._media_player
    return {
        "audio-filter": core_vars.get_string(vlc_player, "audio-filter"),
        "equalizer-bands": core_vars.get_string(vlc_player, "equalizer-bands"),
    }


def scenario(d):
    d.open(d.media.feature)
    d.wait_until(lambda: d.cells and d.cells[0].is_playable, "the video is open")
    (block,) = d.cells
    d.wait_until(lambda: len(block.audio.tracks) == 2, "its sound")
    is_mpv = _is_mpv(block)
    missing = unavailable_effects(abilities.known()) if is_mpv else frozenset()

    if not is_mpv:
        d.check(
            "VLC's three filters in from the start",
            _told(block)["audio-filter"] == CHAIN,
            _told(block),
        )

    manager = d.player._managers_inst["video_parameters"]
    d.act(block, "picture.parameters")
    window = manager._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card("audio_effects")
    d.pump(0.5)
    page = window.audio_page

    d.check(
        "greyed out where the player can't",
        (page.levelling_box.isEnabled(), page.night_box.isEnabled())
        == ("levelling" not in missing, "is_night_mode" not in missing),
        missing,
    )
    if "levelling" not in missing:
        strong = page.levelling_box._keys.index(Levelling.STRONG)
        page.levelling_box.setCurrentIndex(strong)
    if "is_night_mode" not in missing:
        page.night_box.setCurrentIndex(page.night_box._keys.index(True))
    page.eq_box.activated.emit(page.eq_box._keys.index("rock"))
    d.pump(0.5)

    effects = block.video_params.audio_effects
    d.check(
        "the video has them",
        (effects.levelling, effects.is_night_mode, effects.eq_preset)
        == (
            Levelling.OFF if "levelling" in missing else Levelling.STRONG,
            "is_night_mode" not in missing,
            "rock",
        ),
        effects,
    )
    if is_mpv:
        d.wait_until(
            lambda: all(
                name in _told(block)["af"]
                for effect, names in NEEDED_FILTERS.items()
                if effect not in missing
                for name in names
            ),
            "mpv's chain with those it can",
        )
    else:
        d.wait_until(
            lambda: (_told(block)["equalizer-bands"] or "").startswith("8.0 4.8"),
            "VLC's bands as Rock's",
        )
        d.check(
            "its chain as it was",
            _told(block)["audio-filter"] == CHAIN,
            _told(block),
        )

    started = block.time
    slider = page.eq_bands._sliders["eq_band_0"]
    for steps in range(80, -1, -10):
        slider.setValue(steps)
        d.pump(0.05)
    d.pump(0.5)
    d.check(
        "the band moved, custom",
        block.video_params.audio_effects.eq_bands[0] == 0.0
        and page.eq_box.currentText() == "Custom",
        block.video_params.audio_effects,
    )
    if not is_mpv:
        d.wait_until(
            lambda: (_told(block)["equalizer-bands"] or "").startswith("0.0 4.8"),
            "VLC's first band at 0",
        )
    d.wait_until(lambda: block.time > started + 500, "it plays on")
    d.shot("effects", window)

    window.undo_button.click()
    d.pump(0.3)
    d.check(
        "the slider's moves one change",
        block.video_params.audio_effects.eq_preset == "rock",
        block.video_params.audio_effects,
    )

    d.act(block, "video.reload")
    d.pump(1.0)
    d.wait_until(lambda: block.is_playable, "loaded again")
    d.wait_until(lambda: len(block.audio.tracks) == 2, "its sound again")
    if is_mpv:
        d.wait_until(lambda: "firequalizer" in _told(block)["af"], "mpv's chain again")
    else:
        d.wait_until(
            lambda: (_told(block)["equalizer-bands"] or "").startswith("8.0 4.8"),
            "VLC's bands again",
        )

    reset = window.card_resets["audio_effects"]
    d.wait_until(reset.isEnabled, "the card's reset")
    reset.click()
    d.pump(0.5)
    d.check(
        "none again",
        block.video_params.audio_effects == AudioEffects(),
        block.video_params.audio_effects,
    )
    if is_mpv:
        d.wait_until(lambda: _told(block)["af"] == "", "mpv's chain empty")
    else:
        d.wait_until(
            lambda: set((_told(block)["equalizer-bands"] or "x").split()) == {"0.0"},
            "VLC's bands flat",
        )
        d.check(
            "the filters stay in",
            _told(block)["audio-filter"] == CHAIN,
            _told(block),
        )

    # and from the menu, ticked there
    night_action = d.managers.actions.by_id["audio.night_mode"]
    d.check(
        "Night Mode greyed out where the player can't",
        night_action.is_enabled == ("is_night_mode" not in missing),
    )
    if night_action.is_enabled:
        d.act(block, "audio.night_mode")
    d.act(block, "audio.equalizer.pop")
    effects = block.video_params.audio_effects
    d.check(
        "the menu's",
        effects.is_night_mode == ("is_night_mode" not in missing)
        and effects.eq_preset == "pop",
        effects,
    )
    d.check(
        "ticked in it",
        night_action.check_if() == effects.is_night_mode
        and d.managers.actions.by_id["audio.equalizer.pop"].check_if()
        and not d.managers.actions.by_id["audio.equalizer.rock"].check_if(),
    )
    if is_mpv:
        d.wait_until(lambda: "firequalizer" in _told(block)["af"], "mpv's chain")
    else:
        d.wait_until(
            lambda: (_told(block)["equalizer-bands"] or "").startswith("-1.6 4.8"),
            "VLC's bands as Pop's",
        )

    # its own bands: the menu's Custom ticked, which opens the window on them
    window.close()
    d.pump(0.3)
    block.audio.set_effects(block.video_params.audio_effects.with_band(0, 3))
    d.check(
        "Custom ticked, no preset",
        d.managers.actions.by_id["audio.equalizer.custom"].check_if()
        and not d.managers.actions.by_id["audio.equalizer.pop"].check_if(),
    )
    d.act(block, "audio.equalizer.custom")
    d.wait_until(window.isVisible, "the window open again")
    d.pump(0.5)
    page = window.audio_page
    area = page.eq_bands.parentWidget()
    while not isinstance(area, QScrollArea):
        area = area.parentWidget()
    bar = area.verticalScrollBar()
    top = page.eq_box.mapTo(area.widget(), QPoint(0, 0)).y()
    bottom = page.eq_bands.mapTo(area.widget(), QPoint(0, page.eq_bands.height())).y()
    d.check(
        "on the bands, in view",
        not page.eq_bands.isHidden()
        and bar.value() <= top
        and bottom <= bar.value() + area.viewport().height(),
        (top, bottom, bar.value(), area.viewport().height()),
    )
    d.shot("custom_from_menu", window)
