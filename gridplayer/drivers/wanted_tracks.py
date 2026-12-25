"""Which of a video's tracks its settings call for."""

from collections.abc import Sequence

from gridplayer.models.audio_selection import (
    AudioDefault,
    AudioDisabled,
    AudioExternal,
    AudioLanguage,
    AudioTrackId,
    track_of_file,
)
from gridplayer.models.media import DISABLED_TRACK, AudioTrack, SubtitleTrack
from gridplayer.models.subtitle_selection import (
    SubtitleDefault,
    SubtitleDisabled,
    SubtitleLanguage,
    SubtitleSite,
    SubtitleTrackId,
)
from gridplayer.models.track_language import pick_track
from gridplayer.models.video import Video


def wanted_audio_track_id(
    video: Video, tracks: dict[int, AudioTrack], external_ids: Sequence[int] = ()
) -> int | None:
    """Which of these tracks a video's settings call for, None for any.

    Both the load and a switch made while playing have to answer this the
    same way, or the track would change under the viewer the next time
    anything reloaded. A pick of a file of the video's own goes by which tracks
    the file brought, for whoever knows to say.

    A pick that these tracks cannot honour -- a language this source does
    not carry, an id it no longer has -- falls back to the preference,
    which is what the viewer would be left with had they picked nothing.
    """

    selection = video.audio_selection

    if isinstance(selection, AudioExternal):
        picked = track_of_file(selection, external_ids)

        if picked is not None:
            return picked

    if isinstance(selection, AudioDisabled):
        return DISABLED_TRACK

    if isinstance(selection, AudioDefault):
        # nothing is asked of libVLC, so it opens on whichever track the
        # file itself puts forward
        return None

    if isinstance(selection, AudioLanguage):
        picked = pick_track(selection.tag, tracks)

        if picked is not None:
            return picked

    if isinstance(selection, AudioTrackId):
        picked = selection.track_in(tracks)

        if picked is not None:
            return picked

    return pick_track(video.audio_languages, tracks)


def wanted_subtitle_track_id(
    video: Video, tracks: dict[int, SubtitleTrack], external_ids: Sequence[int] = ()
) -> int | None:
    """Which of these tracks a video's settings call for, None to leave be.

    Where the sound gives up and takes whatever it can get, this gives up
    and shows nothing: a track in a language nobody asked for is worse than
    a bare picture, which is not true of a sound track nobody asked for.

    Tracks a file of their own brought are kept out of the language
    matching. libVLC writes that file's name where an embedded track's
    language goes, so matching against them is matching against a path.
    A pick of one is not answered here at all: only whoever knows which
    track came out of which file can answer that.
    """

    selection = video.subtitle_selection

    # the site's subtitles are files only the block knows, which it switches
    # to once their track is in: none until then
    if isinstance(selection, (SubtitleDisabled, SubtitleSite)):
        return DISABLED_TRACK

    if isinstance(selection, SubtitleDefault):
        # nothing is asked of libVLC, so what it opened on stands, and that
        # is whichever track the container marks
        return None

    if isinstance(selection, SubtitleTrackId):
        picked = selection.track_in(tracks)

        if picked is not None:
            return picked

    own_tracks = {
        track_id: track
        for track_id, track in tracks.items()
        if track_id not in external_ids
    }

    if isinstance(selection, SubtitleLanguage):
        picked = pick_track(selection.tag, own_tracks)

        if picked is not None:
            return picked

    picked = pick_track(video.subtitle_languages, own_tracks)

    return DISABLED_TRACK if picked is None else picked
