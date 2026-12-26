"""The tree of actions and their shortcuts, as the items of a model: filled from
``params.menu`` / ``params.actions``, and found again in it."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QStandardItem, QStandardItemModel

from gridplayer.params import env
from gridplayer.params.action_ids import old_name_of
from gridplayer.params.actions import ACTIONS, icon_of, title_of
from gridplayer.params.gestures import GESTURES, GestureKind, gesture_title
from gridplayer.params.keymap import default_shortcuts
from gridplayer.params.menu import SECTIONS, SUBMENUS
from gridplayer.utils import later
from gridplayer.utils.qt import translate

DATA_ACTION_ID = Qt.ItemDataRole.UserRole + 10
DATA_SHORTCUTS = Qt.ItemDataRole.UserRole + 11  # list[str]
DATA_DEFAULT_SHORTCUTS = Qt.ItemDataRole.UserRole + 12  # list[str]
DATA_IS_MODIFIED = Qt.ItemDataRole.UserRole + 13
DATA_IS_ACTION = Qt.ItemDataRole.UserRole + 14
DATA_PATH = Qt.ItemDataRole.UserRole + 15  # list[str] breadcrumb titles
DATA_EXPANDED = Qt.ItemDataRole.UserRole + 16
DATA_SEARCH_TEXT = Qt.ItemDataRole.UserRole + 17
DATA_HAS_MODIFIED_CHILD = Qt.ItemDataRole.UserRole + 18
# what a row is set to: an action's shortcuts, a gesture's drags, or the key
# held through a drop, see GestureKind; None for an action
DATA_KIND = Qt.ItemDataRole.UserRole + 19

SECTION_TITLES = {
    "video_active": translate("Keymap", "Single video"),
    "video_all": translate("Keymap", "All videos"),
    "playlist": translate("Keymap", "Playlist"),
    "program": translate("Keymap", "Program"),
}

GESTURES_TITLE = translate("Keymap", "Mouse drag")
GESTURES_ICON = "mouse-drag"

# Same theme icons as menu "Video", "[ALL]", "Playlist Settings", and "Settings"
SECTION_ICONS = {
    "video_active": "video",
    "video_all": "all",
    "playlist": "playlist-settings",
    "program": "settings",
}


def _default_shortcuts(action: dict) -> list[str]:
    return default_shortcuts(action)


def format_shortcuts(shortcuts: list[str] | None) -> str:
    if not shortcuts:
        return ""
    return ", ".join(shortcuts)


def path_txt(path: list[str], action_title: str) -> str:
    """e.g. «Play / Pause» in Single video > Audio"""
    if path:
        location = " > ".join(path)
        #: action is an action's name; path is the menu it is in, as "Single video >
        #: Audio"
        return translate("Keymap", "«{action}» in {path}").format(
            action=action_title, path=location
        )
    return translate("Keymap", "«{action}»").format(action=action_title)


def search_blob(path: list[str], title: str, *extra: str) -> str:
    parts = [*path, title, *extra]
    return " ".join(p for p in parts if p)


def search_name(action_id: str) -> str:
    """The English name an action is found by too, whatever the language: a
    step's "+5s", which its title doesn't say. Never its id, whose domain
    would be found in all of a domain's."""

    if action_id in GESTURES:
        return action_id

    return old_name_of(action_id) or ""


def _set_folder_item(
    item: QStandardItem, title: str, path: list[str], icon: str | None
) -> None:
    item.setText(title)
    item.setIcon(QIcon.fromTheme(icon or "empty"))
    item.setEditable(False)
    item.setData(False, DATA_IS_ACTION)
    item.setData(path, DATA_PATH)
    item.setData(search_blob(path, title), DATA_SEARCH_TEXT)
    item.setData(False, DATA_IS_MODIFIED)
    item.setData(False, DATA_HAS_MODIFIED_CHILD)


def _set_action_item(
    item: QStandardItem,
    action_id: str,
    action: dict,
    path: list[str],
    shortcuts: list[str] | None = None,
) -> None:
    _set_binding_item(
        item,
        action_id,
        title=title_of(action),
        icon=icon_of(action),
        defaults=_default_shortcuts(action),
        path=path,
        shortcuts=shortcuts,
    )


