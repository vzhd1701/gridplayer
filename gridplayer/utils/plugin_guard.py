"""A plugin that fails is switched off, and the app goes on.

Every method of a plugin's classes is guarded as the plugin is added
(`Guard.guarded`): called by the app or by Qt, what it raises stops there, the
plugin is off till the app is restarted, and whoever called gets what a plugin
that does nothing would give. What it answers is checked there too, by who adds
the class: a wrong answer would otherwise raise in the app's own code. Called by
the plugin itself it goes as written, so that its own `try` still works.

One method may be the last (`Guard.guarded`): a manager's `stop`, called of one
that is off too, for it to let go of what it holds.

What the guard isn't around (a lambda on a timer, a dialog of the plugin's)
reaches `dialogs/excepthook.py`, which asks `blame` before it ends the app.
"""

import inspect
import logging
import sys
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import partial, wraps
from types import FrameType, TracebackType
from typing import Any, TypeVar, cast

from PyQt6.QtCore import QObject, pyqtSignal

from gridplayer.utils import later

_T = TypeVar("_T")

# given an answer, gives it as the app is to have it, or raises
Check = Callable[[Any], Any]


class Failures(QObject):
    # said from any thread, about one more in `untold`
    failed = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()

        # the plugins the viewer is still to be told of
        self.untold: list[Guard] = []

    def add(self, guard: "Guard") -> None:
        self.untold.append(guard)
        self.failed.emit()

    def take(self) -> list["Guard"]:
        untold, self.untold = self.untold, []
        return untold


failures = Failures()

# of every plugin that was loaded or tried to be
_guards: list["Guard"] = []


def failed() -> list["Guard"]:
    return [guard for guard in _guards if guard.is_off]


def blame(error: BaseException, tb: TracebackType | None) -> bool:
    """Whether a plugin had a hand in what was raised, by its traceback: it
    is off then, if it wasn't."""

    for frame, _line in traceback.walk_tb(tb):
        for guard in _guards:
            if guard.is_own(frame) or guard.is_calling(frame):
                guard.fail(error.with_traceback(tb))
                return True

    return False


def is_failed(obj: object) -> bool:
    """Whether what the app made is of a plugin's class, and that plugin is
    off."""

    guard = getattr(type(obj), "_guard", None)
    return guard is not None and guard.is_off


