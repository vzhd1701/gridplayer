"""Texts for tables made as their module is imported, when the app may not
have its translator yet: each is translated as it is shown, by `shown()`.

pylupdate6 goes by the name of a call, so it takes the text out of
`later.translate("Context", "Text")` as it does out of `translate`: write it
out whole there too, with a note above it where it needs one.
"""

from collections.abc import Callable, Hashable, Mapping
from functools import partial

from gridplayer.utils import qt

# a text as it is, or one to be translated once shown
Text = str | Callable[[], str]


def translate(
    context: str, text: str, disambiguation: str | None = None
) -> Callable[[], str]:
    return partial(qt.translate, context, text, disambiguation)


def choice(names: Callable[[], Mapping], key: Hashable) -> Callable[[], str]:
    """The name of one of a setting's choices, as `names` gives them."""

    return lambda: names()[key]


def fill(template: str, text: Text) -> Callable[[], str]:
    """A text set into another that isn't translated, at its `{}`."""

    return lambda: template.format(shown(text))


def shown(text: Text) -> str:
    return text if isinstance(text, str) else text()
