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
from tests.real_app.support.parameters_window import (
    choose,
    equalizer_slider,
    open_parameters,
)
from tests.real_app.support.players import is_mpv_driver, mpv_of, mpv_player, vlc_player

SETTINGS = {
    "video_defaults/cell_view_mode": "fit",
    "video_defaults/muted": False,
}


def _told(block) -> dict:
    """What the player has: VLC's chain and bands, or mpv's chain."""

    if is_mpv_driver():
        if mpv_player(block) is None:
            return {}
        filters = mpv_of(block)._get_property("af") or []
        return {"af": " ".join(str(f) for f in filters)}

    media_player = vlc_player(block)._media_player
    return {
        "audio-filter": core_vars.get_string(media_player, "audio-filter"),
        "equalizer-bands": core_vars.get_string(media_player, "equalizer-bands"),
    }


def _missing() -> frozenset[str]:
    """The effects this player can't do."""

    if not is_mpv_driver():
        return frozenset()
    return unavailable_effects(abilities.known())


def scenario(d):
    d.open(d.media.feature)
    d.wait_until(lambda: d.cells and d.cells[0].is_playable, "the video is open")
    (block,) = d.cells
    d.wait_until(lambda: len(block.audio.tracks) == 2, "its sound")

    if not is_mpv_driver():
        d.check(
            "VLC's three filters in from the start",
            _told(block)["audio-filter"] == CHAIN,
            _told(block),
        )

    window = open_parameters(d, block, "audio_effects")

    d.part(_chosen_in_the_window, window, block)
    d.part(_a_band_moved, window, block)
    d.part(_kept_on_a_reload, block)
    d.part(_reset, window, block)
    d.part(_from_the_menu, block)
    d.part(_custom_opens_the_window_on_its_bands, window, block)


def _chosen_in_the_window(d, window, block):
    is_mpv = is_mpv_driver()
    missing = _missing()
    page = window.audio_page

    d.check(
        "greyed out where the player can't",
        (page.levelling_box.isEnabled(), page.night_box.isEnabled())
        == ("levelling" not in missing, "is_night_mode" not in missing),
        missing,
    )
    if "levelling" not in missing:
        choose(d, page.levelling_box, Levelling.STRONG)
    if "is_night_mode" not in missing:
        choose(d, page.night_box, True)
    choose(d, page.eq_box, "rock")

    def chosen():
        effects = block.video_params.audio_effects
        return effects.levelling, effects.is_night_mode, effects.eq_preset

    offered = (
        Levelling.OFF if "levelling" in missing else Levelling.STRONG,
        "is_night_mode" not in missing,
        "rock",
    )
    d.check_soon("the video has them", lambda: chosen() == offered, chosen)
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


def _a_band_moved(d, window, block):
    """Needs Rock chosen."""

    is_mpv = is_mpv_driver()
    page = window.audio_page

    started = block.time
    slider = equalizer_slider(page, "eq_band_0")
    for steps in range(80, -1, -10):
        slider.setValue(steps)
        d.pump(0.05)
    d.check_soon(
        "the band moved, custom",
        lambda: (
            block.video_params.audio_effects.eq_bands[0] == 0.0
            and page.eq_box.currentText() == "Custom"
        ),
        lambda: block.video_params.audio_effects,
    )
    if not is_mpv:
        d.wait_until(
            lambda: (_told(block)["equalizer-bands"] or "").startswith("0.0 4.8"),
            "VLC's first band at 0",
        )
    d.wait_until(lambda: block.time > started + 500, "it plays on")
    d.shot("effects", window)

    window.undo_button.click()
    d.check_soon(
        "the slider's moves one change",
        lambda: block.video_params.audio_effects.eq_preset == "rock",
        lambda: block.video_params.audio_effects,
    )


def _kept_on_a_reload(d, block):
    """Needs Rock chosen."""

    is_mpv = is_mpv_driver()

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


def _reset(d, window, block):
    is_mpv = is_mpv_driver()

    reset = window.card_resets["audio_effects"]
    d.wait_until(reset.isEnabled, "the card's reset")
    reset.click()
    d.check_soon(
        "none again",
        lambda: block.video_params.audio_effects == AudioEffects(),
        lambda: block.video_params.audio_effects,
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


def _from_the_menu(d, block):
    """Set from the menu, ticked there."""

    is_mpv = is_mpv_driver()
    missing = _missing()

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


def _custom_opens_the_window_on_its_bands(d, window, block):
    """Its own bands: the menu's Custom ticked, which opens the window on them."""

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
