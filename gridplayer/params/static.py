import logging
from enum import Enum, auto
from types import MappingProxyType
from typing import Any, NamedTuple

from gridplayer.params import env

PLAYER_ID_LENGTH = 8

# a log level over every other: nothing is logged
LOG_DISABLED = logging.CRITICAL + 1

# adding more cells than this at once warns first: every cell plays at the
# same time, and so many can freeze the player
MANY_CELLS = 20

PLAYER_INITIAL_SIZE = (640, 360)
PLAYER_MIN_SIZE = (200, 150)
INFO_LABEL_MIN_SIZE = (250, 250)

OVERLAY_ACTIVITY_EVENT = 2000

FONT_SIZE_MAIN = 12 if env.IS_MACOS else 9
FONT_SIZE_BIG_INFO = 22 if env.IS_MACOS else 16

MIN_SCALE = 1.0
MAX_SCALE = 10.0

# What a seek step can be set to: to the millisecond, and up to an hour;
# past that a timecode or a share of the video gets there in one go anyway.
MIN_SEEK_STEP_SECONDS = 0.001
MAX_SEEK_STEP_SECONDS = 3600

# How far one move takes the picture: this much of the part on show, so a
# press goes as far on screen whatever the video's size or the zoom.
SHIFT_STEP = 0.05
MIN_RATE = 0.2
MAX_RATE = 12

# How far the sound can be moved against the picture, and by how much at a
# time. The step is the one VLC moves it by on its own keys, small enough to
# tune by ear and large enough to get somewhere.
MIN_AUDIO_DELAY_MS = -60000
MAX_AUDIO_DELAY_MS = 60000

# a video's offset in seeks synced by the time, either way: a day, as far
# as the Set Offset dialog's time box goes
MAX_OFFSET_MS = 24 * 3600 * 1000 - 1
AUDIO_DELAY_STEP_MS = 50

# The same for the subtitles, over a wider range and in coarser steps. A
# subtitle file cut for another release of the same film can be out by whole
# minutes, where sound that far out would not be worth listening to, and the
# eye is a poorer judge of a few tens of milliseconds than the ear.
MIN_SUBTITLE_DELAY_MS = -300000
MAX_SUBTITLE_DELAY_MS = 300000
SUBTITLE_DELAY_STEP_MS = 100


class AutoName(Enum):
    @staticmethod
    def _generate_next_value_(
        name: str, start: int, count: int, last_values: list[Any]
    ) -> str:
        return name.lower()


class GridMode(AutoName):
    AUTO_ROWS = auto()
    AUTO_COLS = auto()
    # Fit Shapes: each video in a tile of its own shape
    AUTO_SHAPES = auto()
    FIXED = auto()
    # Free Tiles: each video in a tile placed and sized by hand
    FREE = auto()
    # Mosaic: tiles filling the window, the others arranged around one
    # moved or sized by hand, and around those locked
    MOSAIC = auto()


# the modes with tiles of their own, laid out by FreeTiles
TILED_MODES = frozenset({GridMode.FREE, GridMode.MOSAIC})


# Free Tiles: whether a tile moved or sized goes over another, stops at its
# edge, or pushes it aside
class TileOverlap(AutoName):
    OFF = auto()
    ON = auto()
    PUSH = auto()


# Free Tiles: what the tiles do as the window is resized: scaled together
# to fill it, or kept as big as they were made, made smaller only to fit
class TileResize(AutoName):
    FIT = auto()
    KEEP = auto()


# Mosaic: a tile moved lands against an edge of the window it is let go of
# near: never, near it, or further from it too
class TilePull(AutoName):
    OFF = auto()
    NEAR = auto()
    FAR = auto()


# Free Tiles: what a tile moved or sized can snap to, each on or off: the
# other tiles' edges, their middles, the page's (the window's) edges, its
# middle, where the tile started, its video's shape, and gaps as big as
# others have. Named as the menu has them.
class TileSnap(AutoName):
    TILE_EDGES = auto()
    TILE_MIDDLES = auto()
    WINDOW_EDGES = auto()
    WINDOW_MIDDLE = auto()
    OLD_PLACE = auto()
    VIDEO_SHAPE = auto()
    EQUAL_GAPS = auto()


# when a cell's overlay shows: once the pointer stops on it, always, or
# never (what stays with its controls gone still does, see OverlayRules)
class OverlayShow(AutoName):
    POINTER = auto()
    ALWAYS = auto()
    NEVER = auto()


