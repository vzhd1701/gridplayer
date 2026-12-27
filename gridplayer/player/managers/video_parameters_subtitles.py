"""The Video Parameters window's Subtitles tab, for VideoParametersManager:
what it shows of the videos picked, and what its controls do to them.

The delay and the style are the window's to undo and copy (SubtitleState),
as the sound's; the delay's row's reset puts it back to 0, the style's
resets back to a new video's (New Videos'). The track, the languages, the
files and their encoding are as the menu sets them, the file's: not undone,
copied or reset.
"""

from pathlib import Path
from typing import Any, NamedTuple

from gridplayer.dialogs.video_parameters_subtitles import SubtitlesPicked
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitlePreferred,
    SubtitleSite,
)
from gridplayer.models.subtitle_style import (
    EFFECT_NAMES,
    LOOK_NAMES,
    STYLE_FIELDS,
    SubtitleStyle,
    style_fields,
    style_of,
)
from gridplayer.params.static import SubtitleOutline
from gridplayer.player.managers.active_block import (
    attached_subtitle_tracks,
    preferred_subtitle_title,
    site_subtitle_rows,
    site_subtitle_title,
    subtitle_track_title,
)
from gridplayer.player.managers.video_parameters_audio import (
    DEFAULT_TRACK,
    OFF_TRACK,
    PREFERRED_TRACK,
    OfferedFiles,
)
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.utils.qt import translate
from gridplayer.widgets.video_block import VideoBlock

# the track list's choices: as the Audio tab's, none, the file's own, the
# preference, and a ("track", id), ("site", language, kind) or ("file",
# path) of its own. Those meaning the same for each of several videos
SHARED_TRACKS = (OFF_TRACK, DEFAULT_TRACK, PREFERRED_TRACK)


class SubtitleState(NamedTuple):
    """What of a video's subtitles the window undoes and copies: the delay,
    and the style as the video's fields (models/subtitle_style.py)."""

    subtitle_delay_ms: int
    subtitle_size: int
    subtitle_margin: int
    subtitle_color: str
    subtitle_font: str
    subtitle_bold: bool
    subtitle_outline: SubtitleOutline
    subtitle_outline_color: str
    subtitle_shadow: bool
    subtitle_shadow_color: str
    subtitle_background: bool
    subtitle_background_color: str


# the Look card's and the Effects card's, in SubtitleState
LOOK_FIELDS = tuple(STYLE_FIELDS[name] for name in LOOK_NAMES)
SUBTITLE_EFFECT_FIELDS = tuple(STYLE_FIELDS[name] for name in EFFECT_NAMES)


def subtitles_of(block: VideoBlock) -> SubtitleState:
    params = block.video_params
    return SubtitleState(params.subtitle_delay_ms, **style_fields(style_of(params)))


def put_subtitles(block: VideoBlock, state: SubtitleState) -> None:
    """What of it differs, set as the menu sets it; for a video showing no
    subtitles, nothing. A video loading again keeps it for its load to set,
    as the sound is kept."""

    style = style_of(state)

    if not block.is_video_initialized:
        block.video_params.subtitle_delay_ms = state.subtitle_delay_ms
        block.subtitles.set_style(style)
        return

    if not has_subtitles(block):
        return

    if state.subtitle_delay_ms != block.video_params.subtitle_delay_ms:
        block.subtitles.set_delay(state.subtitle_delay_ms, is_silent=True)

    block.subtitles.set_style(style)


def new_video_style() -> SubtitleStyle:
    """A new video's style, as New Videos has it: what a reset goes back to."""

    session = PlaylistSettings()
    return SubtitleStyle(
        **{
            name: session.get(f"video_defaults/{field}")
            for name, field in STYLE_FIELDS.items()
        }
    )


def set_subtitles_of(block: VideoBlock, changes: dict[str, Any]) -> None:
    """Of SubtitleState's, these set."""

    put_subtitles(block, subtitles_of(block)._replace(**changes))


def changed_style(styles: list[SubtitleStyle], new: SubtitleStyle) -> frozenset[str]:
    """The names of what some of these styles have other than new."""

    return frozenset(
        name
        for name in SubtitleStyle.model_fields
        if any(getattr(style, name) != getattr(new, name) for style in styles)
    )


def has_subtitles(block: VideoBlock) -> bool:
    """Whether it has subtitles to move: as the menu's delay asks."""

    return block.is_video_initialized and block.subtitles.has_any


def subtitled(blocks: list[VideoBlock]) -> list[VideoBlock]:
    """Those with subtitles to change."""

    return [block for block in blocks if has_subtitles(block)]


def takes_encoding(block: VideoBlock) -> bool:
    """Whether its subtitles have text files to read as an encoding: some,
    not only the site's, which are UTF-8. As the menu offers it."""

    subtitles = block.subtitles
    return has_subtitles(block) and not subtitles.is_site_only


class SubtitleFiles(OfferedFiles):
    """The subtitle files beside a video, and those added to it."""

    def _key(self, block: VideoBlock) -> tuple[object, ...]:
        params = block.video_params
        return (
            block.video_id,
            params.uri,
            params.is_external_subtitle_autodiscover,
            tuple(params.external_subtitles),
            tuple(block.subtitles.attached_files),
        )

    def _files(self, block: VideoBlock) -> list[Path]:
        return block.subtitles.offered_files


