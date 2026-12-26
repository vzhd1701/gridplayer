import re
from collections.abc import Callable, Sequence
from copy import copy
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path


class Applies(Enum):
    """When a change of a setting made in the Settings window takes effect."""

    # read as it is needed, or its manager is told (`on_settings`)
    AT_ONCE = auto()
    # in the videos opened from then on; those open keep what they have
    NEW_VIDEOS = auto()
    # once the videos are opened again, which the window's closing does
    RELOAD = auto()
    # after a restart, which the viewer is told of
    RESTART = auto()
    # as the app starts, with nothing said: it is about how it starts
    NEXT_START = auto()


@dataclass(frozen=True)
class When:
    """Met while another field of the same form, named by key, has one of the
    values; by default, while that checkbox is ticked."""

    key: str
    values: tuple = (True,)

    @property
    def rules(self) -> tuple["When", ...]:
        return (self,)


@dataclass(frozen=True)
class AnyOf:
    """Met while any of these is: for a field that each of two others lets be
    there by itself."""

    rules: tuple[When, ...]


@dataclass(frozen=True, kw_only=True)
class SettingField:
    """What every field has; the subclasses say how it is edited."""

    settings_key: str
    applies: Applies = Applies.AT_ONCE
    label: str = ""
    enabled_when: When | AnyOf | None = None
    # hidden, it is off as well
    shown_when: When | AnyOf | None = None
    # while met, it shows forced_value, greyed out; its own value is kept
    # meanwhile, saved and reset as its own, and shown again once not met
    forced_when: When | AnyOf | None = None
    forced_value: object = True
    # or what works it out, called when the form is built; None for none
    tooltip: str | Callable[[], str | None] | None = None
    # said under the row, in grey: what it is, for one a tooltip would hide
    note: str | None = None
    # said in grey beside the label: who made it. HTML, for a link in it
    byline: str | None = None
    # the theme's name for an icon at the left of the row
    icon: str | None = None
    # a colour shown before the label, for what is known by its colour
    swatch: str | None = None
    # where the player can't use it at all: left out of sight, and never saved
    shown_if: Callable[[], bool] | None = None
    # why it can't be changed on this system, or None when it can: greyed out
    # with the reason for a tooltip (an empty one gives none), never saved
    unavailable: Callable[[], str | None] | None = None
    # the reason said under the row too, for one whose sub-options go out
    # of sight with it
    note_unavailable: bool = False
    # what is shown for a stored value that can't be shown as it is;
    # the draft preserves the original until an edit or reset
    to_editor: Callable | None = None


@dataclass(frozen=True, kw_only=True)
class CheckboxField(SettingField):
    pass


@dataclass(frozen=True, kw_only=True)
class ComboField(SettingField):
    # value -> text, called when the form is built so the texts are translated
    choices: Callable[[], dict]
    # shown side by side as a row of buttons, for two to four short choices
    buttons: bool = False
    # value -> why it can't be picked here: listed, greyed out with the reason
    unavailable_choices: Callable[[], dict] | None = None


@dataclass(frozen=True, kw_only=True)
class VideoDriverField(ComboField):
    """One stored value shown as two choices: the decoder, in the combo, and on
    a second line of the row, whether it's multi-process or a single process."""

    processes_label: str
    # is single process -> text
    processes: Callable[[], dict]
    processes_tooltip: str


@dataclass(frozen=True, kw_only=True)
class FlagsField(SettingField):
    """Some of the choices, each on or off."""

    # value -> text, called when the form is built so the texts are translated
    choices: Callable[[], dict]
    # what those on are kept as, made from a frozenset of them
    value_type: Callable[[frozenset], object]


@dataclass(frozen=True, kw_only=True)
class TextField(SettingField):
    placeholder: str | None = None
    # an empty one is saved as the default, for a value that can't be empty
    blank_is_default: bool = False


@dataclass(frozen=True, kw_only=True)
class PathField(TextField):
    """A folder, typed or picked."""

    browse_title: str
    # where picking starts for what is typed, by default what is typed
    start_dir: Callable[[str], Path] | None = None


TEXTS_SEPARATOR = ", "


def split_texts(value: str) -> list[str]:
    """A TextListField's value, or what was typed or pasted in it."""

    return [text for text in re.split(r"[\s,;]+", value) if text]


@dataclass(frozen=True, kw_only=True)
class TextListField(SettingField):
    """Short texts with no spaces or commas in them, one to a row; kept as one
    text, with commas between."""

    # what is typed, as it is to be kept
    clean: Callable[[str], str] = str.strip
    # one that isn't is marked, with a word on what's wrong
    is_right: Callable[[str], bool] = bool
    wrong: str = ""


