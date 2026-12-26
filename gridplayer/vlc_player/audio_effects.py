"""A video's sound effects on VLC: three of VLC's audio filters, always in
its chain, set to do nothing where they are off.

Putting a filter in the chain or taking one out starts the sound output
over: about a second of silence on PulseAudio. A filter's settings change
as it plays, without a gap. So every player gets the three as it starts,
and only their settings change after: the equalizer flat, the volume
normalizer's level out of reach, the compressor at 1:1 with no gain.

The chain and the settings are variables of the media player and of its
sound output, which VLC 3 makes with the player, copying the player's then:
the output's chain is what it plays with, and the filters watch the
output's settings.

- Even out volume: the normalizer brings what is louder than its level
  down to it, and the compressor's gain brings it all up again, quiet
  parts with it; the compressor, near the top, keeps the peaks from
  clipping. The normalizer measures a block of sound at a time, as the
  file comes, so its level is a few dB apart from one file to another.
- Night mode: the compressor over -30 dB, quiet parts brought up after.
- The equalizer: VLC's own, its bands and preamp (12 dB its none).

What an option typed by hand in Settings names is left to it.
"""

from typing import TYPE_CHECKING

from gridplayer.models.audio_effects import (
    FLAT_BANDS,
    VLC_PREAMP_NONE,
    AudioEffects,
    Levelling,
)
from gridplayer.vlc_player import core_vars

if TYPE_CHECKING:
    from gridplayer.vlc_player.libvlc import vlc


CHAIN = "equalizer:normvol:compressor"

# the normalizer's level: what is louder is brought down to it. Past what
# any sound reaches: nothing
_LEVEL_NONE = 50.0
_LEVELS = {Levelling.LIGHT: 2.5, Levelling.STRONG: 1.25}
# and the gain after it
_LEVEL_GAINS = {Levelling.LIGHT: 6.0, Levelling.STRONG: 12.0}

# the compressor's settings: threshold, ratio, knee, attack, release,
# RMS (0) or peak (1), gain
_COMPRESSOR_NONE = (0.0, 1.0, 1.0, 25.0, 100.0, 0.2, 0.0)
_NIGHT = (-30.0, 6.0, 6.0, 20.0, 250.0, 0.2, 12.0)
_COMPRESSOR_NAMES = (
    "compressor-threshold",
    "compressor-ratio",
    "compressor-knee",
    "compressor-attack",
    "compressor-release",
    "compressor-rms-peak",
    "compressor-makeup-gain",
)


def _compressor(effects: AudioEffects) -> tuple:
    if effects.is_night_mode:
        return _NIGHT

    gain = _LEVEL_GAINS.get(effects.levelling)
    if gain is None:
        return _COMPRESSOR_NONE

    # holding the peaks a dB under the top once the gain is on
    return (-gain - 1.0, 20.0, 1.0, 1.5, 50.0, 1.0, gain)


def vlc_values(effects: AudioEffects) -> dict[str, float | str]:
    """Each filter setting, by VLC's name for it."""

    is_eq_on = effects.is_eq_on
    bands = effects.eq_bands if is_eq_on else FLAT_BANDS
    preamp = effects.eq_preamp if is_eq_on else 0.0

    values: dict[str, float | str] = {
        "equalizer-preamp": VLC_PREAMP_NONE + preamp,
        "equalizer-bands": " ".join(f"{band:.1f}" for band in bands),
        "norm-max-level": _LEVELS.get(effects.levelling, _LEVEL_NONE),
    }
    values.update(zip(_COMPRESSOR_NAMES, _compressor(effects), strict=True))

    return values


class VlcAudioEffects:
    """What one player was told."""

    def __init__(self, typed: frozenset[str] = frozenset()) -> None:
        # the variables options typed by hand name
        self._typed = typed
        self._player: vlc.MediaPlayer | None = None
        self._told: dict[str, float | str] = {}

    def start(self, media_player: "vlc.MediaPlayer", effects: AudioEffects) -> None:
        """A new player, before it plays: the chain, and the settings."""

        self._player = media_player
        self._told = {}

        # once a player: setting it on the output starts the sound over
        is_chained = core_vars.get_string(media_player, "audio-filter") == CHAIN
        if "audio-filter" not in self._typed and not is_chained:
            core_vars.set_own(media_player, "audio-filter", CHAIN)
            core_vars.set_on_outputs(media_player, "audio-filter", CHAIN)

        self.apply(media_player, effects)

    def apply(
        self, media_player: "vlc.MediaPlayer | None", effects: AudioEffects
    ) -> None:
        """What changed, to the player and its sound output, open or not."""

        if media_player is None:
            return

        if media_player is not self._player:
            self.start(media_player, effects)
            return

        for name, value in vlc_values(effects).items():
            if name in self._typed or self._told.get(name) == value:
                continue

            if isinstance(value, str):
                is_set = core_vars.set_own(media_player, name, value)
            else:
                is_set = core_vars.set_float(media_player, name, value)

            if is_set:
                self._told[name] = value
                core_vars.set_on_outputs(media_player, name, value)
