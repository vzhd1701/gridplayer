"""The Video Parameters window's Audio tab, for VideoParametersManager: what
it shows of the videos picked, and what its controls do to them.

The volume, the delay, the mode, the device and the effects are the
window's to undo and copy (SoundState), as the picture is; the Sound card's
reset puts back all but the device and the effects, a new video's sound
wherever it plays; the Effects card's, the effects. The track, the
languages and the files are as the menu sets them, the file's: not undone,
copied or reset; so is mute, which is turned on and off, not undone.
"""

import time
from pathlib import Path
from typing import Any, NamedTuple

from gridplayer.dialogs.video_parameters_audio import AudioPicked
from gridplayer.dialogs.video_parameters_equalizer import PREAMP, band_of
from gridplayer.models.audio_device import AudioDevice, resolve_device_id
from gridplayer.models.audio_effects import AudioEffects
from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioDisabled,
    AudioPreferred,
)
from gridplayer.models.media import DISABLED_TRACK, NO_TRACK
from gridplayer.models.track_language import language_name
from gridplayer.models.video import new_video_effects
from gridplayer.mpv_player import abilities
from gridplayer.mpv_player.audio_effects import unavailable_effects
from gridplayer.params.static import VOLUME_PERCENT, AudioChannelMode
from gridplayer.player.managers.active_block import (
    audio_track_title,
    device_title,
    external_track_title,
    missing_device_title,
    preferred_audio_title,
    system_device_title,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.players.media_libs import MediaLib
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block import VideoBlock

# the track list's choices: the video's own, the preference, none, and a
# ("track", id), ("language", tag) or ("file", path) of its own
DEFAULT_TRACK = ("default",)
PREFERRED_TRACK = ("preferred",)
OFF_TRACK = ("off",)

# the device list's choices: the system's, a device's id, or one picked
# but not plugged in, ("missing", id)
SYSTEM_DEVICE = ""

# the audio files beside a video, looked for again this long after, while
# the Audio tab is shown
FILES_KEPT_S = 2.0


# a device another video has that this one's list hasn't
NOT_LISTED = object()


class SoundState(NamedTuple):
    """What of a video's sound the window undoes and copies."""

    volume: float
    # in percent: one of VOLUME_MAXIMUMS
    volume_max: int
    audio_delay_ms: int
    audio_channel_mode: AudioChannelMode
    # an AudioDevice, None for the system's
    audio_device: AudioDevice | None = None
    audio_effects: AudioEffects = AudioEffects()


def sound_of(block: VideoBlock) -> SoundState:
    params = block.video_params
    return SoundState(
        params.volume,
        params.volume_max,
        params.audio_delay_ms,
        params.audio_channel_mode,
        params.audio_device,
        params.audio_effects,
    )


def new_video_sound() -> SoundState:
    """As a new video's sound is: the defaults for new videos, the system's
    device (the card's reset keeps a video's own, see reset_sound)."""

    settings = PlaylistSettings()

    return SoundState(
        volume=settings.get("video_defaults/volume"),
        volume_max=settings.get("video_defaults/volume_max"),
        audio_delay_ms=0,
        audio_channel_mode=settings.get("video_defaults/audio_mode"),
    )


def put_sound(block: VideoBlock, sound: SoundState) -> None:
    """What of it differs, set as the menu sets it; for a video with no
    sound, nothing. A video loading again (an undo just after System
    Default reloaded it) keeps it for its load to set, as the picture is
    kept."""

    now = sound_of(block)
    audio = block.audio

    if not block.is_video_initialized:
        params = block.video_params
        params.volume = sound.volume
        params.volume_max = sound.volume_max
        params.audio_delay_ms = sound.audio_delay_ms
        params.audio_channel_mode = sound.audio_channel_mode
        audio.set_effects(sound.audio_effects)
        if sound.audio_device != now.audio_device:
            audio.set_device(sound.audio_device)
        return

    if not has_sound(block):
        return

    # both told the player at once
    if sound.volume != now.volume:
        block.video_params.volume_max = sound.volume_max
        audio.set_volume(sound.volume)
    elif sound.volume_max != now.volume_max:
        audio.set_volume_max(sound.volume_max)
    if sound.audio_delay_ms != now.audio_delay_ms:
        audio.set_delay(sound.audio_delay_ms, is_silent=True)
    if sound.audio_channel_mode != now.audio_channel_mode:
        audio.set_channel_mode(sound.audio_channel_mode)
    if sound.audio_device != now.audio_device:
        audio.set_device(sound.audio_device)
    audio.set_effects(sound.audio_effects)


def reset_sound(sound: SoundState, new: SoundState) -> SoundState:
    """A new video's sound, as new_video_sound gives it, where this one
    plays: the Sound card's reset leaves the device and the effects be."""

    return new._replace(
        audio_device=sound.audio_device, audio_effects=sound.audio_effects
    )


def is_effect_name(name: str) -> bool:
    """One of the Effects card's, as the tab says it is set."""

    return name in _EFFECT_NAMES or band_of(name) is not None


_EFFECT_NAMES = frozenset(
    {"levelling", "is_night_mode", "eq_preset", PREAMP, "eq_reset"}
)


def effects_with(effects: AudioEffects, name: str, value: Any) -> AudioEffects:
    """The effects, one thing of the Effects card set."""

    if name == "eq_preset":
        return effects.with_preset(value)
    if name == PREAMP:
        return effects.with_preamp(value)
    if (band := band_of(name)) is not None:
        return effects.with_band(band, value)
    if name == "eq_reset":
        # a new video's
        new = new_video_effects()
        return effects.model_copy(
            update={
                "eq_preset": new.eq_preset,
                "eq_preamp": new.eq_preamp,
                "eq_bands": new.eq_bands,
            }
        )

    return effects.model_copy(update={name: value})


def device_here(block: VideoBlock, device: AudioDevice | None) -> object:
    """Another video's device as this one's list has it: None for the
    system's, NOT_LISTED where it hasn't (a VLC video's ids aren't an MPV
    one's)."""

    if device is None:
        return None

    found = resolve_device_id(device, block.audio.devices)
    listed = (d for d in block.audio.devices if d.id == found)
    return next(listed, NOT_LISTED) if found else NOT_LISTED


def set_sound_of(block: VideoBlock, name: str, value: Any) -> None:
    """One of SoundState's set, the volume as a percent; or one thing of
    the Effects card."""

    if is_effect_name(name):
        effects = effects_with(block.video_params.audio_effects, name, value)
        put_sound(block, sound_of(block)._replace(audio_effects=effects))
        return

    if name == "volume":
        value = value / VOLUME_PERCENT

    put_sound(block, sound_of(block)._replace(**{name: value}))


def has_sound(block: VideoBlock) -> bool:
    return block.is_video_initialized and bool(block.audio.tracks)


def sounding(blocks: list[VideoBlock]) -> list[VideoBlock]:
    """Those with sound to change."""

    return [block for block in blocks if has_sound(block)]


class OfferedFiles:
    """The files a video can be played with, as its track list offers them:
    looked for beside it once in a while, not each time the window is told
    the values; while its tab is hidden, not again (is_looking False). One
    video's: only one picked has a track list of its files."""

    def __init__(self) -> None:
        # the video's id and what is looked for by, when, and the files
        self._kept: tuple[tuple[object, ...], float, list[Path]] | None = None

    def _key(self, block: VideoBlock) -> tuple[object, ...]:
        """What the files are looked for by, the video's id first."""

        raise NotImplementedError

    def _files(self, block: VideoBlock) -> list[Path]:
        raise NotImplementedError

    def offered(self, block: VideoBlock, is_looking: bool = True) -> list[Path]:
        key = self._key(block)

        now = time.monotonic()
        is_kept = self._kept is not None and self._kept[0] == key
        if not is_looking:
            return self._kept[2] if is_kept else []
        if is_kept and now - self._kept[1] < FILES_KEPT_S:
            return self._kept[2]

        files = self._files(block) if block.is_local_file else []
        self._kept = key, now, files
        return files


class AudioFiles(OfferedFiles):
    """The audio files beside a video, and those added to it."""

    def _key(self, block: VideoBlock) -> tuple[object, ...]:
        params = block.video_params
        return (
            block.video_id,
            params.uri,
            params.is_external_audio_autodiscover,
            tuple(params.external_audio),
            block.audio.attached_file,
        )

    def _files(self, block: VideoBlock) -> list[Path]:
        return block.audio.offered_files


def audio_picked(
    blocks: list[VideoBlock],
    numbers: dict[str, int],
    names: dict[str, str],
    files: AudioFiles,
    is_shown: bool = True,
) -> AudioPicked:
    """What the Audio tab shows of these, the videos picked: only of those
    loaded, as the menu; its files looked for again only while it is
    shown."""

    loaded = [block for block in blocks if block.is_video_initialized]
    with_sound = sounding(loaded)
    local = [block for block in loaded if block.is_local_file]
    is_one = len(blocks) == 1 and bool(loaded)

    def video(block: VideoBlock) -> tuple[object, int, str]:
        return block.video_id, numbers[block.video_id], names[block.video_id]

    new = new_video_sound()
    picked = AudioPicked(
        videos=[video(block) for block in blocks],
        loaded_videos=[video(block) for block in loaded],
        languages=[block.video_params.audio_languages for block in loaded],
        detect=[block.video_params.is_external_audio_autodiscover for block in local],
        can_add_file=is_one and bool(local),
        can_remove_files=any(block.video_params.external_audio for block in local),
        sound_videos=[video(block) for block in with_sound],
        # as it plays: one held to its maximum shown there
        volume=[
            round(block.video_params.played_volume * VOLUME_PERCENT)
            for block in with_sound
        ],
        volume_max=[block.video_params.volume_max for block in with_sound],
        muted=[block.video_params.is_muted for block in with_sound],
        delay=[block.video_params.audio_delay_ms for block in with_sound],
        mode=[block.video_params.audio_channel_mode for block in with_sound],
        effects=[block.video_params.audio_effects for block in with_sound],
        unavailable_effects=_unavailable_effects(with_sound),
        default_volume=round(new.volume * VOLUME_PERCENT),
        default_volume_max=new.volume_max,
        default_effects=new_video_effects(),
    )

    if is_one:
        block = blocks[0]
        picked.tracks = _track_choices(block, files.offered(block, is_shown))
        picked.track = _track_taken(block)

    picked.devices, picked.device = _devices(with_sound)

    return picked


def _unavailable_effects(blocks: list[VideoBlock]) -> frozenset[str]:
    """The effects some of these videos' players can't do: a libmpv without
    a filter for it. VLC can all."""

    if not any(block.video_driver.media_lib == MediaLib.MPV for block in blocks):
        return frozenset()

    return unavailable_effects(abilities.known())


def _track_choices(block: VideoBlock, offered: list[Path]) -> list[tuple[object, str]]:
    """As the menu lists them: the video's own, the preference, none, its
    tracks or languages, a file's tracks, and the files to play it with."""

    audio = block.audio
    tracks = audio.tracks

    choices: list[tuple[object, str]] = []

    if tracks:
        choices += [
            (DEFAULT_TRACK, translate("Audio Track", "Default")),
            (PREFERRED_TRACK, preferred_audio_title(block)),
            (OFF_TRACK, translate("Audio Track", "Disable Audio")),
        ]

        languages = block.stream.audio_language_options
        if len(languages) > 1:
            choices += [
                (("language", language), language_name(language) or language)
                for language in languages
            ]
        else:
            from_file = set(audio.external_track_ids)
            choices += [
                (("track", track_id), audio_track_title(track))
                for track_id, track in tracks.items()
                if track_id not in from_file
            ]

    attached = audio.attached_file
    from_file = [i for i in audio.external_track_ids if i in tracks]
    if attached is not None and from_file:
        numbers = range(1, len(from_file) + 1) if len(from_file) > 1 else [None]
        choices += [
            (
                ("track", track_id),
                external_track_title(attached, tracks[track_id], number),
            )
            for track_id, number in zip(from_file, numbers, strict=True)
        ]
    elif attached is not None:
        offered = [attached, *offered]

    choices += [(("file", str(path)), path.name) for path in offered]

    return choices


def _track_taken(block: VideoBlock) -> tuple[object, ...] | None:
    """The choice the list shows: the video's own, the preference or none,
    as picked; else the track or language heard."""

    selection = block.video_params.audio_selection

    if isinstance(selection, AudioDefault):
        return DEFAULT_TRACK
    if isinstance(selection, AudioPreferred):
        return PREFERRED_TRACK
    if isinstance(selection, AudioDisabled):
        return OFF_TRACK

    if not block.is_video_initialized:
        return None

    if len(block.stream.audio_language_options) > 1:
        return "language", block.stream.audio_language_playing

    playing = block.audio.track_playing
    return None if playing in NO_TRACK else ("track", playing)


def _devices(
    blocks: list[VideoBlock],
) -> tuple[list[tuple[object, str]], list[object]]:
    """The ways out of the machine, as the menu lists them, those all of
    these have; and the one each of them takes."""

    choices: dict[object, str] = {SYSTEM_DEVICE: system_device_title()}
    taken: list[object] = []

    # only those every one of them has: a VLC video's ids aren't an MPV one's
    lists = [block.audio.devices for block in blocks]
    if lists:
        shared = set.intersection(*({d.id for d in devices} for devices in lists))
        for device in lists[0]:
            if device.id in shared:
                choices[device.id] = device_title(device)

    for block, devices in zip(blocks, lists, strict=True):
        chosen = block.video_params.audio_device
        if chosen is None:
            taken.append(SYSTEM_DEVICE)
            continue

        found = resolve_device_id(chosen, devices)
        if found:
            taken.append(found)
            continue

        key = ("missing", chosen.id)
        choices.setdefault(key, missing_device_title(chosen))
        taken.append(key)

    if len(choices) == 1:
        # none listed yet: nothing to pick from
        return [], taken

    return list(choices.items()), taken


def set_track(block: VideoBlock, key: tuple[Any, ...]) -> None:
    """A choice of the track list, as the menu's."""

    audio = block.audio

    if key == DEFAULT_TRACK:
        audio.apply_default()
    elif key == PREFERRED_TRACK:
        audio.apply_preference()
    elif key == OFF_TRACK:
        audio.set_track(DISABLED_TRACK)
    elif key[0] == "track":
        audio.set_track(key[1])
    elif key[0] == "language":
        block.stream.set_audio_language(key[1])
    elif key[0] == "file":
        audio.play_external(key[1])


def set_device(block: VideoBlock, key: object) -> None:
    """A choice of the device list, for a video whose list has it."""

    if key == SYSTEM_DEVICE:
        block.audio.set_device(None)
        return

    if not isinstance(key, str):
        # one not plugged in: it stays picked as it is
        return

    for device in block.audio.devices:
        if device.id == key:
            block.audio.set_device(device)
            return