# a part of a cell's overlay over a video, which may be left out; in the
# order they are listed
class OverlayPart(AutoName):
    TITLE = auto()
    LIST_PLACE = auto()
    SIZE = auto()
    PARAMETERS = auto()
    CLOSE = auto()
    PLAY_PAUSE = auto()
    PREVIOUS_NEXT = auto()
    TIME = auto()
    SEEK_BAR = auto()
    VOLUME = auto()


# a mark on a cell with its controls hidden, for what is unusual about its
# video; in the order they are shown, from the left
class OverlayMark(AutoName):
    PAUSED = auto()
    SOUND_ON = auto()
    LOUD = auto()
    LIVE = auto()
    SPEED = auto()
    ZOOMED = auto()
    SYNC_OFFSET = auto()
    LOOP = auto()
    EFFECTS = auto()
    LIST_PLACE = auto()


# Single Mode's strip: none; the others in it, the one picked trading places
# with the big one; or every video in its own place, the big one's held
class StripMode(AutoName):
    OFF = auto()
    SWAP = auto()
    FIXED = auto()


# where the strip goes: on Auto, on the right of a wide window, along the
# bottom of a tall one
class StripSide(AutoName):
    AUTO = auto()
    RIGHT = auto()
    LEFT = auto()
    BOTTOM = auto()
    TOP = auto()


# what Fit Shapes may cut off each video to fill the window, in percent
GRID_CROPS = (0, 5, 10, 20, 30, 50)

# what Free Tiles' Arrange may cut off each video to fill the room, in
# percent
TILE_CROPS = (0, 5, 10, 20, 30, 50)

# how loud a video may be set, in percent: past 100% the players raise it
# themselves (VLC and MPV alike, cubed: 150% is 3.4 times the signal, 200%
# 8 times), and a loud video clips
VOLUME_MAXIMUMS = (100, 150, 200)

# a video's volume of 1.0, in the percent shown
VOLUME_PERCENT = 100

# a fill limit of all the picture: any cut allowed
NO_FILL_LIMIT = 100

# what Single Mode may cut off the video shown big to fill the window, in
# percent, Any the last
SINGLE_MODE_CROPS = (0, 10, 20, 30, 50, NO_FILL_LIMIT)

# the most rows or columns a Fixed Grid has
MAX_FIXED_SIZE = 100


class GridTemplate(NamedTuple):
    """A Fixed Grid with big cells: cols x rows, and each big cell's row,
    col, rowspan and colspan. The videos go into the big cells first, in
    their order, then into the others, row by row."""

    cols: int
    rows: int
    big: tuple[tuple[int, int, int, int], ...]

    def fits(self) -> bool:
        """Whether it is a grid there can be: no bigger than a Fixed Grid
        goes, its big cells inside it, none over another."""

        if not (1 <= self.rows <= MAX_FIXED_SIZE and 1 <= self.cols <= MAX_FIXED_SIZE):
            return False

        covered = set()
        for row, col, rowspan, colspan in self.big:
            if min(row, col) < 0 or min(rowspan, colspan) < 1:
                return False
            if row + rowspan > self.rows or col + colspan > self.cols:
                return False
            area = {(row + r, col + c) for r in range(rowspan) for c in range(colspan)}
            if area & covered:
                return False
            covered |= area

        return True

    def places(self) -> list[tuple[int, int, int, int]]:
        covered = {
            (row + r, col + c)
            for row, col, rowspan, colspan in self.big
            for r in range(rowspan)
            for c in range(colspan)
        }
        return [
            *self.big,
            *(
                (row, col, 1, 1)
                for row in range(self.rows)
                for col in range(self.cols)
                if (row, col) not in covered
            ),
        ]


# by the number of big cells and small ones in them
GRID_TEMPLATES = {
    "1 + 2": GridTemplate(3, 2, ((0, 0, 2, 2),)),
    "1 + 3": GridTemplate(4, 3, ((0, 0, 3, 3),)),
    "1 + 5": GridTemplate(3, 3, ((0, 0, 2, 2),)),
    "1 + 7": GridTemplate(4, 4, ((0, 0, 3, 3),)),
    "1 + 12": GridTemplate(4, 4, ((1, 1, 2, 2),)),
    "2 + 8": GridTemplate(4, 4, ((0, 0, 2, 2), (0, 2, 2, 2))),
}


class DropAction(AutoName):
    INSERT = auto()
    REPLACE = auto()