def _set_gesture_item(
    item: QStandardItem,
    gesture_id: str,
    path: list[str],
    shortcuts: list[str] | None = None,
) -> None:
    gesture = GESTURES[gesture_id]

    _set_binding_item(
        item,
        gesture_id,
        title=gesture_title(gesture_id),
        icon=gesture.icon,
        defaults=list(gesture.keys),
        path=path,
        # shown for what it is, whatever the settings say
        shortcuts=None if gesture.kind is GestureKind.FIXED else shortcuts,
        kind=gesture.kind,
    )

    # greyed, to say there is nothing to set
    item.setEnabled(gesture.kind is not GestureKind.FIXED)


def _set_binding_item(
    item: QStandardItem,
    action_id: str,
    *,
    title: str,
    icon: str | None,
    defaults: list[str],
    path: list[str],
    shortcuts: list[str] | None,
    kind: GestureKind | None = None,
) -> None:
    current = list(defaults if shortcuts is None else shortcuts)
    is_modified = current != defaults

    item.setText(title)
    item.setIcon(QIcon.fromTheme(icon or "empty"))
    item.setEditable(False)
    item.setData(action_id, DATA_ACTION_ID)
    item.setData(kind, DATA_KIND)
    item.setData(current, DATA_SHORTCUTS)
    item.setData(defaults, DATA_DEFAULT_SHORTCUTS)
    item.setData(is_modified, DATA_IS_MODIFIED)
    item.setData(True, DATA_IS_ACTION)
    item.setData(path, DATA_PATH)
    item.setData(
        search_blob(
            path,
            title,
            search_name(action_id),
            format_shortcuts(current),
            format_shortcuts(defaults),
        ),
        DATA_SEARCH_TEXT,
    )
    item.setToolTip(action_tooltip(title, path, current, defaults, action_id))
    apply_modified_font(item, is_modified)


def action_tooltip(
    title: str,
    path: list[str],
    current: list[str],
    defaults: list[str],
    action_id: str | None = None,
) -> str:
    lines = [path_txt(path, title)]
    lines.append(
        #: tooltip of an action: its shortcuts now; keys is as "Ctrl+P, F5"
        translate("Keymap", "Current: {keys}").format(
            #: no shortcut set
            keys=format_shortcuts(current) or translate("Keymap", "(none)")
        )
    )
    lines.append(
        #: tooltip of an action: its shortcuts as they come; keys is as "Ctrl+P, F5"
        translate("Keymap", "Default: {keys}").format(
            #: no shortcut set
            keys=format_shortcuts(defaults) or translate("Keymap", "(none)")
        )
    )

    note = _gesture_note(action_id)
    if note:
        lines.extend(("", note))

    return "\n".join(lines)


def _gesture_note(action_id: str | None) -> str | None:
    gesture = GESTURES.get(action_id) if action_id else None

    if gesture is None:
        return None

    if gesture.kind is GestureKind.FIXED:
        return translate(
            "Keymap",
            "Always a plain drag with the left button: hold the key set for"
            " switching the drop action to drop the other way.",
        )

    if gesture.kind is GestureKind.HOLD:
        note = translate(
            "Keymap",
            "Held while a video or a file is dropped, it drops the other way"
            " (see Drag-n-Drop in the settings).",
        )

        if env.IS_LINUX:
            gnome_note = translate(
                "Keymap",
                "On GNOME, dropping files from the file manager only honors"
                " Shift. Ctrl and Alt still work when dragging videos inside"
                " the player.",
            )
            note = f"{note}\n{gnome_note}"

        return note

    return translate(
        "Keymap",
        "Pressed with the keys held, then moved. A press that is not moved"
        " is still a click for the shortcuts.",
    )


def apply_modified_font(item: QStandardItem, modified: bool) -> None:
    font = item.font()
    font.setBold(modified)
    item.setFont(font)
    item.setData(None, Qt.ItemDataRole.ForegroundRole)


