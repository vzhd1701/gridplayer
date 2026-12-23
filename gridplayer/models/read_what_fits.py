"""Reading what was saved by hand or by a newer version.

A model turns everything down for one value it can't read. A playlist is more
than one value: that one is left out, for its default, and the rest is read.
"""

import logging
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

_ModelT = TypeVar("_ModelT", bound=BaseModel)


class LeftOut(list[str]):
    """The names of what was left out, for the viewer to be told."""

    def add(self, name: str, reason: object) -> None:
        self.append(name)
        said = " ".join(str(reason).split())
        logging.getLogger("Playlist").warning(
            f"Left out, can't be read: {name} ({said})"
        )


def read_what_fits(
    model: type[_ModelT],
    data: dict,
    left_out: LeftOut,
    name: str = "",
    needed: tuple[str, ...] = (),
    is_whole: bool = False,
) -> _ModelT:
    """The model from `data`, what in it can't be read left out: taken out of
    `data` itself, as the model's own changes to old keys are made there.

    Raises what the model does where nothing can be left out, or where it is
    one of the fields `needed`. With `is_whole`, a field goes whole for one
    thing wrong in it. All of `data` is read again for each thing left out:
    what holds many things of a kind has each read on its own.
    """

    while True:
        try:
            return model.model_validate(data)
        except ValidationError as e:
            # one at a time: a list's items change places as one goes
            error = e.errors(include_url=False, include_context=False)[0]
            place = error["loc"][:1] if is_whole else error["loc"]

            if place and place[0] in needed:
                raise

            found = _take_out(data, place)
            if not found:
                raise

            left_out.add(".".join(filter(None, (name, *found))), error["msg"])


def _take_out(data: dict, place: tuple[int | str, ...]) -> list[str]:
    """Take out what is there, or what lacks it: the last of `place` found.
    Where it was; nothing for nothing found."""

    owner: Any = None
    node: Any = data
    found: list[int | str] = []

    for key in place:
        # what isn't a key is the model's own word, as which of a union
        if not (
            key in node
            if isinstance(node, dict)
            else isinstance(node, list) and isinstance(key, int) and key < len(node)
        ):
            break
        owner, node = node, node[key]
        found.append(key)

    if found:
        del owner[found[-1]]

    # with nothing of a list read, it is no list of none: "show no parts"
    if owner == [] and len(found) > 1:
        return _take_out(data, tuple(found[:-1]))

    return [str(key) for key in found]