class VideoCellViewMode(AutoName):
    """How a picture is fitted into its cell: covering it, cut at the sides
    or the top and bottom (FILL); whole, with bars (FIT); or pulled to its
    shape (STRETCH)."""

    FILL = auto()
    FIT = auto()
    STRETCH = auto()


# The view mode was saved as the "aspect" once, under other names: its
# "fit" covered the cell, which is FILL now, and "none" showed the whole
# picture, which is FIT
LEGACY_VIEW_MODES = {
    "fit": VideoCellViewMode.FILL,
    "none": VideoCellViewMode.FIT,
    "stretch": VideoCellViewMode.STRETCH,
}


class VideoCrop(NamedTuple):
    Left: int
    Top: int
    Right: int
    Bottom: int


class VideoAnchor(AutoName):
    CENTER = auto()
    TOP = auto()
    BOTTOM = auto()
    LEFT = auto()
    RIGHT = auto()
    TOP_LEFT = auto()
    TOP_RIGHT = auto()
    BOTTOM_LEFT = auto()
    BOTTOM_RIGHT = auto()


class VideoShift(NamedTuple):
    X: int
    Y: int


# Picked over the shape a video's list says, where it says one: the video's
# own aspect ratio, and no crop. Without a list the same as nothing picked.
OWN_ASPECT_RATIO = "own"
NO_CROP_RATIO = "none"

# the shapes offered to pick, in the menu and for new videos, in VLC's order
ASPECT_RATIO_PRESETS = (
    "16:9",
    "4:3",
    "1:1",
    "16:10",
    "2.21:1",
    "2.35:1",
    "2.39:1",
    "5:4",
)
CROP_RATIO_PRESETS = (
    "16:10",
    "16:9",
    "4:3",
    "1.85:1",
    "2.21:1",
    "2.35:1",
    "2.39:1",
    "5:3",
    "5:4",
    "1:1",
)


def is_crop_unpicked(crop_ratio: str, crop: "VideoCrop") -> bool:
    """Cut to no shape picked and by no margins: to its list's shape,
    where it says one."""

    return not crop_ratio and not any(crop)


class ViewParams(NamedTuple):
    """How a video is fitted into its pane, as one value.

    What every view update carries from the widget to the player.
    """

    cell_view_mode: VideoCellViewMode = VideoCellViewMode.FILL
    scale: float = 1.0
    crop: VideoCrop = VideoCrop(0, 0, 0, 0)
    anchor: VideoAnchor = VideoAnchor.CENTER
    shift: VideoShift = VideoShift(0, 0)
    # whether the shift may take the picture past the pane's edges, with
    # black showing where it has gone from
    is_shift_past_edges: bool = False
    # the shape the whole picture is shown in, as it is shown, turned or
    # not: "16:9", "2.35:1". Empty for the shape the video gives it, or its
    # list; OWN_ASPECT_RATIO for the video's own, whatever its list says
    aspect_ratio: str = ""
    # the shape the picture is cut to, as it is shown, or empty for the
    # crop's own margins, or its list's shape; NO_CROP_RATIO for none,
    # whatever its list says. With one, the crop is the margins that cut it so,
    # worked out where the frame is known (see calc_ratio_crop)
    crop_ratio: str = ""
    # the two above are the ones the video's list says, nothing being
    # picked: to be shown, and never kept as picked (see with_list)
    is_aspect_ratio_listed: bool = False
    is_crop_ratio_listed: bool = False
    # with Fill, the most of the picture it may lose, as a percentage: one
    # that would lose more is shown whole, as with Fit. NO_FILL_LIMIT for
    # none, 0 for none to lose. Single Mode's, for the video shown big
    fill_limit: int = NO_FILL_LIMIT

    def with_list(self, list_aspect_ratio: str, list_crop_ratio: str) -> "ViewParams":
        """The view with the shapes the video's list says where none is
        picked: an aspect ratio where it has none, a crop where it is cut
        to no shape and by no margins."""

        is_aspect_listed = not self.aspect_ratio and bool(list_aspect_ratio)
        is_crop_listed = is_crop_unpicked(self.crop_ratio, self.crop) and bool(
            list_crop_ratio
        )

        return self._replace(
            aspect_ratio=list_aspect_ratio if is_aspect_listed else self.aspect_ratio,
            crop_ratio=list_crop_ratio if is_crop_listed else self.crop_ratio,
            is_aspect_ratio_listed=is_aspect_listed,
            is_crop_ratio_listed=is_crop_listed,
        )

    def picked(self) -> "ViewParams":
        """The view as picked, the list's shapes left out."""

        view = self

        if view.is_aspect_ratio_listed:
            view = view._replace(aspect_ratio="", is_aspect_ratio_listed=False)

        if view.is_crop_ratio_listed:
            view = view._replace(
                crop=VideoCrop(0, 0, 0, 0), crop_ratio="", is_crop_ratio_listed=False
            )

        return view


