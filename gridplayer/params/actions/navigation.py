"""The next, previous or a random file, and which files of a folder those are."""

from types import MappingProxyType

from gridplayer.params.static import FolderKinds, MediaKind
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# the Play From Folder menu's kinds to tick, by their names in the keymap
_FOLDER_KIND_ITEMS = (
    (
        "Play From Folder Videos",
        MediaKind.VIDEO,
        later.translate("Play From Folder", "Videos"),
    ),
    (
        "Play From Folder Music",
        MediaKind.AUDIO,
        later.translate("Play From Folder", "Music"),
    ),
    (
        "Play From Folder Pictures",
        MediaKind.PICTURE,
        later.translate("Play From Folder", "Pictures"),
    ),
)

# and for all: one pick each, with no ticks to mix
_ALL_FOLDER_KINDS_ITEMS = (
    ("Same Kind", FolderKinds.SAME, later.translate("Play From Folder", "Same Kind")),
    ("Videos", FolderKinds.VIDEOS, later.translate("Play From Folder", "Videos")),
    ("Music", FolderKinds.MUSIC, later.translate("Play From Folder", "Music")),
    ("Pictures", FolderKinds.PICTURES, later.translate("Play From Folder", "Pictures")),
    (
        "Everything",
        FolderKinds.EVERYTHING,
        later.translate("Play From Folder", "Everything"),
    ),
)

NAVIGATION_ACTIONS = MappingProxyType(
    {
        "Play Previous File": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "PgUp",
            "icon": "previous-video-file",
            "func": ("active", "navigation.previous"),
            "show_if": "is_active_navigable",
        },
        "Play Previous File [ALL]": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "Shift+PgUp",
            "icon": "previous-video-file",
            "func": ("all", "navigation.previous"),
            "show_if": "is_any_videos_navigable",
        },
        "Play Next File": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "PgDown",
            "icon": "next-video-file",
            "func": ("active", "navigation.next"),
            "show_if": "is_active_navigable",
        },
        "Play Next File [ALL]": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "Shift+PgDown",
            "icon": "next-video-file",
            "func": ("all", "navigation.next"),
            "show_if": "is_any_videos_navigable",
        },
        "Play Random File": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("active", "navigation.shuffle"),
            "show_if": "is_active_navigable",
        },
        "Play Random File [ALL]": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("all", "navigation.shuffle"),
            "show_if": "is_any_videos_navigable",
        },
        "Include Subfolders": {
            "title": later.translate("Folder Navigation", "Include Subfolders"),
            "icon": "folder-tree",
            "func": ("active", "navigation.toggle_dir_recursive"),
            "check_if": ("is_active_param_set_to", "is_dir_recursive", True),
            # a list goes its own way, not through the folder
            "show_if": AND("is_active_local_file", NOT("is_active_list_cell")),
        },
        "Include Subfolders On [ALL]": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("all", "navigation.set_dir_recursive", True),
            "check_if": ("is_all_videos_param_set_to", "is_dir_recursive", True),
            "is_choice": True,
            "show_if": "is_any_videos_local_file",
        },
        "Include Subfolders Off [ALL]": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("all", "navigation.set_dir_recursive", False),
            "check_if": ("is_all_videos_param_set_to", "is_dir_recursive", False),
            "is_choice": True,
            "show_if": "is_any_videos_local_file",
        },
        # one pick, beside the kinds ticked
        **{
            f"Play From Folder {name}": {
                "title": title,
                "icon": "empty",
                "func": ("active", "navigation.set_folder_kinds", kinds),
                "check_if": ("is_active_param_set_to", "folder_kinds", kinds),
                "is_choice": True,
                "show_if": AND("is_active_local_file", NOT("is_active_list_cell")),
            }
            for name, kinds, title in _ALL_FOLDER_KINDS_ITEMS
            if kinds in {FolderKinds.SAME, FolderKinds.EVERYTHING}
        },
        **{
            f"Play From Folder {name} [ALL]": {
                "title": title,
                "icon": "empty",
                "func": ("all", "navigation.set_folder_kinds", kinds),
                "check_if": ("is_all_videos_param_set_to", "folder_kinds", kinds),
                "is_choice": True,
                "show_if": "is_any_videos_local_file",
            }
            for name, kinds, title in _ALL_FOLDER_KINDS_ITEMS
        },
        **{
            name: {
                "title": title,
                "icon": "empty",
                "func": ("active", "navigation.toggle_folder_kind", kind),
                "check_if": ("active", "navigation.is_folder_kind", kind),
                "show_if": AND("is_active_local_file", NOT("is_active_list_cell")),
            }
            for name, kind, title in _FOLDER_KIND_ITEMS
        },
    }
)