def subtitles_picked(
    blocks: list[VideoBlock],
    numbers: dict[str, int],
    names: dict[str, str],
    files: SubtitleFiles,
    new_style: SubtitleStyle,
    is_shown: bool = True,
) -> SubtitlesPicked:
    """What the Subtitles tab shows of these, the videos picked: only of
    those loaded, as the menu; its files looked for again only while it is
    shown."""

    loaded = [block for block in blocks if block.is_video_initialized]
    with_subtitles = subtitled(loaded)
    local = [block for block in loaded if block.is_local_file]
    is_one = len(blocks) == 1 and bool(loaded)

    def video(block: VideoBlock) -> tuple[object, int, str]:
        return block.video_id, numbers[block.video_id], names[block.video_id]

    picked = SubtitlesPicked(
        videos=[video(block) for block in blocks],
        loaded_videos=[video(block) for block in loaded],
        languages=[block.video_params.subtitle_languages for block in loaded],
        detect=[
            block.video_params.is_external_subtitle_autodiscover for block in local
        ],
        can_add_file=is_one and bool(local),
        can_remove_files=any(block.video_params.external_subtitles for block in local),
        encodings=[
            block.video_params.subtitle_encoding
            for block in loaded
            if takes_encoding(block)
        ],
        delay_videos=[video(block) for block in with_subtitles],
        delay=[block.video_params.subtitle_delay_ms for block in with_subtitles],
    )
    picked.new_style = new_style
    picked.styles = [style_of(block.video_params) for block in with_subtitles]
    picked.changed = changed_style(picked.styles, new_style)

    if is_one:
        block = blocks[0]
        picked.tracks = _track_choices(block, files.offered(block, is_shown))
        picked.track = [_track_taken(block)]
        picked.can_translate = block.subtitles.can_translate
        picked.translation_name = _translation_name(block)
    elif loaded:
        picked.tracks = _shared_choices(loaded)
        picked.track = [_shared_taken(block) for block in loaded]

    return picked


def _translation_name(block: VideoBlock) -> str | None:
    """The name of the language the site's subtitles are translated into,
    as its dialog lists it, if they are picked."""

    subtitles = block.subtitles
    picked = subtitles.picked_translation
    if picked is None:
        return None
    return dict(subtitles.translation_choices).get(picked)


def _track_choices(block: VideoBlock, offered: list[Path]) -> list[tuple[object, str]]:
    """As the menu lists them: none, the file's own where it marks one, the
    preference, its tracks, the site's, the files' tracks, and the files to
    show it with."""

    subtitles = block.subtitles

    choices: list[tuple[object, str]] = [
        (OFF_TRACK, translate("Subtitle Track", "Off"))
    ]

    if subtitles.default_track_id is not None:
        choices.append((DEFAULT_TRACK, translate("Subtitle Track", "Default")))

    choices.append((PREFERRED_TRACK, preferred_subtitle_title(block)))

    from_file = set(subtitles.external_track_ids)
    choices += [
        (("track", track_id), subtitle_track_title(track))
        for track_id, track in subtitles.tracks.items()
        if track_id not in from_file
    ]

    choices += [
        (("site", offer.language, offer.kind), site_subtitle_title(offer))
        for offer in site_subtitle_rows(subtitles)
    ]

    if block.is_local_file:
        choices += [
            (("track", track_id), title)
            for track_id, title in attached_subtitle_tracks(block)
        ]
        # those it can't read left out: the menu greys them out
        choices += [
            (("file", str(path)), subtitles.file_name(path))
            for path in offered
            if subtitles.is_readable(path)
        ]

    return choices


def _track_taken(block: VideoBlock) -> tuple[object, ...] | None:
    """The choice the list shows: none, the file's own or the preference,
    as picked; one of the site's as picked; else the track showing."""

    selection = block.video_params.subtitle_selection

    if isinstance(selection, SubtitleDisabled):
        return OFF_TRACK
    if isinstance(selection, SubtitleDefault):
        # the file marks none: it shows none, as Off
        if block.subtitles.default_track_id is None:
            return OFF_TRACK
        return DEFAULT_TRACK
    if isinstance(selection, SubtitlePreferred):
        return PREFERRED_TRACK
    if isinstance(selection, SubtitleSite):
        return "site", selection.language, selection.source

    showing = block.subtitles.track_showing
    return None if showing is None else ("track", showing)


def _shared_choices(blocks: list[VideoBlock]) -> list[tuple[object, str]]:
    """For several: none, the file's own where one of them marks one, and
    the preference."""

    choices: list[tuple[object, str]] = [
        (OFF_TRACK, translate("Subtitle Track", "Off"))
    ]

    if any(block.subtitles.default_track_id is not None for block in blocks):
        choices.append((DEFAULT_TRACK, translate("Subtitle Track", "Default")))

    choices.append((PREFERRED_TRACK, translate("Subtitle Track", "Preferred")))

    return choices


def _shared_taken(block: VideoBlock) -> tuple[object, ...] | None:
    """Which of the shared choices it took: None for a track by name."""

    taken = _track_taken(block)
    return taken if taken in SHARED_TRACKS else None


def set_track(block: VideoBlock, key: tuple[Any, ...]) -> None:
    """A choice of the track list, as the menu's."""

    subtitles = block.subtitles

    if key == OFF_TRACK:
        subtitles.disable()
    elif key == DEFAULT_TRACK:
        subtitles.apply_default()
    elif key == PREFERRED_TRACK:
        subtitles.apply_preference()
    elif key[0] == "track":
        subtitles.set_track(key[1])
    elif key[0] == "site":
        subtitles.show_site(key[1], key[2])
    elif key[0] == "file":
        subtitles.show_external(key[1])