class VideoTransform(AutoName):
    ROTATE_90 = auto()
    ROTATE_180 = auto()
    ROTATE_270 = auto()
    HFLIP = auto()
    VFLIP = auto()
    TRANSPOSE = auto()
    ANTITRANSPOSE = auto()
    NONE = auto()


# The transforms that turn the picture on its side. VLC 3 still hands the
# frame over at its unrotated size, with the turned picture squeezed into it.
ROTATION_TRANSFORMS = frozenset(
    {
        VideoTransform.ROTATE_90,
        VideoTransform.ROTATE_270,
        VideoTransform.TRANSPOSE,
        VideoTransform.ANTITRANSPOSE,
    }
)


class VideoDeinterlace(AutoName):
    AUTO = auto()
    ON = auto()
    OFF = auto()


class VideoDeinterlaceMode(AutoName):
    AUTO = auto()
    DISCARD = auto()
    BLEND = auto()
    MEAN = auto()
    BOB = auto()
    LINEAR = auto()
    X = auto()
    YADIF = auto()
    YADIF2X = auto()
    PHOSPHOR = auto()
    IVTC = auto()


class MediaKind(AutoName):
    """What a file is, by its extension: see media_kind."""

    VIDEO = auto()
    AUDIO = auto()
    PICTURE = auto()


class PictureScaling(AutoName):
    """How a picture Qt draws is drawn bigger than it was read."""

    SMOOTH = auto()
    # each pixel a block, for pixel art and screenshots
    PIXELATED = auto()


class FolderKinds(AutoName):
    """Which files of its folder a cell steps through."""

    # those of the kind of the file playing
    SAME = auto()
    VIDEOS = auto()
    MUSIC = auto()
    PICTURES = auto()
    VIDEOS_MUSIC = auto()
    VIDEOS_PICTURES = auto()
    MUSIC_PICTURES = auto()
    EVERYTHING = auto()


# the kinds each takes, but for SAME
FOLDER_KINDS = MappingProxyType(
    {
        FolderKinds.VIDEOS: frozenset((MediaKind.VIDEO,)),
        FolderKinds.MUSIC: frozenset((MediaKind.AUDIO,)),
        FolderKinds.PICTURES: frozenset((MediaKind.PICTURE,)),
        FolderKinds.VIDEOS_MUSIC: frozenset((MediaKind.VIDEO, MediaKind.AUDIO)),
        FolderKinds.VIDEOS_PICTURES: frozenset((MediaKind.VIDEO, MediaKind.PICTURE)),
        FolderKinds.MUSIC_PICTURES: frozenset((MediaKind.AUDIO, MediaKind.PICTURE)),
        FolderKinds.EVERYTHING: frozenset(MediaKind),
    }
)


class VideoEndAction(AutoName):
    LOOP_FILE = auto()
    NEXT_FILE = auto()
    PREVIOUS_FILE = auto()
    SHUFFLE_FILE = auto()
    PAUSE = auto()
    STOP = auto()
    CLOSE = auto()


# the end actions that go along a list, for a cell that plays one
LIST_STEP_END_ACTIONS = frozenset(
    {
        VideoEndAction.NEXT_FILE,
        VideoEndAction.PREVIOUS_FILE,
        VideoEndAction.SHUFFLE_FILE,
    }
)


class ListFailAction(AutoName):
    """What a cell playing a list does when a video of it won't play."""

    SHOW_ERROR = auto()
    PLAY_NEXT = auto()


# how long a failed item's error may be shown before the next one, in seconds
MAX_LIST_FAIL_WAIT_SEC = 300

# how long a picture is shown for at the most, in seconds; 0 keeps it shown
MAX_PICTURE_TIME_SEC = 3600
# the times the menu offers, in seconds
PICTURE_TIMES_SEC = (0, 3, 5, 10, 15, 30, 60)

# how long each video is played before the next one, in seconds, at the most;
# 0 plays it to its end; 23:59:59, as far as a time field goes
MAX_PLAY_TIME_SEC = 24 * 3600 - 1
# the times the menu offers, in seconds
PLAY_TIMES_SEC = (0, 10, 20, 30, 60, 120, 300)

