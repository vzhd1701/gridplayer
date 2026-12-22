from gridplayer.params.settings_fields import choices
from gridplayer.params.settings_fields.kinds import (
    Applies,
    CheckboxField,
    ColorField,
    ComboField,
    CropField,
    FloatSpinField,
    SettingField,
    SpinField,
    TextField,
    When,
)
from gridplayer.params.settings_fields.subtitles import SUBTITLE_STYLE_FIELDS
from gridplayer.params.static import (
    MAX_LIST_FAIL_WAIT_SEC,
    MAX_PICTURE_TIME_SEC,
    MAX_PLAY_TIME_SEC,
    MAX_RATE,
    MAX_SCALE,
    MIN_RATE,
    MIN_SCALE,
    VOLUME_MAXIMUMS,
    AudioTrackMode,
    ListFailAction,
    NetworkRetryMode,
    SubtitleTrackMode,
    VideoDeinterlace,
)
from gridplayer.utils.qt import translate

VIDEO_FIELDS: tuple[SettingField, ...] = (
    ColorField(
        settings_key="video_defaults/color",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Overlay color"),
    ),
    ComboField(
        settings_key="video_defaults/audio_track_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Audio track"),
        choices=choices.audio_track_modes,
        tooltip=translate(
            "SettingsDialog",
            "Which audio track to start with: the file's default, one in your"
            " preferred languages, or none (no audio decoded, which isn't the same as"
            " muted).",
        ),
    ),
    TextField(
        settings_key="video_defaults/audio_languages",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Languages"),
        placeholder=translate("SettingsDialog", "en, ja, fr"),
        enabled_when=When(
            "video_defaults/audio_track_mode", (AudioTrackMode.PREFERRED,)
        ),
        tooltip=translate(
            "SettingsDialog",
            "Language codes or names, best first."
            " Videos that offer none of them keep their own default track.",
        ),
    ),
    CheckboxField(
        settings_key="video_defaults/external_audio_autodiscover",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Detect external audio files"),
        tooltip=translate(
            "SettingsDialog",
            "Offer audio files next to the video with the same name. They're opened"
            " only when you pick one.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/audio_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Audio mode"),
        choices=choices.audio_modes,
    ),
    SpinField(
        settings_key="video_defaults/volume",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Volume"),
        minimum=0,
        maximum=max(VOLUME_MAXIMUMS),
        suffix="%",
        scale=100,
    ),
    ComboField(
        settings_key="video_defaults/volume_max",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Maximum volume"),
        choices=choices.volume_maximums,
        buttons=True,
        tooltip=translate(
            "SettingsDialog", "Past 100%, quiet videos get louder and loud ones distort"
        ),
    ),
    ComboField(
        settings_key="video_defaults/audio_levelling",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Even out volume"),
        choices=choices.levellings,
        buttons=True,
        unavailable=choices.unavailable_audio_effect("levelling"),
        tooltip=translate("SettingsDialog", "Every video about as loud as the others"),
    ),
    CheckboxField(
        settings_key="video_defaults/night_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Night mode"),
        unavailable=choices.unavailable_audio_effect("is_night_mode"),
        tooltip=translate(
            "SettingsDialog", "Sudden loud sounds quieter, speech easier to hear"
        ),
    ),
    ComboField(
        settings_key="video_defaults/equalizer",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Equalizer"),
        choices=choices.equalizer_presets,
        unavailable=choices.unavailable_audio_effect("eq_preset"),
    ),
    CheckboxField(
        settings_key="video_defaults/muted",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Muted"),
    ),
    ComboField(
        settings_key="video_defaults/subtitle_track_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Subtitles"),
        choices=choices.subtitle_track_modes,
        tooltip=translate(
            "SettingsDialog",
            "Which subtitles to start with: none, ones in your preferred languages,"
            " or the file's default.",
        ),
    ),
    TextField(
        settings_key="video_defaults/subtitle_languages",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Languages"),
        placeholder=translate("SettingsDialog", "en, ja, fr"),
        enabled_when=When(
            "video_defaults/subtitle_track_mode", (SubtitleTrackMode.PREFERRED,)
        ),
        tooltip=translate(
            "SettingsDialog",
            "Language codes or names, best first."
            " Videos that offer none of them are shown without subtitles.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/subtitle_encoding",
        label=translate("SettingsDialog", "Text encoding"),
        choices=choices.subtitle_encodings,
        tooltip=translate(
            "SettingsDialog",
            "Encoding for subtitle files that aren't UTF-8. UTF-8 is detected"
            " automatically. Doesn't affect ASS and SSA subtitles.",
        ),
    ),
    CheckboxField(
        settings_key="video_defaults/external_subtitle_autodiscover",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Detect external subtitle files"),
        tooltip=translate(
            "SettingsDialog",
            "Offer subtitle files next to the video with the same name. They're"
            " opened only when you pick one.",
        ),
    ),
    FloatSpinField(
        settings_key="video_defaults/scale",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Zoom"),
        minimum=MIN_SCALE,
        maximum=MAX_SCALE,
        decimals=1,
        step=0.1,
    ),
    CheckboxField(
        settings_key="video_defaults/zoom_to_cursor",
        applies=Applies.NEW_VIDEOS,
        label=translate("Zoom", "Zoom to cursor"),
        tooltip=translate(
            "SettingsDialog",
            "Zoom toward the mouse pointer instead of the alignment point. Resetting"
            " the zoom also recenters the picture.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/picture_scaling",
        applies=Applies.NEW_VIDEOS,
        label=translate("Picture Scaling", "Picture scaling"),
        choices=choices.picture_scalings,
        buttons=True,
        tooltip=translate(
            "Picture Scaling",
            "How a picture is drawn bigger than it is. Pixelated keeps hard edges,"
            " for pixel art and screenshots.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/cell_view_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "View mode"),
        choices=choices.cell_view_modes,
        buttons=True,
        tooltip=translate(
            "SettingsDialog",
            "Fill: covers the cell, cutting off the edges.\n"
            "Fit: the whole picture, with bars.\n"
            "Stretch: covers the cell, changing the picture's shape.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/aspect_ratio",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Aspect ratio"),
        choices=choices.aspect_ratios,
        tooltip=translate(
            "SettingsDialog",
            "Used for every new video, overrides the list's ratio.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/crop_ratio",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Crop"),
        choices=choices.crop_ratios,
        tooltip=translate(
            "SettingsDialog",
            "Cut the picture to a shape, or by the margins below.",
        ),
    ),
    CropField(
        settings_key="video_defaults/crop",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Margins"),
        enabled_when=When("video_defaults/crop_ratio", ("",)),
    ),
    ComboField(
        settings_key="video_defaults/anchor",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Alignment"),
        choices=choices.anchors,
    ),
    CheckboxField(
        settings_key="video_defaults/shift_past_edges",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Allow moving past the edges"),
    ),
    ComboField(
        settings_key="video_defaults/transform",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Transform"),
        choices=choices.transforms,
    ),
    ComboField(
        settings_key="video_defaults/deinterlace",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Deinterlace"),
        choices=choices.deinterlace_states,
        buttons=True,
        tooltip=translate(
            "SettingsDialog",
            "Automatic: only videos marked as interlaced.\n"
            "On: always. Use it if you see combing on moving edges.\n"
            "Off: never.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/deinterlace_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Mode"),
        choices=choices.deinterlace_modes,
        unavailable_choices=choices.unavailable_deinterlace_modes,
        enabled_when=When(
            "video_defaults/deinterlace", (VideoDeinterlace.AUTO, VideoDeinterlace.ON)
        ),
        tooltip=translate(
            "SettingsDialog",
            "Auto: VLC chooses (currently X).\n"
            "Yadif (2x), Bob and Phosphor double the frame rate, which costs more"
            " with many videos.\n"
            "With hardware decoding, the GPU may use another mode it supports.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/end_action",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "When finished"),
        choices=choices.end_actions,
    ),
    SpinField(
        settings_key="video_defaults/picture_time",
        applies=Applies.NEW_VIDEOS,
        label=translate("Show Pictures For", "Show pictures for"),
        minimum=0,
        maximum=MAX_PICTURE_TIME_SEC,
        #: value of "Show pictures for" at 0: a picture stays until you move on
        special_text=translate("Show Pictures For", "Keep showing"),
        suffix=translate("SettingsDialog", "(sec)"),
        tooltip=translate(
            "Show Pictures For",
            "How long a picture is shown before the next file, or before it pauses,"
            " stops or closes if When finished says so.",
        ),
    ),
    SpinField(
        settings_key="video_defaults/play_time",
        label=translate("Play Time", "Play each video for"),
        minimum=0,
        maximum=MAX_PLAY_TIME_SEC,
        #: value of "Play each video for" at 0: a video plays to its end
        special_text=translate("Play Time", "Whole video"),
        suffix=translate("SettingsDialog", "(sec)"),
        tooltip=translate(
            "Play Time",
            "How long a video plays before the next one of its list or folder"
            " takes its place.\n"
            "It goes on from where it was left when its turn comes again.",
        ),
        applies=Applies.NEW_VIDEOS,
    ),
    CheckboxField(
        settings_key="video_defaults/dir_recursive",
        applies=Applies.NEW_VIDEOS,
        label=translate("Folder Navigation", "Include subfolders"),
        tooltip=translate(
            "Folder Navigation",
            "Next, previous and random files also come from subfolders.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/folder_kinds",
        applies=Applies.NEW_VIDEOS,
        label=translate("Play From Folder", "Play from folder"),
        choices=choices.folder_kinds,
        tooltip=translate(
            "Play From Folder",
            "Which files next, previous and random files come from, and which"
            " files an added folder brings. Same kind: videos after a video,"
            " songs after a song, pictures after a picture. An added folder"
            " brings every kind.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/list_end_action",
        applies=Applies.NEW_VIDEOS,
        label=translate("Lists", "When list ends"),
        choices=choices.list_end_actions,
        tooltip=translate(
            "Lists",
            "What a cell playing a list does after the last item.",
        ),
    ),
    ComboField(
        settings_key="video_defaults/list_fail_action",
        applies=Applies.NEW_VIDEOS,
        label=translate("When Video Fails", "When video fails"),
        choices=choices.list_fail_actions,
        buttons=True,
        tooltip=translate(
            "When Video Fails",
            "For cells playing a list. Play next doesn't reload a video"
            " that's gone or refused.",
        ),
    ),
    SpinField(
        settings_key="video_defaults/list_fail_wait",
        applies=Applies.NEW_VIDEOS,
        label=translate("When Video Fails", "Next after"),
        minimum=0,
        maximum=MAX_LIST_FAIL_WAIT_SEC,
        #: value of "Next after" at 0: the next video plays without waiting
        special_text=translate("When Video Fails", "At once"),
        suffix=translate("SettingsDialog", "(sec)"),
        enabled_when=When(
            "video_defaults/list_fail_action", (ListFailAction.PLAY_NEXT,)
        ),
    ),
    CheckboxField(
        settings_key="video_defaults/random_loop",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Start at random position"),
    ),
    ComboField(
        settings_key="video_defaults/initial_state",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Initial state"),
        choices=choices.initial_states,
        buttons=True,
    ),
    FloatSpinField(
        settings_key="video_defaults/rate",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Playback speed"),
        minimum=MIN_RATE,
        maximum=MAX_RATE,
        decimals=2,
        step=0.1,
    ),
    ComboField(
        settings_key="video_defaults/stream_quality",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Stream quality"),
        choices=choices.stream_qualities,
    ),
    SpinField(
        settings_key="video_defaults/quality_adapt_delay",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Adapt after"),
        minimum=1,
        maximum=3600,
        suffix=translate("SettingsDialog", "(sec)"),
        enabled_when=When("video_defaults/stream_quality", ("auto",)),
        tooltip=translate(
            "SettingsDialog",
            "How long a video must keep its new size before Auto quality adjusts",
        ),
    ),
    ComboField(
        settings_key="video_defaults/network_retry_mode",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "On network error"),
        choices=choices.network_retry_modes,
    ),
    SpinField(
        settings_key="video_defaults/network_retry_times",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Attempts"),
        minimum=1,
        maximum=1000,
        enabled_when=When(
            "video_defaults/network_retry_mode", (NetworkRetryMode.TIMES,)
        ),
    ),
    SpinField(
        settings_key="video_defaults/auto_reload_timer",
        applies=Applies.NEW_VIDEOS,
        label=translate("SettingsDialog", "Auto reload time"),
        minimum=0,
        maximum=1000,
        special_text=translate("SettingsDialog", "Disabled"),
        suffix=translate("SettingsDialog", "(min)"),
    ),
    *SUBTITLE_STYLE_FIELDS,
)
