"""Plugins that fail, each in one place: `broken("seeking")` is a whole one,
with a bit of everything, that raises there and nowhere else."""

from types import ModuleType

SETTING = "playlist/overlay_timeout"

_SOURCE = """
from PyQt6.QtCore import QThreadPool, QTimer, pyqtSignal

from gridplayer.plugin_api import Plugin
from gridplayer.player.managers.base import EventFilter, FilterScope, ManagerBase
from gridplayer.widgets.video_block_guards import VideoBlockPart

# every place come by, until it's off
SEEN = []


def come_by(place):
    SEEN.append(place)
    if place == FAILS_AT:
        raise RuntimeError(f"broken at {place}")


def answer(place, right):
    return "wrong" if FAILS_AT == f"{place}_answer" else right


class Manager(ManagerBase):
    name = ID

    said = pyqtSignal(int)

    connections = (
        ("said", "said_so"),
        ("video_blocks.playings_videos_count_changed", "count_changed"),
    )
    on_settings = (("playlist/overlay_timeout", "setting_changed"),)
    event_filters = (
        EventFilter(FilterScope.PLAYER, 90), EventFilter(FilterScope.APP, 90)
    )

    def __init__(self, **kwargs):
        come_by("before_init")
        super().__init__(**kwargs)
        come_by("init")

    def start(self):
        come_by("start")

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._timed_out)
        self._timer.start(50)
        self._lambda_timer = QTimer(self)
        self._lambda_timer.timeout.connect(lambda: come_by("lambda"))
        self._lambda_timer.start(50)

        # called with no Python around it
        QThreadPool.globalInstance().start(self._work)

    def stop(self):
        come_by("stop")

    def _work(self):
        come_by("thread")

    def event(self, event):
        come_by("event")
        return answer("event", super().event(event))

    def _timed_out(self):
        come_by("timer")
        self.said.emit(1)

    # fewer than the signal says, which Qt lets a slot take
    def said_so(self):
        come_by("own_signal")

    def count_changed(self, count):
        come_by("signal")

    def setting_changed(self):
        come_by("setting")

    @property
    def event_map(self):
        come_by("event_map")
        return answer("event_map", {})

    def eventFilter(self, event_object, event):
        come_by("event_filter")
        return answer("event_filter", super().eventFilter(event_object, event))

    @property
    def does(self):
        # not as its names alone are read, without making one
        if isinstance(self, ManagerBase):
            come_by("does")
        return {"go": self.go, "go_lambda": lambda: come_by("command_lambda")}

    @property
    def asks(self):
        return {"is_on": self.is_on}

    @property
    def menus(self):
        return {"items_menu": self.items_menu}

    def go(self):
        come_by("command")

    def is_on(self):
        come_by("asked")
        return True

    def items_menu(self):
        come_by("menu")
        item = {"title": "Go", "func": f"{ID}.go"}
        if FAILS_AT == "menu_name":
            item["func"] = f"{ID}.gone"
        return answer("menu", ["---", item])


class Part(VideoBlockPart):
    on_settings = (("playlist/overlay_timeout", "setting_changed"),)

    def __init__(self, block):
        come_by("part_init")
        super().__init__(block)

    def setting_changed(self):
        come_by("part_setting")

    def seek_marks(self):
        come_by("seek_marks")
        return answer("seek_marks", ())

    def due_after(self, after_ms):
        come_by("due_after")
        return answer("due_after", None)

    def load_started(self):
        come_by("load_started")

    def loaded(self):
        come_by("loaded")

    def time_reported(self, time_ms):
        come_by("time_reported")

    def played_to(self):
        come_by("played_to")
        return False

    def seeking(self, seek_ms, is_viewers):
        come_by("seeking")

    def player_gone(self):
        come_by("player_gone")

    def cleaning_up(self):
        come_by("cleaning_up")

    def closing(self):
        come_by("closing")

    def go(self):
        come_by("part_command")

    def is_on(self):
        come_by("part_asked")
        return True


def register(api):
    api.manager(Manager)
    api.block_part(Part)
    api.actions(
        {
            f"{ID}.go": {
                "title": f"Go {ID}", "icon": "empty", "func": f"{ID}.go",
                "check_if": f"{ID}.is_on",
            },
            f"{ID}.go_lambda": {
                "title": "Go", "icon": "empty", "func": f"{ID}.go_lambda",
            },
            f"{ID}.items": {
                "title": f"Items {ID}", "icon": "empty",
                "menu_generator": f"{ID}.items_menu",
            },
            f"{ID}.go_part": {
                "title": "Go", "icon": "empty",
                "func": ("active_block.do", f"{ID}.go"),
                "check_if": ("active_block.ask", f"{ID}.is_on"),
            },
        }
    )
    api.menu([f"{ID}.go", f"{ID}.items", f"{ID}.go_part"], after="playback.stop")
    # once the rest is added, to be taken out again
    api.additions.append(lambda: come_by("register") or list)


PLUGIN = Plugin(
    id=ID, title=f"Broken at {FAILS_AT}", about="", author="", register=register,
    is_always_on=True,
)
"""

# where the app calls it as it starts, plays and closes a video, and where
# somebody has to do something first
BY_ITSELF = (
    "before_init",
    "init",
    "start",
    "timer",
    "thread",
    "event",
    "event_answer",
    "event_map_answer",
    "event_filter_answer",
    "seek_marks_answer",
    "due_after_answer",
    "lambda",
    "own_signal",
    "signal",
    "event_map",
    "event_filter",
    "does",
    "part_init",
    "seek_marks",
    "due_after",
    "load_started",
    "loaded",
    "time_reported",
    "played_to",
)
WHEN_ASKED = (
    "setting",
    "command",
    "command_lambda",
    "asked",
    "menu",
    "menu_answer",
    "menu_name",
    "part_asked",
    "part_setting",
    "seeking",
    "part_command",
    "player_gone",
    "cleaning_up",
    "closing",
)
PLACES = ("register", *BY_ITSELF, *WHEN_ASKED, "stop")

# where it raises nothing itself: a wrong answer, or a name nobody gives
ANSWERS = frozenset(p for p in PLACES if p.endswith(("_answer", "_name")))


def broken(place: str | None) -> ModuleType:
    """One that fails there, None for one that works."""

    plugin_id = f"broken_{place}"
    module = ModuleType(f"{plugin_id}_module")
    module.__dict__.update(ID=plugin_id, FAILS_AT=place)
    exec(compile(_SOURCE, f"<{plugin_id}>", "exec"), module.__dict__)
    return module
