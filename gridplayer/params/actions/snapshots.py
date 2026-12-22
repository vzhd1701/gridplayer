"""Snapshots of the playlist."""

from types import MappingProxyType

from gridplayer.utils import later

SNAPSHOTS_ACTIONS = MappingProxyType(
    {
        "snapshots.save.0": {
            "title": later.fill("{} (0)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+0",
            "func": ("save_snapshot", 0),
        },
        "snapshots.save.1": {
            "title": later.fill("{} (1)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+1",
            "func": ("save_snapshot", 1),
        },
        "snapshots.save.2": {
            "title": later.fill("{} (2)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+2",
            "func": ("save_snapshot", 2),
        },
        "snapshots.save.3": {
            "title": later.fill("{} (3)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+3",
            "func": ("save_snapshot", 3),
        },
        "snapshots.save.4": {
            "title": later.fill("{} (4)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+4",
            "func": ("save_snapshot", 4),
        },
        "snapshots.save.5": {
            "title": later.fill("{} (5)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+5",
            "func": ("save_snapshot", 5),
        },
        "snapshots.save.6": {
            "title": later.fill("{} (6)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+6",
            "func": ("save_snapshot", 6),
        },
        "snapshots.save.7": {
            "title": later.fill("{} (7)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+7",
            "func": ("save_snapshot", 7),
        },
        "snapshots.save.8": {
            "title": later.fill("{} (8)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+8",
            "func": ("save_snapshot", 8),
        },
        "snapshots.save.9": {
            "title": later.fill("{} (9)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+9",
            "func": ("save_snapshot", 9),
        },
        "snapshots.delete.0": {
            "title": later.fill(
                "{} (0)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 0),
            "show_if": ("is_snapshot_exists", 0),
        },
        "snapshots.delete.1": {
            "title": later.fill(
                "{} (1)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 1),
            "show_if": ("is_snapshot_exists", 1),
        },
        "snapshots.delete.2": {
            "title": later.fill(
                "{} (2)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 2),
            "show_if": ("is_snapshot_exists", 2),
        },
        "snapshots.delete.3": {
            "title": later.fill(
                "{} (3)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 3),
            "show_if": ("is_snapshot_exists", 3),
        },
        "snapshots.delete.4": {
            "title": later.fill(
                "{} (4)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 4),
            "show_if": ("is_snapshot_exists", 4),
        },
        "snapshots.delete.5": {
            "title": later.fill(
                "{} (5)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 5),
            "show_if": ("is_snapshot_exists", 5),
        },
        "snapshots.delete.6": {
            "title": later.fill(
                "{} (6)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 6),
            "show_if": ("is_snapshot_exists", 6),
        },
        "snapshots.delete.7": {
            "title": later.fill(
                "{} (7)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 7),
            "show_if": ("is_snapshot_exists", 7),
        },
        "snapshots.delete.8": {
            "title": later.fill(
                "{} (8)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 8),
            "show_if": ("is_snapshot_exists", 8),
        },
        "snapshots.delete.9": {
            "title": later.fill(
                "{} (9)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("delete_snapshot", 9),
            "show_if": ("is_snapshot_exists", 9),
        },
        "snapshots.load.0": {
            "title": later.fill("{} (0)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+0",
            "func": ("load_snapshot", 0),
            "show_if": ("is_snapshot_exists", 0),
        },
        "snapshots.load.1": {
            "title": later.fill("{} (1)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+1",
            "func": ("load_snapshot", 1),
            "show_if": ("is_snapshot_exists", 1),
        },
        "snapshots.load.2": {
            "title": later.fill("{} (2)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+2",
            "func": ("load_snapshot", 2),
            "show_if": ("is_snapshot_exists", 2),
        },
        "snapshots.load.3": {
            "title": later.fill("{} (3)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+3",
            "func": ("load_snapshot", 3),
            "show_if": ("is_snapshot_exists", 3),
        },
        "snapshots.load.4": {
            "title": later.fill("{} (4)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+4",
            "func": ("load_snapshot", 4),
            "show_if": ("is_snapshot_exists", 4),
        },
        "snapshots.load.5": {
            "title": later.fill("{} (5)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+5",
            "func": ("load_snapshot", 5),
            "show_if": ("is_snapshot_exists", 5),
        },
        "snapshots.load.6": {
            "title": later.fill("{} (6)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+6",
            "func": ("load_snapshot", 6),
            "show_if": ("is_snapshot_exists", 6),
        },
        "snapshots.load.7": {
            "title": later.fill("{} (7)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+7",
            "func": ("load_snapshot", 7),
            "show_if": ("is_snapshot_exists", 7),
        },
        "snapshots.load.8": {
            "title": later.fill("{} (8)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+8",
            "func": ("load_snapshot", 8),
            "show_if": ("is_snapshot_exists", 8),
        },
        "snapshots.load.9": {
            "title": later.fill("{} (9)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+9",
            "func": ("load_snapshot", 9),
            "show_if": ("is_snapshot_exists", 9),
        },
    }
)
