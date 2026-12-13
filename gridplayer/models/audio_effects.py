"""What a video's sound is put through: its volume evened out, night mode
(loud parts quieter, quiet ones louder) and an equalizer.

The equalizer is VLC's: ten bands and a preamp, and VLC's presets, the
same values on every driver (vlc_player/audio_effects.py and
mpv_player/audio_effects.py turn them into what each takes). The preamp is
kept in plain dB, 0 for none: VLC's own is 12 dB higher (its presets say
12 for none), which the VLC driver adds.

The bands are kept while the equalizer is off, as an effect's amount is,
for Custom to bring back.

A new video takes the defaults for new videos: the levelling, night mode
and a preset (Video's new_video_effects); the bands are a video's own.
"""

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from gridplayer.utils.qt import translate

# the bands' middles, in Hz: VLC's
EQ_BANDS_HZ = (60, 170, 310, 600, 1000, 3000, 6000, 12000, 14000, 16000)

EQ_BAND_MIN = -20.0
EQ_BAND_MAX = 20.0
# VLC's preamp goes from -20 to 20 dB, its none at 12
EQ_PREAMP_MIN = -20.0
EQ_PREAMP_MAX = 8.0
# VLC's preamp for none
VLC_PREAMP_NONE = 12.0

EQ_OFF = "off"
EQ_CUSTOM = "custom"