@dataclass(frozen=True, kw_only=True)
class _NumberField(SettingField):
    # shown in place of the lowest value, for when that one means something else
    special_text: str | None = None
    suffix: str | None = None
    # the number shown for 1 stored: 100 for a fraction shown in percent;
    # minimum and maximum are as shown
    scale: int = 1


@dataclass(frozen=True, kw_only=True)
class SpinField(_NumberField):
    minimum: int = 0
    maximum: int
    # what the arrows add; any value can still be typed
    step: int = 1


@dataclass(frozen=True, kw_only=True)
class FloatSpinField(_NumberField):
    minimum: float = 0
    maximum: float
    decimals: int
    step: float = 0.1


@dataclass(frozen=True, kw_only=True)
class CropField(SettingField):
    pass


@dataclass(frozen=True, kw_only=True)
class ColorField(SettingField):
    pass


@dataclass(frozen=True, kw_only=True)
class LanguageField(SettingField):
    """The language list, the page to itself."""


@dataclass(frozen=True, kw_only=True)
class KeymapField(SettingField):
    """The shortcut editor, the page to itself."""


@dataclass(frozen=True, kw_only=True)
class ResolverPatternsField(SettingField):
    """The table of which resolver opens which links."""


# The layout. A layout is a tuple of items: a setting's key, a field, or one
# of these. Written the way gridplayer.params.menu writes a menu, so that
# reading it is reading the page.


class _Node:
    def __init__(self, *items: object) -> None:
        self.items = items

    def __repr__(self) -> str:
        return f"{type(self).__name__}{self.items!r}"


class Section(_Node):
    """Items under a heading."""

    def __init__(self, title: str, *items: object) -> None:
        super().__init__(*items)
        self.title = title


class Row(_Node):
    """Fields on one line: the first one's label (or checkbox) where the
    labels go, the rest after it."""


class Indented(_Node):
    """Items that belong to the one above them."""


class Note:
    """Something said on the page; links in it open."""

    def __init__(self, text: str) -> None:
        self.text = text


class Slot:
    """Whatever the dialog puts here: a button, a list, anything that isn't
    a setting. The dialog is handed the name and gives the widget."""

    def __init__(
        self,
        name: str,
        fills: bool = False,
        label: str | None = None,
        under_card: bool = False,
        before_field: bool = False,
        wide: bool = False,
    ) -> None:
        self.name = name
        # the row's width, ending where the fields do, rather than on the
        # left with the labels
        self.wide = wide
        # between the label of the field after it in the row and the field
        self.before_field = before_field
        # out of the card it would go in, under it, which goes on after it
        self.under_card = under_card
        # takes what the page has left, as a list or a table does
        self.fills = fills
        # where the labels go, as a field's: what the dialog gives goes on
        # the right then, with the fields
        self.label = label


class Info:
    """Something told on a row of its own: a name, and in grey, where a field
    would be, what there is to say of it."""

    def __init__(self, label: str, text: str, icon: str | None = None) -> None:
        self.label = label
        self.text = text
        # the theme's name for an icon at the left of the row
        self.icon = icon


@dataclass(frozen=True)
class InMenu:
    """An item of the menu, as it is told of in the Settings window."""

    # its title, after those of the submenus it is in
    path: str
    # the theme's name for it
    icon: str | None
    # None for one that can't have any
    shortcuts: tuple[str, ...] | None


class Page(_Node):
    """An entry in the settings index, and what it opens."""

    def __init__(
        self,
        page_id: str,
        title: str,
        *items: object,
        note: str | None = None,
        scroll: bool = True,
        icon: str | None = None,
    ) -> None:
        super().__init__(*items)
        self.id = page_id
        self.title = title
        # the theme's name for the icon beside the title, in the index too
        self.icon = icon
        # at the top, true of the whole page rather than of any one row
        self.note = note
        # a page that fills itself (a list, a table) has nothing to scroll
        self.scroll = scroll
        # the pages opened from a row of this one, by the setting on it, and
        # not in the index: the plugins'
        self.inner: dict[str, Page] = {}
        # what the setting on a row adds to the menu, looked up as the window
        # opens: a plugin's switch
        self.in_menu: dict[str, Callable[[], Sequence[InMenu]]] = {}

    def with_items(self, *more: object) -> "Page":
        """One like it, with more under what it has."""

        page = copy(self)
        page.items = (*self.items, *more)
        return page


class Group:
    """A heading in the settings index, and the pages under it."""

    def __init__(self, title: str, *pages: Page) -> None:
        self.title = title
        self.pages = pages