def fill_keymap_model(
    model: QStandardItemModel,
    bindings: dict[str, list[str]] | None = None,
) -> None:
    """Populate model from SECTIONS / ACTIONS, and GESTURES after them.

    ``bindings`` maps action_id -> list of shortcut strings. When omitted,
    defaults from ACTIONS are used.
    """
    model.clear()
    bindings = bindings or {}

    for section_id, section_items in SECTIONS.items():
        section_title = SECTION_TITLES.get(section_id, section_id)
        section_root = QStandardItem()
        _set_folder_item(
            section_root,
            section_title,
            [section_title],
            SECTION_ICONS.get(section_id),
        )
        model.appendRow(section_root)
        _add_tree_items(section_root, section_items, [section_title], bindings)

    gestures_root = QStandardItem()
    _set_folder_item(gestures_root, GESTURES_TITLE, [GESTURES_TITLE], GESTURES_ICON)
    model.appendRow(gestures_root)

    for gesture_id in GESTURES:
        item = QStandardItem()
        _set_gesture_item(
            item, gesture_id, [GESTURES_TITLE], shortcuts=bindings.get(gesture_id)
        )
        gestures_root.appendRow(item)

    refresh_modified_ancestors(model)


def _add_tree_items(
    root: QStandardItem,
    branch_items: Sequence,
    path: list[str],
    bindings: dict[str, list[str]],
) -> None:
    for m_item in branch_items:
        if isinstance(m_item, tuple):
            _add_subtree(m_item, root, path, bindings)
        elif m_item == "---":
            continue  # separators are noise in a shortcut editor
        else:
            action = ACTIONS.get(m_item)
            if (
                not action
                or action.get("menu_generator")
                or not action.get("is_keymapped", True)
            ):
                continue
            item = QStandardItem()
            _set_action_item(
                item,
                m_item,
                action,
                path,
                shortcuts=bindings.get(m_item),
            )
            root.appendRow(item)


def _add_subtree(
    subtree: tuple,
    root: QStandardItem,
    path: list[str],
    bindings: dict[str, list[str]],
) -> None:
    sub = SUBMENUS[subtree[0]]
    sub_items = subtree[1:]
    sub_title = later.shown(sub["title"])
    sub_path = [*path, sub_title]

    sub_root = QStandardItem()
    _set_folder_item(sub_root, sub_title, sub_path, sub.get("icon"))
    root.appendRow(sub_root)
    _add_tree_items(sub_root, sub_items, sub_path, bindings)


def _children(item: QStandardItem) -> list[QStandardItem]:
    rows = (item.child(row) for row in range(item.rowCount()))
    return [child for child in rows if child is not None]


def refresh_modified_ancestors(model: QStandardItemModel) -> None:
    """Mark folders that contain modified actions; bold their labels."""

    def walk(item: QStandardItem) -> bool:
        if item.data(DATA_IS_ACTION):
            return bool(item.data(DATA_IS_MODIFIED))

        has_modified = False
        for child in _children(item):
            if walk(child):
                has_modified = True

        item.setData(has_modified, DATA_HAS_MODIFIED_CHILD)
        apply_modified_font(item, has_modified)
        return has_modified

    for section in _children(model.invisibleRootItem()):
        walk(section)


def iter_action_items(model: QStandardItemModel) -> Iterator[QStandardItem]:
    def walk(item: QStandardItem) -> Iterator[QStandardItem]:
        if item.data(DATA_IS_ACTION):
            yield item
            return
        for child in _children(item):
            yield from walk(child)

    for section in _children(model.invisibleRootItem()):
        yield from walk(section)


def iter_bound_items(model: QStandardItemModel) -> Iterator[QStandardItem]:
    """The rows that can be set, not one only shown for what it is."""

    for item in iter_action_items(model):
        if item.data(DATA_KIND) is not GestureKind.FIXED:
            yield item


def find_action_item(model: QStandardItemModel, action_id: str) -> QStandardItem | None:
    for item in iter_action_items(model):
        if item.data(DATA_ACTION_ID) == action_id:
            return item
    return None


def find_action_items(model: QStandardItemModel, action_id: str) -> list[QStandardItem]:
    return [
        item
        for item in iter_action_items(model)
        if item.data(DATA_ACTION_ID) == action_id
    ]