# the most times a network video is reloaded after an error, as asked
MAX_NETWORK_RETRIES = 1000

# the longest a live stream's auto reload timer is set to, in minutes
MAX_RELOAD_MIN = 1000


class ListEndAction(AutoName):
    """What a cell does once it has played through its list.

    The list is over when Next would go round to its first item, Previous
    to its last, or a random one would start another round: every item
    played once.
    """

    START_OVER = auto()
    PAUSE = auto()
    STOP = auto()
    CLOSE = auto()


class AddMode(AutoName):
    """How files, folders and lists added together are put into cells."""

    # a cell for each file, and one for each folder and list, which plays
    # what is in it one after the other
    CELL_EACH = auto()
    # everything in one cell, one after the other
    ONE_CELL = auto()
    # a cell for every file, those in folders and lists as well
    CELL_PER_FILE = auto()
    ASK = auto()


class DeleteMode(AutoName):
    """What Delete File does with the file."""

    # to the Recycle Bin, or the Trash
    TRASH = auto()
    PERMANENT = auto()


class ListView(AutoName):
    """What the items of a list are shown by in its window."""

    TITLES = auto()
    # the title, and the file's path or the link under it
    TITLES_AND_LOCATIONS = auto()
    LOCATIONS = auto()
    # the video's picture, and its title with what its site says of it under
    # it: offered for lists read from a site that has pictures
    THUMBNAILS = auto()


class ListSourceKind(AutoName):
    """Where a list was read from, to read it again from."""

    FOLDER = auto()
    FILE = auto()
    URL = auto()


class ListUpdate(AutoName):
    """How often a linked list is read again from its source."""

    # each time the playlist is loaded, and not while it is open
    ON_LOAD = auto()
    # once what was read is this old: as the playlist is loaded, and
    # while it is open
    FIVE_MINUTES = auto()
    FIFTEEN_MINUTES = auto()
    HOURLY = auto()
    SIX_HOURS = auto()
    DAILY = auto()
    # only by Refresh
    MANUAL = auto()
    # a list's own: once what was read is as old as it says
    CUSTOM = auto()


class ListSort(AutoName):
    """An order a list was put in by what its items are, kept for a list
    read again from its source each time to be put in it again."""

    NAME = auto()
    LENGTH = auto()
    GROUP = auto()
    # most first
    VIEWS = auto()
    # newest first
    PUBLISHED = auto()
    SHUFFLE = auto()


class VideoInitialState(AutoName):
    PLAYING = auto()
    PAUSED = auto()
    STOPPED = auto()


class VideoDriver(AutoName):
    VLC_SW = auto()
    VLC_SW_SP = auto()
    VLC_HW = auto()
    VLC_HW_SP = auto()
    MPV_HW = auto()
    MPV_SW = auto()
    DUMMY = auto()


class HWCropBorderOffset(AutoName):
    AUTO = auto()
    DISABLED = auto()
    PX2 = auto()
    PX4 = auto()
    PX6 = auto()
    PX8 = auto()
    PX10 = auto()
    PX12 = auto()


class SeekSyncMode(AutoName):
    DISABLED = auto()
    PERCENT = auto()
    TIMECODE = auto()


class SeekPrecision(AutoName):
    """Which seeks land on the very frame asked for, where the driver has a choice:
    the rest land on a key frame, which is quicker."""

    EXACT = auto()
    EXACT_MARKS = auto()
    FAST = auto()


class MpvOutput(AutoName):
    """How MPV's frames reach the window: read back and painted like any other
    widget, or drawn by GL, which often costs less CPU."""

    READBACK = auto()
    GL = auto()
    # mpv draws into a native window a cell itself, with its own output
    WINDOW = auto()


class DisplayServer(AutoName):
    """Linux: X11 (Xwayland on a Wayland desktop) or Wayland itself. Auto
    takes Wayland, if the desktop is one and draws the window frames, unless
    the decoder is VLC Hardware, which draws into an X11 window."""

    AUTO = auto()
    X11 = auto()
    WAYLAND = auto()


class MpvCpuDecoding(AutoName):
    """Hardware MPV decoding on the CPU rather than the GPU, its frames still
    drawn by OpenGL. Software MPV has no GPU in it at all. Auto decodes a new
    video on the CPU when there's no room for it in video memory."""

    AUTO = auto()
    ON = auto()
    OFF = auto()


