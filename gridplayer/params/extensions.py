from gridplayer.params.static import MediaKind

# https://github.com/videolan/vlc/blob/3.0.16/include/vlc_interface.h#L152
SUPPORTED_AUDIO_EXT = frozenset(
    (
        "3ga",
        "669",
        "a52",
        "aac",
        "ac3",
        "adt",
        "adts",
        "aif",
        "aifc",
        "aiff",
        "amb",
        "amr",
        "aob",
        "ape",
        "au",
        "awb",
        "caf",
        "dts",
        "flac",
        "it",
        "kar",
        "m4a",
        "m4b",
        "m4p",
        "m5p",
        "mka",
        "mlp",
        "mod",
        "mpa",
        "mp1",
        "mp2",
        "mp3",
        "mpc",
        "mpga",
        "mus",
        "oga",
        "ogg",
        "oma",
        "opus",
        "qcp",
        "ra",
        "rmi",
        "s3m",
        "sid",
        "spx",
        "tak",
        "thd",
        "tta",
        "voc",
        "vqf",
        "w64",
        "wav",
        "wma",
        "wv",
        "xa",
        "xm",
    )
)

# https://github.com/videolan/vlc/blob/3.0.16/include/vlc_interface.h#L158
SUPPORTED_VIDEO_EXT = frozenset(
    (
        "3g2",
        "3gp",
        "3gp2",
        "3gpp",
        "amv",
        "asf",
        "avi",
        "bik",
        "crf",
        "divx",
        "drc",
        "dv",
        "dvr-ms",
        "evo",
        "f4v",
        "flv",
        "gvi",
        "gxf",
        "h265",
        "hevc",
        "iso",
        "m1v",
        "m2v",
        "m2t",
        "m2ts",
        "m4v",
        "mkv",
        "mov",
        "mp2",
        "mp2v",
        "mp4",
        "mp4v",
        "mpe",
        "mpeg",
        "mpeg1",
        "mpeg2",
        "mpeg4",
        "mpg",
        "mpv2",
        "mts",
        "mtv",
        "mxf",
        "mxg",
        "nsv",
        "nuv",
        "ogg",
        "ogm",
        "ogv",
        "ogx",
        "ps",
        "rec",
        "rm",
        "rmvb",
        "rpl",
        "thp",
        "tod",
        "ts",
        "tts",
        "txd",
        "vob",
        "vro",
        "webm",
        "wm",
        "wmv",
        "wtv",
        "xesc",
    )
)

SUPPORTED_MEDIA_EXT = frozenset(SUPPORTED_AUDIO_EXT | SUPPORTED_VIDEO_EXT)

# Pictures, shown by Qt where it reads them and by the player where it
# doesn't (see utils/video/pictures.py): every kind any package opens, the usual
# error where neither does. Not in SUPPORTED_MEDIA_EXT: a folder of videos
# isn't stepped into its pictures.
SUPPORTED_IMAGE_EXT = frozenset(
    (
        "apng",
        "avif",
        "bmp",
        "gif",
        "heic",
        "heif",
        "jfif",
        "jpeg",
        "jpg",
        "jxl",
        "png",
        "tif",
        "tiff",
        "webp",
    )
)


def has_extension(name: str, extensions: frozenset[str]) -> bool:
    """Whether the name ends in one of these, lower case and without the dot."""

    _, dot, extension = name.rpartition(".")

    return bool(dot) and extension.lower() in extensions


def is_picture_name(name: str) -> bool:
    """A picture, by its extension."""

    return has_extension(name, SUPPORTED_IMAGE_EXT)


# Pictures VLC 3 can't show: HEIC and JPEG XL fail, and AVIF ends after its
# one frame, its input started over and over at a core and more (see
# docs/findings/PICTURES.md). Not tried: MPV shows them.
VLC_UNSHOWN_PICTURE_EXT = frozenset(("avif", "heic", "heif", "jxl"))


def is_picture_vlc_cant_show(name: str) -> bool:
    return has_extension(name, VLC_UNSHOWN_PICTURE_EXT)


# in both lists, but nearly always sound: a video in Ogg is an .ogv now,
# an MPEG-2 one an .mp2v
SOUND_FIRST_EXT = frozenset(("mp2", "ogg"))


def media_kind(name: str) -> MediaKind:
    """What a file is, by its extension alone: nothing is opened to look. One
    that may be either counts as a video, as mkv, but ogg and mp2 as sound
    (SOUND_FIRST_EXT); a .strm file is a video, whatever its link is to."""

    extension = name.rpartition(".")[2].lower()

    if extension in SUPPORTED_IMAGE_EXT:
        return MediaKind.PICTURE

    if extension in SUPPORTED_AUDIO_EXT and (
        extension not in SUPPORTED_VIDEO_EXT or extension in SOUND_FIRST_EXT
    ):
        return MediaKind.AUDIO

    return MediaKind.VIDEO


# lists of files and links that players and channel providers save, read
# for a cell to play one after the other; see utils/media_lists/list_files.py
SUPPORTED_M3U_EXT = frozenset(("m3u", "m3u8"))
SUPPORTED_PLS_EXT = frozenset(("pls",))
SUPPORTED_XSPF_EXT = frozenset(("xspf",))

SUPPORTED_LIST_EXT = frozenset(
    SUPPORTED_M3U_EXT | SUPPORTED_PLS_EXT | SUPPORTED_XSPF_EXT
)

# one link in a text file, as Kodi, Jellyfin, Emby and Plex libraries are
# made of; opened as the link in it, see utils/media_lists/strm.py
SUPPORTED_STRM_EXT = frozenset(("strm",))

# https://github.com/videolan/vlc/blob/3.0.16/include/vlc_interface.h#L164
SUPPORTED_SUBTITLE_EXT = frozenset(
    (
        "aqt",
        "ass",
        "cdg",
        "dfxp",
        "dks",
        "idx",
        "jss",
        "mks",
        "mpl2",
        "pjs",
        "psb",
        "rt",
        "sami",
        "scc",
        "smi",
        "smil",
        "srt",
        "ssa",
        "stl",
        "sub",
        "tt",
        "ttml",
        "txt",
        "usf",
        "utf",
        "vtt",
    )
)