class Guard:
    def __init__(self, plugin_id: str, title: later.Text, package: str) -> None:
        self.id = plugin_id
        self._title = title
        # its code is this module and those under it
        self._package = package
        self._is_own: dict[str, bool] = {}
        self.is_off = False
        # what it raised, as text
        self.error = ""

        _guards.append(self)

    @property
    def title(self) -> str:
        return later.shown(self._title)

    def is_own(self, frame: FrameType) -> bool:
        """Whether code running is the plugin's."""

        module = frame.f_globals.get("__name__", "")
        is_own = self._is_own.get(module)
        if is_own is None:
            is_own = f"{module}.".startswith(f"{self._package}.")
            self._is_own[module] = is_own
        return is_own

    def is_calling(self, frame: FrameType) -> bool:
        """Whether code running is this guard's, with a method of the plugin's:
        one given fewer than it takes fails before any code of its own."""

        return frame.f_globals is globals() and frame.f_locals.get("self") is self

    def fail(self, error: BaseException) -> None:
        if self.is_off:
            return

        self.is_off = True
        self.error = "".join(traceback.format_exception(error))
        logging.getLogger("Plugins").error(
            f"{self.id} failed, it is off until a restart:\n{self.error}"
        )
        failures.add(self)

    def wrap(
        self,
        func: Callable,
        otherwise: Callable | None = None,
        check: Check | None = None,
        is_qts: bool = False,
        is_last: bool = False,
    ) -> Callable:
        """A function of the plugin's, for the app to call: `otherwise`, given
        the same, is what it gets of one that is off, None by default.

        is_qts: one that Qt calls, guarded always: some events it sends from
        inside a call of the plugin's own, a timer made by it for one.
        is_last: one called of a plugin that is off too."""

        most = _positional_count(func)

        def guarded(*args: Any, **kwargs: Any) -> Any:
            # Qt gives a slot only as many as it takes, which it can't tell of
            # this one; the plugin's own signals come as if called by it
            args = args[:most]

            # none when Qt calls it on a thread of its own
            caller = None if is_qts else sys._getframe().f_back
            if caller is not None and self.is_own(caller):
                return func(*args, **kwargs)

            if is_last and self.is_off:
                self._call_last(func, *args, **kwargs)
            elif not self.is_off:
                try:
                    given = func(*args, **kwargs)
                    if check is not None and not self.is_off:
                        given = check(given)
                except Exception as e:
                    self.fail(e)

                # off by now too if what it called failed
                if not self.is_off:
                    return given

            return None if otherwise is None else otherwise(*args, **kwargs)

        return wraps(func)(guarded) if inspect.isfunction(func) else guarded

    def _call_last(self, func: Callable, *args: Any, **kwargs: Any) -> None:
        try:
            func(*args, **kwargs)
        except Exception:
            # it failed already, and may not have got as far as it lets go of
            logging.getLogger("Plugins").warning(
                f"{self.id} couldn't let go of all it held", exc_info=True
            )

    def guarded(
        self,
        cls: type[_T],
        base: type,
        tables: Mapping[str, Sequence[str]] | None = None,
        checks: Mapping[str, Check] | None = None,
        item_checks: Mapping[str, Callable[[Any, Any], Any]] | None = None,
        last: str | None = None,
    ) -> type[_T]:
        """A class of the plugin's, made from one of the app's (`base`), with
        every method guarded: one that is off does as the app's own would.

        tables: the properties giving a dict of functions, and the names in
        each, there also once it is off.
        checks: of what a method answers, by its name.
        item_checks: of what a table's functions answer, by the table, given
        the object too.
        last: the method that is called of one that is off too."""

        members = {}
        tables, checks, item_checks = tables or {}, checks or {}, item_checks or {}

        for name, attr in self._own_members(cls, base):
            otherwise = _done_by(base, name)

            if name == "__init__" and inspect.isfunction(attr):
                members[name] = self._init(attr, base)
            elif isinstance(attr, property) and attr.fget is not None:
                members[name] = (
                    self._table(
                        attr.fget,
                        tables[name],
                        # what fills a menu gives a list
                        nothing=list if name == "menus" else None,
                        check=item_checks.get(name),
                    )
                    if name in tables
                    # one of the plugin's that is set, it sets itself
                    else property(
                        self.wrap(attr.fget, otherwise, checks.get(name)), attr.fset
                    )
                )
            elif inspect.isfunction(attr) and not name.startswith("__"):
                is_qts = callable(getattr(QObject, name, None))
                members[name] = self.wrap(
                    attr, otherwise, checks.get(name), is_qts, is_last=name == last
                )

        made = type(cls)(
            cls.__name__,
            (cls,),
            {
                "__module__": cls.__module__,
                "__qualname__": cls.__qualname__,
                "__doc__": cls.__doc__,
                "_guard": self,
                **members,
            },
        )
        return cast("type[_T]", made)

    def _own_members(self, cls: type, base: type) -> Iterator[tuple[str, object]]:
        """What the plugin wrote of the class, the last word on each name."""

        seen = set()

        for klass in cls.__mro__:
            if klass is base:
                return
            for name, attr in vars(klass).items():
                if name not in seen:
                    seen.add(name)
                    yield name, attr

    def _init(self, init: Callable, base: type) -> Callable:
        def otherwise(obj: object, *args: Any, **kwargs: Any) -> None:
            # a manager that got as far as the app's own part needs no more,
            # and Qt's objects can't be made twice
            if "_app" not in vars(obj):
                base.__init__(obj, *args, **kwargs)

        return self.wrap(init, otherwise)

    def _table(
        self,
        get: Callable,
        names: Sequence[str],
        nothing: Callable | None,
        check: Callable[[Any, Any], Any] | None,
    ) -> property:
        def off(*_args: Any, **_kwargs: Any) -> Any:
            return None if nothing is None else nothing()

        def checked(table: Mapping[str, object]) -> Mapping[str, object]:
            wrong = [name for name in names if not callable(table.get(name))]
            if wrong:
                raise TypeError(f"No function given for {', '.join(wrong)}")
            return table

        table_of = self.wrap(get, lambda _obj: dict.fromkeys(names, off), checked)

        return property(
            lambda obj: {
                key: self.wrap(
                    func, off, None if check is None else partial(check, obj)
                )
                for key, func in table_of(obj).items()
            }
        )


def _positional_count(func: Callable) -> int | None:
    """How many arguments a function can be given by position, None for any."""

    try:
        params = inspect.signature(func).parameters.values()
    except (TypeError, ValueError):
        return None

    if any(p.kind is p.VAR_POSITIONAL for p in params):
        return None

    return sum(p.kind in {p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD} for p in params)


def _done_by(base: type, name: str) -> Callable | None:
    """What the app's own class does by that name, if anything."""

    attr = getattr(base, name, None)
    if isinstance(attr, property):
        return attr.fget
    # Qt's own methods too: it takes no None from an `event`
    return attr if callable(attr) and not isinstance(attr, pyqtSignal) else None
