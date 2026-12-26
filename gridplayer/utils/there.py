from typing import TypeVar

ThingT = TypeVar("ThingT")


def there(thing: ThingT | None, name: str) -> ThingT:
    """What is there by the time it's asked for, or an error that says it isn't:
    `name` as in "The video has no surface"."""

    if thing is None:
        raise RuntimeError(f"{name}, not yet or no longer")

    return thing