class MpvPictureQuality(AutoName):
    """How Hardware MPV scales the picture: the cheapest way, mpv's own way, or,
    on Auto, by the size it's drawn at. See mpv_player/quality.py."""

    AUTO = auto()
    FAST = auto()
    HIGH = auto()


class GLLineFix(AutoName):
    """Windows, GL output: a window with an alpha channel, which some drivers
    show without the black rows they leave at its bottom. Auto is on for
    NVIDIA."""

    AUTO = auto()
    ON = auto()
    OFF = auto()


class SeekAim(Enum):
    """What a seek is for, which says how exact it has to be."""

    # other videos following one, a loop, a skip, a place put back
    EXACT = auto()
    # a bookmark, a chapter, a time typed in
    MARK = auto()
    # the bar, a seek key, a random place
    HAND = auto()
    # A frame step. The time is worked out from the frame rate, which is only an
    # average: a driver that can step by the video's own frames does that instead,
    # and says where it landed (see SeekControl.step_frame).
    NEXT_FRAME = auto()
    PREVIOUS_FRAME = auto()


class UnsavedChangesMode(AutoName):
    ASK = auto()
    DISCARD = auto()
    AUTO_SAVE_DISCARD = auto()
    AUTO_SAVE_ASK = auto()


class URLResolver:
    """The ids of the app's own URL resolvers, as the settings store them;
    utils/url_resolve/resolvers.py has them all."""

    STREAMLINK = "streamlink"
    YT_DLP = "yt_dlp"
    DIRECT = "direct"


class ProxyMode(AutoName):
    """Where the proxy to reach the outside world with comes from."""

    # whatever the machine is already set up with, which is what every
    # HTTP client in here does when it is told nothing
    SYSTEM = auto()
    # straight out, ignoring what the machine is set up with
    NONE = auto()
    CUSTOM = auto()


class NetworkRetryMode(AutoName):
    """What to do when a network video fails to load or dies mid-playback."""

    OFF = auto()
    TIMES = auto()
    INFINITE = auto()


class AudioTrackMode(AutoName):
    """Which audio track a video starts with, before anyone picks one by hand."""

    # whichever one the file itself marks as the default, which is what a
    # player that was told nothing would play
    DEFAULT = auto()
    PREFERRED = auto()
    DISABLED = auto()


class SubtitleTrackMode(AutoName):
    """Which subtitle a video starts with, before anyone picks one by hand."""

    # none, which is where a video starts unless it is told otherwise. Not
    # the same as having none to show: the tracks are still there to pick.
    DISABLED = auto()
    PREFERRED = auto()
    # whichever one the container marks default or forced, which is what a
    # player that was told nothing would show
    DEFAULT = auto()


class SubtitleOutline(AutoName):
    """The rim drawn around every glyph, which is what keeps text readable.

    Named rather than measured in pixels because that is what VLC offers:
    it takes one of four thicknesses, and Normal is what it draws unless
    it is told otherwise.
    """

    NONE = auto()
    THIN = auto()
    NORMAL = auto()
    THICK = auto()


class CacheMode(AutoName):
    """Where what is kept to save downloading it again is kept."""

    # on disk, up to a size, for the next time the app runs
    DISK = auto()
    # in memory, gone when the app closes: nothing on disk
    MEMORY = auto()


class UpdateInterval(AutoName):
    """How often to ask whether a newer version is out."""

    DAILY = auto()
    WEEKLY = auto()
    MONTHLY = auto()


class YtdlpChannel(AutoName):
    """Which of yt-dlp's builds GridPlayer updates it to: its releases, about
    monthly, or its nightly builds, made on each day that sees changes."""

    STABLE = auto()
    NIGHTLY = auto()


class ColorScheme(AutoName):
    SYSTEM = auto()
    LIGHT = auto()
    DARK = auto()


# behind the videos: the colour scheme's window colour, or a colour picked
# (playlist/background_color)
class Background(AutoName):
    THEME = auto()
    CUSTOM = auto()


class ScreenshotFormat(AutoName):
    PNG = auto()
    JPG = auto()


class AudioChannelMode(AutoName):
    UNSET = auto()
    STEREO = auto()
    RSTEREO = auto()
    LEFT = auto()
    RIGHT = auto()
    DOLBYS = auto()
    HEADPHONES = auto()
    MONO = auto()


class WindowState(NamedTuple):
    is_maximized: bool
    is_fullscreen: bool
    geometry: str
