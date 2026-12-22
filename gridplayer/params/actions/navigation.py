"""The next, previous or a random file, and which files of a folder those are."""

from types import MappingProxyType

from gridplayer.params.static import FolderKinds, MediaKind
from gridplayer.utils import later
from gridplayer.utils.command_helpers import AND, NOT

# the Play From Folder menu's kinds to tick, by their ids
_FOLDER_KIND_ITEMS = (
    (
        "navigation.folder_files.videos",
        MediaKind.VIDEO,
        later.translate("Play From Folder", "Videos"),
    ),
    (
        "navigation.folder_files.music",
        MediaKind.AUDIO,
        later.translate("Play From Folder", "Music"),
    ),
    (
        "navigation.folder_files.pictures",
        MediaKind.PICTURE,
        later.translate("Play From Folder", "Pictures"),
    ),
)

# and for all: one pick each, with no ticks to mix
_ALL_FOLDER_KINDS_ITEMS = (
    ("same_kind", FolderKinds.SAME, later.translate("Play From Folder", "Same Kind")),
    ("videos", FolderKinds.VIDEOS, later.translate("Play From Folder", "Videos")),
    ("music", FolderKinds.MUSIC, later.translate("Play From Folder", "Music")),
    ("pictures", FolderKinds.PICTURES, later.translate("Play From Folder", "Pictures")),
    (
        "everything",
        FolderKinds.EVERYTHING,
        later.translate("Play From Folder", "Everything"),
    ),
)

NAVIGATION_ACTIONS = MappingProxyType(
    {
        "navigation.previous_file": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "PgUp",
            "icon": "previous-video-file",
            "func": ("active", "navigation.previous"),
            "show_if": "is_active_navigable",
        },
        "navigation.previous_file.all": {
            "title": later.translate("Actions", "Play Previous File"),
            "key": "Shift+PgUp",
            "icon": "previous-video-file",
            "func": ("all", "navigation.previous"),
            "show_if": "is_any_videos_navigable",
        },
        "navigation.next_file": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "PgDown",
            "icon": "next-video-file",
            "func": ("active", "navigation.next"),
            "show_if": "is_active_navigable",
        },
        "navigation.next_file.all": {
            "title": later.translate("Actions", "Play Next File"),
            "key": "Shift+PgDown",
            "icon": "next-video-file",
            "func": ("all", "navigation.next"),
            "show_if": "is_any_videos_navigable",
        },
        "navigation.random_file": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("active", "navigation.shuffle"),
            "show_if": "is_active_navigable",
        },
        "navigation.random_file.all": {
            "title": later.translate("Actions", "Play Random File"),
            "icon": "loop-dir-shuffle",
            "func": ("all", "navigation.shuffle"),
            "show_if": "is_any_videos_navigable",
        },
        "navigation.include_subfolders": {
            "title": later.translate("Folder Navigation", "Include Subfolders"),
            "icon": "folder-tree",
            "func": ("active", "navigation.toggle_dir_recursive"),
            "check_if": ("is_active_param_set_to", "is_dir_recursive", True),
            # a list goes its own way, not through the folder
            "show_if": AND("is_active_local_file", NOT("is_active_list_cell")),
        },
        "navigation.include_subfolders.on.all": {
            "title": later.translate("Actions", "On"),
            "icon": "empty",
            "func": ("all", "navigation.set_dir_recursive", True),
            "check_if": ("is_all_videos_param_set_to", "is_dir_recursive", True),
            "is_choice": True,
            "show_if": "is_any_videos_local_file",
        },
        "navigation.include_subfolders.off.all": {
            "title": later.translate("Actions", "Off"),
            "icon": "empty",
            "func": ("all", "navigation.set_dir_recursive", False),
            "check_if": ("is_all_videos_param_set_to", "is_dir_recursive", False),
            "is_choice": True,
            "show_if": "is_any_videos_local_file",
        },
        # one pick, beside the kinds ticked
        **{
            f"navigation.folder_files.{name}": {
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
            f"navigation.folder_files.{name}.all": {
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
