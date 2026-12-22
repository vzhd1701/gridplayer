from PyQt6 import sip
from PyQt6.QtCore import pyqtSignal

from gridplayer.dialogs.messagebox import QCustomMessageBox
from gridplayer.dialogs.settings import SettingsDialog
from gridplayer.params import env
from gridplayer.params.settings_bindings import GRID_STATE_ATTR
from gridplayer.params.sponsorblock import SPONSORBLOCK_SETTINGS
from gridplayer.params.theme import apply_theme
from gridplayer.player.managers.base import ManagerBase
from gridplayer.player.managers.gpu_reset import GPU_RESET_SETTINGS
from gridplayer.playlist_settings import PlaylistSettings, grid_values_from_state
from gridplayer.settings import Settings
from gridplayer.utils import cache
from gridplayer.utils.qt import translate
from gridplayer.utils.video_driver import is_mpv_gl_output, qt_platform_for

# what puts the tray icon up and takes the taskbar button away; the rest are
# read as they are needed
TRAY_SETTINGS = ("player/tray_icon", "player/hide_taskbar")


class SettingsManager(ManagerBase):
    name = "settings"

    reload = pyqtSignal()
    set_screensaver = pyqtSignal(int)
    set_media_keys_background = pyqtSignal(bool)
    set_video_title_in_window = pyqtSignal(bool)
    set_log_level = pyqtSignal(int)
    set_log_level_vlc = pyqtSignal(int)
    set_log_level_mpv = pyqtSignal(int)
    set_mpv_skip_frames = pyqtSignal(bool)
    set_mpv_picture_quality = pyqtSignal(object)  # MpvPictureQuality
    set_recent_list_enabled = pyqtSignal(bool)
    keymap_changed = pyqtSignal(object)  # KeymapOverrides
    sponsorblock_changed = pyqtSignal()
    tray_settings_changed = pyqtSignal()
    gpu_reset_settings_changed = pyqtSignal()

    connections = (
        ("reload", "video_blocks.reload_videos"),
        ("set_screensaver", "screensaver.refresh"),
        ("set_media_keys_background", "media_session.set_enabled"),
        ("set_video_title_in_window", "playlist.set_video_title_in_window"),
        ("set_log_level", "log.set_log_level"),
        ("set_log_level", "video_driver.set_log_level"),
        ("set_log_level_vlc", "video_driver.set_log_level_vlc"),
        ("set_log_level_mpv", "video_driver.set_log_level_mpv"),
        ("set_mpv_skip_frames", "video_driver.set_mpv_skip_frames"),
        (
            "set_mpv_picture_quality",
            "video_driver.set_mpv_picture_quality",
        ),
        ("set_recent_list_enabled", "recent_list.set_recent_list_state"),
        ("keymap_changed", "actions.apply_bindings"),
        # after the keymap's own, which its buttons go by
        ("keymap_changed", "media_session.refresh"),
        (
            "sponsorblock_changed",
            "video_blocks.apply_sponsorblock_settings",
        ),
    )

    @property
    def does(self):
        return {
            "open": self.cmd_settings,
        }

    def cmd_settings(self):
        previous_settings = Settings().get_all()

        dialog = SettingsDialog(self.parent())
        dialog.exec()
        # gone at once, not with deleteLater: the theme is applied below, and
        # it styles over every widget there is, a closed dialog's too
        sip.delete(dialog)

        self._apply_settings(previous_settings)

        is_restart_needed = self._is_restart_needed(previous_settings)
        is_reload_needed = self._is_reload_needed(previous_settings)

        # What draws the videos changed in a way only a restart brings in
        # (MPV's GL output, X11 or Wayland): made again now, they'd only play
        # as a stand-in, and again after the restart. Until then they play as
        # they were, and those opened next take the new settings. Not when the
        # restart is for something else (the language), nor with no video
        # open, when a reload only lets go of VLC's processes.
        is_reload_put_off = (
            is_reload_needed
            and bool(self._ctx.video_blocks)
            and (
                self._is_gl_output_due(previous_settings)
                or self._is_qt_platform_due(previous_settings)
            )
        )

        if is_restart_needed:
            if is_reload_put_off:
                info = translate(
                    "Dialog - Settings apply restart",
                    "Some of the new settings work after you restart GridPlayer."
                    " Videos already open stay as they are until then.",
                )
            else:
                info = translate(
                    "Dialog - Settings apply restart",
                    "Some of the new settings work after you restart GridPlayer.",
                )

            QCustomMessageBox.information(
                self.parent(),
                translate("Dialog - Settings apply restart", "Settings", "Header"),
                translate("Dialog - Settings apply restart", "Restart to apply"),
                info=info,
            )

        if is_reload_needed and not is_reload_put_off:
            self.reload.emit()

    def _apply_settings(self, previous_settings):
        checks = {
            "logging/log_level": self.set_log_level,
            "logging/log_level_vlc": self.set_log_level_vlc,
            "logging/log_level_mpv": self.set_log_level_mpv,
            "player/mpv_skip_frames": self.set_mpv_skip_frames,
            "player/mpv_picture_quality": self.set_mpv_picture_quality,
            "player/inhibit_screensaver": self.set_screensaver,
            "player/media_keys_background": self.set_media_keys_background,
            "player/video_title_in_window": self.set_video_title_in_window,
            "player/recent_list_enabled": self.set_recent_list_enabled,
            "player/keymap": self.keymap_changed,
        }

        changes = self._setting_changes(previous_settings, tuple(checks))

        for c in changes:
            checks[c].emit(Settings().get(c))

        # one signal for the lot: the videos read what they need themselves
        if self._setting_changes(previous_settings, SPONSORBLOCK_SETTINGS):
            self.sponsorblock_changed.emit()

        if self._setting_changes(previous_settings, TRAY_SETTINGS):
            self.tray_settings_changed.emit()

        # the managers that asked for some in `on_settings`. How bookmarks are
        # kept only if changed here, where the viewer can be asked: another
        # player's change waits for the next playlist
        sharing = "playlist/bookmarks_shared"
        if self._is_setting_changed(previous_settings, sharing):
            self._ask_about_sharing_bookmarks()
            PlaylistSettings().tell_changes()
        else:
            PlaylistSettings().tell_changes(but=[sharing])

        if self._setting_changes(previous_settings, GPU_RESET_SETTINGS):
            self.gpu_reset_settings_changed.emit()

        if self._is_setting_changed(previous_settings, "player/color_scheme"):
            apply_theme()

        if self._setting_changes(previous_settings, cache.CACHE_SETTINGS):
            cache.apply_settings()

        if self._setting_changes(previous_settings, GRID_STATE_ATTR):
            live = self._app.grid.grid_state()
            applied = PlaylistSettings().applied_grid_state(live)
            if grid_values_from_state(applied) != grid_values_from_state(live):
                self._app.grid.apply_grid_config(applied)

    def _ask_about_sharing_bookmarks(self) -> None:
        """Whether the open playlist's bookmarks follow a new default: a
        viewer who thinks better of it keeps them there as they were."""

        key = "playlist/bookmarks_shared"
        if PlaylistSettings().is_overridden(key):
            return

        is_shared = Settings().get(key)
        if not self._app.bookmarks.confirm_bookmarks_shared(is_shared):
            PlaylistSettings().set(key, not is_shared)

    def _is_reload_needed(self, previous_settings):
        checks = {
            "player/video_driver",
            "player/video_driver_players",
            # Copy and Direct: what's open is made again for the new one
            "player/mpv_output",
            "internal/fake_overlay_invisibility",
            "misc/vlc_options",
        }

        return self._setting_changes(previous_settings, checks)

    def _is_restart_needed(self, previous_settings):
        checks = {
            "player/language",
            "logging/log_limit",
            "logging/log_limit_size",
            "logging/log_limit_backups",
            "player/stay_on_top",
        }

        # with no GL output this session, there's nothing for it to fix yet
        if env.MPV_GL_OUTPUT:
            checks.add("internal/gl_line_fix")

        return (
            self._is_gl_output_due(previous_settings)
            or self._is_qt_platform_due(previous_settings)
            or bool(self._setting_changes(previous_settings, checks))
        )

    def _is_qt_platform_due(self, previous_settings) -> bool:
        """A change to what picks X11 or Wayland, the Window system, or the
        decoder or MPV's output on Auto, and the pick isn't what the session
        runs on: asked again for a restart put off. Not if --platform said
        which."""

        if not env.IS_QT_PLATFORM_PICKED:
            return False

        if _qt_platform(Settings().get) == env.QT_PLATFORM:
            return False

        return any(
            previous_settings[key] != Settings().get(key) for key in _PLATFORM_KEYS
        )

    def _is_gl_output_due(self, previous_settings) -> bool:
        """Changed to drawing MPV's frames by GL or not, which the session
        didn't start with: Qt's GL is set up as the app starts, see init_app_env.
        """

        is_wanted = _is_gl_output(Settings().get)
        is_changed = is_wanted != _is_gl_output(previous_settings.__getitem__)

        return is_changed and is_wanted != env.MPV_GL_OUTPUT

    def _setting_changes(self, previous_settings, checks):
        return {k for k in checks if previous_settings[k] != Settings().get(k)}

    def _is_setting_changed(self, previous_settings, check):
        return previous_settings[check] != Settings().get(check)


def _is_gl_output(get) -> bool:
    return is_mpv_gl_output(get("player/mpv_output"), get("player/video_driver"))


# what qt_platform_for picks by
_PLATFORM_KEYS = ("player/display_server", "player/video_driver", "player/mpv_output")


def _qt_platform(get) -> str | None:
    return qt_platform_for(*map(get, _PLATFORM_KEYS))
