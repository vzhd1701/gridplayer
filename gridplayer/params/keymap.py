"""What each action and mouse gesture is set to: the defaults, and the user's own
over them. How a key or a click is written is in utils/keymap.py."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from gridplayer.models.keymap_overrides import KeymapOverrides
from gridplayer.params.action_ids import GESTURE_DROP_SWITCH
from gridplayer.params.actions import ACTIONS
from gridplayer.params.gestures import (
    GESTURES,
    GestureKind,
)
from gridplayer.settings import Settings
from gridplayer.utils.keymap import (
    HOLD_KEYS,
    MouseButtonSequence,
    drag_problem,
    normalize_shortcuts,
)


def default_shortcuts(action: dict) -> list[str]:
    """Resolve default shortcut list from an ACTIONS entry (`keys` or legacy `key`)."""
    if "keys" in action:
        keys = action["keys"]
        if isinstance(keys, str):
            raw = [keys]
        else:
            raw = [str(k) for k in keys]
    else:
        key = action.get("key")
        if not key:
            return []
        if isinstance(key, (list, tuple)):
            raw = [str(k) for k in key]
        else:
            raw = [str(key)]

    return normalize_shortcuts(raw)


def shares_keys(action_id: str) -> bool:
    """Whether an action can have a key or a click another has too: where it
    does anything, it takes it, and the other has it everywhere else. Two
    such actions cannot share one."""

    return ACTIONS.get(action_id, {}).get("shares_keys", False)


def default_keymap() -> dict[str, list[str]]:
    keymap = {
        action_id: default_shortcuts(action)
        for action_id, action in ACTIONS.items()
        if not action.get("menu_generator")
    }

    keymap.update(_default_gesture_keymap())

    return keymap


def _default_gesture_keymap() -> dict[str, list[str]]:
    return {
        gesture_id: list(gesture.keys)
        for gesture_id, gesture in GESTURES.items()
        if gesture.kind is not GestureKind.FIXED
    }


def _is_drag(shortcut: str) -> bool:
    return (
        MouseButtonSequence.is_mouse_sequence(shortcut)
        and MouseButtonSequence(shortcut).is_drag
    )


def fit_shortcuts(action_id: str, shortcuts: list[str]) -> list[str]:
    """The shortcuts that can be what the action or gesture is set to.

    A drag only to a drag, the key held through a drop only to that, and
    neither to an action: the editor never lets them be, a settings file
    written by hand might.
    """

    shortcuts = normalize_shortcuts(shortcuts)
    gesture = GESTURES.get(action_id)

    if gesture is None:
        return [s for s in shortcuts if s not in HOLD_KEYS and not _is_drag(s)]

    if gesture.kind is GestureKind.DRAG:
        return [s for s in shortcuts if drag_problem(s) is None]

    if gesture.kind is GestureKind.HOLD:
        return [s for s in shortcuts if s in HOLD_KEYS][:1]

    return list(gesture.keys)


def merge_keymap(
    defaults: dict[str, list[str]] | None = None,
    overrides: dict[str, list[str]] | KeymapOverrides | None = None,
) -> dict[str, list[str]]:
    """Full effective map: defaults with sparse overrides applied."""
    defaults = defaults or default_keymap()
    result = {k: list(v) for k, v in defaults.items()}

    if overrides is None:
        return dedupe_keymap(result, defaults)

    for action_id, shortcuts in overrides.items():
        if action_id not in result and action_id not in ACTIONS:
            continue
        result[action_id] = fit_shortcuts(action_id, list(shortcuts))

    return dedupe_keymap(result, defaults)


def gesture_shortcuts(
    gesture_id: str,
    overrides: dict[str, list[str]] | KeymapOverrides | None = None,
) -> list[str]:
    """What a gesture is set to, as the keymap in the settings has it.

    Only the gestures are gone through, not every action: this is asked on
    every press of a mouse button.
    """

    if overrides is None:
        overrides = Settings().get("player/keymap")

    defaults = _default_gesture_keymap()
    gestures = {
        g_id: fit_shortcuts(g_id, list(overrides.get(g_id, keys)))
        for g_id, keys in defaults.items()
    }

    return dedupe_keymap(gestures, defaults).get(gesture_id, [])


def is_gesture_press(gesture_id: str, event: QMouseEvent) -> bool:
    """Whether a press starts a drag the gesture is set to.

    The keys held have to be the very ones of the drag, no more: with one
    drag set to Ctrl and another to Ctrl and Shift, each is only the one.
    """

    # as the drop does: the press may not say, where the window was not
    # focused when it came
    held = QApplication.queryKeyboardModifiers() | event.modifiers()

    try:
        drag = MouseButtonSequence.from_drag_press(event.button(), held)
    except ValueError:
        return False

    return drag.sequence in gesture_shortcuts(gesture_id)


def drop_switch_modifier(
    overrides: dict[str, list[str]] | KeymapOverrides | None = None,
) -> Qt.KeyboardModifier | None:
    """The key held while a video is dropped to drop it the other way."""

    held = gesture_shortcuts(GESTURE_DROP_SWITCH, overrides)

    return HOLD_KEYS[held[0]] if held else None


def dedupe_keymap(
    bindings: dict[str, list[str]],
    defaults: dict[str, list[str]] | None = None,
) -> dict[str, list[str]]:
    """Ensure each shortcut is owned by at most one action.

    When several actions claim the same chord (e.g. reassign then reset
    another action to defaults), keep a single winner:

    1. Prefer an owner where the shortcut is **not** a default for that action
       (explicit user assignment wins over a default restored by reset).
    2. If several such owners exist, or all owners have it as a default, keep
       the first owner in stable ``ACTIONS`` / defaults order and strip the rest.
    """
    defaults = defaults or default_keymap()
    # Normalize so ``u`` / ``U`` are the same chord before ownership is decided
    result = {
        action_id: normalize_shortcuts(list(shortcuts))
        for action_id, shortcuts in bindings.items()
    }
    defaults_norm = {
        action_id: normalize_shortcuts(list(shortcuts))
        for action_id, shortcuts in defaults.items()
    }

    order: list[str] = list(defaults_norm.keys())
    for action_id in result:
        if action_id not in order:
            order.append(action_id)

    owners: dict[tuple[bool, str], list[str]] = {}
    for action_id in order:
        for shortcut in result.get(action_id, []):
            owners.setdefault((shares_keys(action_id), shortcut), []).append(action_id)

    for (_is_shared, shortcut), action_ids in owners.items():
        if len(action_ids) <= 1:
            continue

        non_default_owners = [
            action_id
            for action_id in action_ids
            if shortcut not in defaults_norm.get(action_id, [])
        ]
        if len(non_default_owners) == 1:
            winner = non_default_owners[0]
        elif non_default_owners:
            winner = next(
                action_id for action_id in order if action_id in non_default_owners
            )
        else:
            winner = next(action_id for action_id in order if action_id in action_ids)

        for action_id in action_ids:
            if action_id != winner:
                result[action_id] = [s for s in result[action_id] if s != shortcut]

    return result


def sparse_overrides(
    bindings: dict[str, list[str]],
    defaults: dict[str, list[str]] | None = None,
) -> KeymapOverrides:
    """Keep only actions whose shortcuts differ from defaults.

    Bindings are deduplicated first so one shortcut cannot be saved on two actions.
    """
    defaults = defaults or default_keymap()
    bindings = dedupe_keymap(bindings, defaults)
    overrides = {
        action_id: list(shortcuts)
        for action_id, shortcuts in bindings.items()
        if list(shortcuts) != list(defaults.get(action_id, []))
    }
    return KeymapOverrides(overrides)


def find_duplicate_shortcuts(
    bindings: dict[str, list[str]],
) -> dict[str, list[str]]:
    """shortcut -> [action_ids that use it] for any shortcut used more than
    once, but by an action that shares its keys and one other."""
    owners: dict[tuple[bool, str], list[str]] = {}
    for action_id, shortcuts in bindings.items():
        for sc in normalize_shortcuts(shortcuts):
            owners.setdefault((shares_keys(action_id), sc), []).append(action_id)
    return {sc: ids for (_is_shared, sc), ids in owners.items() if len(ids) > 1}
