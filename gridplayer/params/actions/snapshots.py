"""Snapshots of the playlist."""

from types import MappingProxyType

from gridplayer.utils import later

SNAPSHOTS_ACTIONS = MappingProxyType(
    {
        "Save Snapshot (0)": {
            "title": later.fill("{} (0)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+0",
            "func": ("save_snapshot", 0),
        },
        "Save Snapshot (1)": {
            "title": later.fill("{} (1)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+1",
            "func": ("save_snapshot", 1),
        },
        "Save Snapshot (2)": {
            "title": later.fill("{} (2)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+2",
            "func": ("save_snapshot", 2),
        },
        "Save Snapshot (3)": {
            "title": later.fill("{} (3)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+3",
            "func": ("save_snapshot", 3),
        },
        "Save Snapshot (4)": {
            "title": later.fill("{} (4)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+4",
            "func": ("save_snapshot", 4),
        },
        "Save Snapshot (5)": {
            "title": later.fill("{} (5)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+5",
            "func": ("save_snapshot", 5),
        },
        "Save Snapshot (6)": {
            "title": later.fill("{} (6)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+6",
            "func": ("save_snapshot", 6),
        },
        "Save Snapshot (7)": {
            "title": later.fill("{} (7)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+7",
            "func": ("save_snapshot", 7),
        },
        "Save Snapshot (8)": {
            "title": later.fill("{} (8)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+8",
            "func": ("save_snapshot", 8),
        },
        "Save Snapshot (9)": {
            "title": later.fill("{} (9)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+9",
            "func": ("save_snapshot", 9),
        },
        "Delete Snapshot (0)": {
            "title": later.fill(
                "{} (0)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 0),
            "show_if": ("is_snapshot_exists", 0),
        },
        "Delete Snapshot (1)": {
            "title": later.fill(
                "{} (1)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 1),
            "show_if": ("is_snapshot_exists", 1),
        },
        "Delete Snapshot (2)": {
            "title": later.fill(
                "{} (2)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 2),
            "show_if": ("is_snapshot_exists", 2),
        },
        "Delete Snapshot (3)": {
            "title": later.fill(
                "{} (3)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 3),
            "show_if": ("is_snapshot_exists", 3),
        },
        "Delete Snapshot (4)": {
            "title": later.fill(
                "{} (4)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 4),
            "show_if": ("is_snapshot_exists", 4),
        },
        "Delete Snapshot (5)": {
            "title": later.fill(
                "{} (5)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 5),
            "show_if": ("is_snapshot_exists", 5),
        },
        "Delete Snapshot (6)": {
            "title": later.fill(
                "{} (6)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 6),
            "show_if": ("is_snapshot_exists", 6),
        },
        "Delete Snapshot (7)": {
            "title": later.fill(
                "{} (7)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 7),
            "show_if": ("is_snapshot_exists", 7),
        },
        "Delete Snapshot (8)": {
            "title": later.fill(
                "{} (8)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 8),
            "show_if": ("is_snapshot_exists", 8),
        },
        "Delete Snapshot (9)": {
            "title": later.fill(
                "{} (9)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 9),
            "show_if": ("is_snapshot_exists", 9),
        },
        "Load Snapshot (0)": {
            "title": later.fill("{} (0)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+0",
            "func": ("load_snapshot", 0),
            "show_if": ("is_snapshot_exists", 0),
        },
        "Load Snapshot (1)": {
            "title": later.fill("{} (1)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+1",
            "func": ("load_snapshot", 1),
            "show_if": ("is_snapshot_exists", 1),
        },
        "Load Snapshot (2)": {
            "title": later.fill("{} (2)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+2",
            "func": ("load_snapshot", 2),
            "show_if": ("is_snapshot_exists", 2),
        },
        "Load Snapshot (3)": {
            "title": later.fill("{} (3)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+3",
            "func": ("load_snapshot", 3),
            "show_if": ("is_snapshot_exists", 3),
        },
        "Load Snapshot (4)": {
            "title": later.fill("{} (4)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+4",
            "func": ("load_snapshot", 4),
            "show_if": ("is_snapshot_exists", 4),
        },
        "Load Snapshot (5)": {
            "title": later.fill("{} (5)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+5",
            "func": ("load_snapshot", 5),
            "show_if": ("is_snapshot_exists", 5),
        },
        "Load Snapshot (6)": {
            "title": later.fill("{} (6)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+6",
            "func": ("load_snapshot", 6),
            "show_if": ("is_snapshot_exists", 6),
        },
        "Load Snapshot (7)": {
            "title": later.fill("{} (7)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+7",
            "func": ("load_snapshot", 7),
            "show_if": ("is_snapshot_exists", 7),
        },
        "Load Snapshot (8)": {
            "title": later.fill("{} (8)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+8",
            "func": ("load_snapshot", 8),
            "show_if": ("is_snapshot_exists", 8),
        },
        "Load Snapshot (9)": {
            "title": later.fill("{} (9)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+9",
            "func": ("load_snapshot", 9),
            "show_if": ("is_snapshot_exists", 9),
        },
    }
)
