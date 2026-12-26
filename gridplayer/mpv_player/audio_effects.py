"""A video's sound effects on mpv: FFmpeg's audio filters, after the
channel mode's.

- Even out volume: dynaudnorm, which brings each part of the sound to the
  same loudness, over a window of seconds; Strong over a shorter one, with
  more gain allowed.
- Night mode: acompressor over -30 dB, quiet parts brought up after, as
  VLC's compressor does it.
- The equalizer: firequalizer, drawing the curve through the ten bands'
  values (VLC's bands overlap at 12 to 16 kHz, where a band each would add
  up), and volume for the preamp. superequalizer is not used: it puts the
  sound 85 ms behind the picture, unseen by mpv's sync.

Each in an entry of its own, labelled: moving the equalizer's bands or its
preamp changes them where they are (af-command), which a slider does many
times a second; the rest sets the chain anew, which mpv does without a
gap, but for a moment's silence (80 ms) where the levelling changes. A libmpv without one of them (the Mac package's has no dynaudnorm
nor acompressor) leaves that one out: the window greys it out.
"""

from gridplayer.models.audio_effects import (
    EQ_BANDS_HZ,
    AudioEffects,
    Levelling,
)
from gridplayer.mpv_player.abilities import Abilities

# towards -20 dB RMS, about where VLC's ends up: up to 12 dB louder, slowly;
# up to 20 dB, over a few seconds
_LEVELLING = {
    Levelling.LIGHT: "dynaudnorm=f=500:g=31:r=0.1:m=4",
    Levelling.STRONG: "dynaudnorm=f=150:g=15:r=0.1:m=10",
}
_NIGHT = "acompressor=threshold=-30dB:ratio=6:knee=6:attack=20:release=250:makeup=4"

# the labels, and the filters' names in the graphs they make
PREAMP_LABEL = "gp-preamp"
EQ_LABEL = "gp-eq"
_PREAMP_TARGET = "Parsed_volume_0"
_EQ_TARGET = "Parsed_firequalizer_0"

# what each effect takes
NEEDED_FILTERS = {
    "levelling": ("dynaudnorm",),
    "is_night_mode": ("acompressor",),
    "eq_preset": ("firequalizer", "volume"),
}


def unavailable_effects(abilities: Abilities | None) -> frozenset[str]:
    """The effects, by their names in AudioEffects, this libmpv can't do
    (its Abilities). None of them while that's not known."""

    if abilities is None:
        return frozenset()

    return frozenset(
        name
        for name, needed in NEEDED_FILTERS.items()
        if not abilities.has_filters(needed)
    )


def _gain_entry(effects: AudioEffects) -> str:
    return ";".join(
        f"entry({hz},{band:.1f})"
        for hz, band in zip(EQ_BANDS_HZ, effects.eq_bands, strict=True)
    )


def _preamp(effects: AudioEffects) -> str:
    return f"{effects.eq_preamp:.1f}dB"


def effect_filters(effects: AudioEffects, abilities: Abilities | None) -> list[str]:
    """The chain's entries, in VLC's order: equalizer, levelling, night;
    those this libmpv (its Abilities, None if not known) can do."""

    missing = unavailable_effects(abilities)
    chain = []

    if effects.is_eq_on and "eq_preset" not in missing:
        gains = f"gain_entry='{_gain_entry(effects)}':scale=loglog"
        chain += [
            f"@{PREAMP_LABEL}:lavfi=[volume=volume={_preamp(effects)}]",
            f"@{EQ_LABEL}:lavfi=[firequalizer={gains}]",
        ]

    if effects.levelling in _LEVELLING and "levelling" not in missing:
        chain.append(f"lavfi=[{_LEVELLING[effects.levelling]}]")

    if effects.is_night_mode and "is_night_mode" not in missing:
        chain.append(f"lavfi=[{_NIGHT}]")

    return chain


def eq_commands(was: AudioEffects, now: AudioEffects) -> list[tuple] | None:
    """The af-commands that take the equalizer from one to the other where
    nothing but its bands and preamp changed, the equalizer on in both;
    None where the chain has to be set anew."""

    if not (was.is_eq_on and now.is_eq_on):
        return None

    unchanged = ("levelling", "is_night_mode")
    if any(getattr(was, name) != getattr(now, name) for name in unchanged):
        return None

    commands = []
    if now.eq_preamp != was.eq_preamp:
        commands.append(
            ("af-command", PREAMP_LABEL, "volume", _preamp(now), _PREAMP_TARGET)
        )
    if now.eq_bands != was.eq_bands:
        commands.append(
            ("af-command", EQ_LABEL, "gain_entry", _gain_entry(now), _EQ_TARGET)
        )

    return commands