# VLC's presets: its preamp, then the ten bands, in dB
_VLC_PRESETS = {
    "flat": (12, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    "classical": (12, 0, 0, 0, 0, 0, 0, -7.2, -7.2, -7.2, -9.6),
    "club": (6, 0, 0, 8, 5.6, 5.6, 5.6, 3.2, 0, 0, 0),
    "dance": (5, 9.6, 7.2, 2.4, 0, 0, -5.6, -7.2, -7.2, 0, 0),
    "full_bass": (5, -8, 9.6, 9.6, 5.6, 1.6, -4, -8, -10.4, -11.2, -11.2),
    "full_bass_treble": (4, 7.2, 5.6, 0, -7.2, -4.8, 1.6, 8, 11.2, 12, 12),
    "full_treble": (3, -9.6, -9.6, -9.6, -4, 2.4, 11.2, 16, 16, 16, 16.8),
    "headphones": (4, 4.8, 11.2, 5.6, -3.2, -2.4, 1.6, 4.8, 9.6, 12.8, 14.4),
    "large_hall": (5, 10.4, 10.4, 5.6, 5.6, 0, -4.8, -4.8, -4.8, 0, 0),
    "live": (7, -4.8, 0, 4, 5.6, 5.6, 5.6, 4, 2.4, 2.4, 2.4),
    "party": (6, 7.2, 7.2, 0, 0, 0, 0, 0, 0, 7.2, 7.2),
    "pop": (6, -1.6, 4.8, 7.2, 8, 5.6, 0, -2.4, -2.4, -1.6, -1.6),
    "reggae": (8, 0, 0, 0, -5.6, 0, 6.4, 6.4, 0, 0, 0),
    "rock": (5, 8, 4.8, -5.6, -8, -3.2, 4, 8.8, 11.2, 11.2, 11.2),
    "ska": (6, -2.4, -4.8, -4, 0, 4, 5.6, 8.8, 9.6, 11.2, 9.6),
    "soft": (5, 4.8, 1.6, 0, -2.4, 0, 4, 8, 9.6, 11.2, 12),
    "soft_rock": (7, 4, 4, 2.4, 0, -4, -5.6, -3.2, 0, 2.4, 8.8),
    "techno": (5, 8, 5.6, 0, -5.6, -4.8, 0, 8, 9.6, 9.6, 8.8),
}

# each preset's preamp in plain dB, and its bands
EQ_PRESETS: dict[str, tuple[float, tuple[float, ...]]] = {
    key: (float(values[0] - VLC_PREAMP_NONE), tuple(float(v) for v in values[1:]))
    for key, values in _VLC_PRESETS.items()
}

FLAT_BANDS = (0.0,) * len(EQ_BANDS_HZ)


class Levelling(Enum):
    """How much the volume is evened out."""

    OFF = "off"
    LIGHT = "light"
    STRONG = "strong"


_Band = Annotated[float, Field(ge=EQ_BAND_MIN, le=EQ_BAND_MAX)]


class AudioEffects(BaseModel):
    """A value, not a record: two sounds changed alike are the same."""

    model_config = ConfigDict(frozen=True)

    levelling: Levelling = Levelling.OFF
    is_night_mode: bool = False

    # a key of EQ_PRESETS, EQ_OFF or EQ_CUSTOM
    eq_preset: str = EQ_OFF
    eq_preamp: Annotated[float, Field(ge=EQ_PREAMP_MIN, le=EQ_PREAMP_MAX)] = 0.0
    eq_bands: Annotated[
        tuple[_Band, ...],
        Field(min_length=len(EQ_BANDS_HZ), max_length=len(EQ_BANDS_HZ)),
    ] = FLAT_BANDS

    @property
    def is_eq_on(self) -> bool:
        return self.eq_preset != EQ_OFF

    @property
    def is_on(self) -> bool:
        """Any of them changing the sound."""

        return self.levelling != Levelling.OFF or self.is_night_mode or self.is_eq_on

    def with_preset(self, preset: str) -> "AudioEffects":
        """A preset's values; Off and Custom keep the bands there are."""

        if preset in EQ_PRESETS:
            preamp, bands = EQ_PRESETS[preset]
            return self.model_copy(
                update={"eq_preset": preset, "eq_preamp": preamp, "eq_bands": bands}
            )

        return self.model_copy(update={"eq_preset": preset})

    def with_band(self, band: int, db: float) -> "AudioEffects":
        """One band moved: the bands are the viewer's own then, and on."""

        bands = list(self.eq_bands)
        bands[band] = _clamp(db, EQ_BAND_MIN, EQ_BAND_MAX)

        return self.model_copy(
            update={"eq_preset": EQ_CUSTOM, "eq_bands": tuple(bands)}
        )

    def with_setting(self, name: str, value) -> "AudioEffects":
        """One of what a default for new videos sets, by its name here: a
        preset with its values."""

        if name == "eq_preset":
            return self.with_preset(value if value in EQ_PRESETS else EQ_OFF)

        return self.model_copy(update={name: value})

    def with_preamp(self, db: float) -> "AudioEffects":
        return self.model_copy(
            update={
                "eq_preset": EQ_CUSTOM,
                "eq_preamp": _clamp(db, EQ_PREAMP_MIN, EQ_PREAMP_MAX),
            }
        )


def _clamp(value: float, low: float, high: float) -> float:
    return round(min(max(value, low), high), 1)


def eq_presets() -> dict[str, str]:
    """The equalizer's choices, by key, as VLC names its presets."""

    return {
        #: the equalizer turned off
        EQ_OFF: translate("Equalizer", "Off"),
        "flat": translate("Equalizer", "Flat"),
        "classical": translate("Equalizer", "Classical"),
        "club": translate("Equalizer", "Club"),
        "dance": translate("Equalizer", "Dance"),
        "full_bass": translate("Equalizer", "Full bass"),
        "full_bass_treble": translate("Equalizer", "Full bass and treble"),
        "full_treble": translate("Equalizer", "Full treble"),
        "headphones": translate("Equalizer", "Headphones"),
        "large_hall": translate("Equalizer", "Large hall"),
        "live": translate("Equalizer", "Live"),
        "party": translate("Equalizer", "Party"),
        "pop": translate("Equalizer", "Pop"),
        "reggae": translate("Equalizer", "Reggae"),
        "rock": translate("Equalizer", "Rock"),
        "ska": translate("Equalizer", "Ska"),
        "soft": translate("Equalizer", "Soft"),
        "soft_rock": translate("Equalizer", "Soft rock"),
        "techno": translate("Equalizer", "Techno"),
        #: the equalizer's bands as the viewer set them, no preset's
        EQ_CUSTOM: translate("Equalizer", "Custom"),
    }


def band_names() -> tuple[str, ...]:
    """Each band's middle, as shown under its slider."""

    return tuple(f"{hz // 1000}K" if hz >= 1000 else str(hz) for hz in EQ_BANDS_HZ)
