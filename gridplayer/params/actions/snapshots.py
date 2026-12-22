"""Snapshots of the playlist."""

from types import MappingProxyType

from gridplayer.utils import later

SNAPSHOTS_ACTIONS = MappingProxyType(
    {
        "snapshots.save.0": {
            "title": later.fill("{} (0)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+0",
            "func": ("snapshots.save", 0),
        },
        "snapshots.save.1": {
            "title": later.fill("{} (1)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+1",
            "func": ("snapshots.save", 1),
        },
        "snapshots.save.2": {
            "title": later.fill("{} (2)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+2",
            "func": ("snapshots.save", 2),
        },
        "snapshots.save.3": {
            "title": later.fill("{} (3)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+3",
            "func": ("snapshots.save", 3),
        },
        "snapshots.save.4": {
            "title": later.fill("{} (4)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+4",
            "func": ("snapshots.save", 4),
        },
        "snapshots.save.5": {
            "title": later.fill("{} (5)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+5",
            "func": ("snapshots.save", 5),
        },
        "snapshots.save.6": {
            "title": later.fill("{} (6)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+6",
            "func": ("snapshots.save", 6),
        },
        "snapshots.save.7": {
            "title": later.fill("{} (7)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+7",
            "func": ("snapshots.save", 7),
        },
        "snapshots.save.8": {
            "title": later.fill("{} (8)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+8",
            "func": ("snapshots.save", 8),
        },
        "snapshots.save.9": {
            "title": later.fill("{} (9)", later.translate("Actions", "Save Snapshot")),
            "key": "Ctrl+Alt+9",
            "func": ("snapshots.save", 9),
        },
        "snapshots.delete.0": {
            "title": later.fill(
                "{} (0)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 0),
            "show_if": ("snapshots.has", 0),
        },
        "snapshots.delete.1": {
            "title": later.fill(
                "{} (1)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 1),
            "show_if": ("snapshots.has", 1),
        },
        "snapshots.delete.2": {
            "title": later.fill(
                "{} (2)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 2),
            "show_if": ("snapshots.has", 2),
        },
        "snapshots.delete.3": {
            "title": later.fill(
                "{} (3)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 3),
            "show_if": ("snapshots.has", 3),
        },
        "snapshots.delete.4": {
            "title": later.fill(
                "{} (4)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 4),
            "show_if": ("snapshots.has", 4),
        },
        "snapshots.delete.5": {
            "title": later.fill(
                "{} (5)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 5),
            "show_if": ("snapshots.has", 5),
        },
        "snapshots.delete.6": {
            "title": later.fill(
                "{} (6)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 6),
            "show_if": ("snapshots.has", 6),
        },
        "snapshots.delete.7": {
            "title": later.fill(
                "{} (7)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 7),
            "show_if": ("snapshots.has", 7),
        },
        "snapshots.delete.8": {
            "title": later.fill(
                "{} (8)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 8),
            "show_if": ("snapshots.has", 8),
        },
        "snapshots.delete.9": {
            "title": later.fill(
                "{} (9)", later.translate("Actions", "Delete Snapshot")
            ),
            "func": ("snapshots.delete", 9),
            "show_if": ("snapshots.has", 9),
        },
        "snapshots.load.0": {
            "title": later.fill("{} (0)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+0",
            "func": ("snapshots.load", 0),
            "show_if": ("snapshots.has", 0),
        },
        "snapshots.load.1": {
            "title": later.fill("{} (1)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+1",
            "func": ("snapshots.load", 1),
            "show_if": ("snapshots.has", 1),
        },
        "snapshots.load.2": {
            "title": later.fill("{} (2)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+2",
            "func": ("snapshots.load", 2),
            "show_if": ("snapshots.has", 2),
        },
        "snapshots.load.3": {
            "title": later.fill("{} (3)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+3",
            "func": ("snapshots.load", 3),
            "show_if": ("snapshots.has", 3),
        },
        "snapshots.load.4": {
            "title": later.fill("{} (4)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+4",
            "func": ("snapshots.load", 4),
            "show_if": ("snapshots.has", 4),
        },
        "snapshots.load.5": {
            "title": later.fill("{} (5)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+5",
            "func": ("snapshots.load", 5),
            "show_if": ("snapshots.has", 5),
        },
        "snapshots.load.6": {
            "title": later.fill("{} (6)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+6",
            "func": ("snapshots.load", 6),
            "show_if": ("snapshots.has", 6),
        },
        "snapshots.load.7": {
            "title": later.fill("{} (7)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+7",
            "func": ("snapshots.load", 7),
            "show_if": ("snapshots.has", 7),
        },
        "snapshots.load.8": {
            "title": later.fill("{} (8)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+8",
            "func": ("snapshots.load", 8),
            "show_if": ("snapshots.has", 8),
        },
        "snapshots.load.9": {
            "title": later.fill("{} (9)", later.translate("Actions", "Load Snapshot")),
            "key": "Ctrl+9",
            "func": ("snapshots.load", 9),
            "show_if": ("snapshots.has", 9),
        },
    }
)
