"""Settings edits, resets, cancellation and inheritance through the real menus."""

from pathlib import Path

from PyQt6.QtWidgets import QMessageBox

from gridplayer.params.static import ProxyMode
from gridplayer.playlist_settings import PlaylistSettings
from gridplayer.settings import Settings
from gridplayer.widgets.settings_page_scroll_area import PageScrollArea

SETTINGS = {
    "player/media_keys_background": False,
    "video_defaults/scale": 1.05,
    "video_defaults/stream_quality": "540p",
    "video_defaults/subtitle_font": "GridPlayer Missing Test Font",
    "network/proxy_url": "http://old:8080",
    "network/force_ipv4": True,
}

SCALE = "video_defaults/scale"
URL = "network/proxy_url"


def scenario(d):
    filename = Settings().filename
    d.check(
        "the app settings are isolated in the run output",
        Path(filename).resolve().is_relative_to(d.out.resolve()),
        filename,
    )
    d.open(d.media.clips[0])
    block = d.wait_for_cell("a.mp4")
    d.act(block, "playback.play_pause")

    d.part(_settings_cancelled, block)
    d.part(_settings_saved, block)
    d.part(_settings_page_reset, block)
    d.part(_playlist_window_cancelled, block)
    d.part(_playlist_window_untouched, block)
    d.part(_playlist_zoom_set, block)
    d.part(_playlist_zoom_reset, block, needs=_playlist_zoom_set)

    d.note("settings applied")


def _edit_network(d, dialog):
    """The proxy's address reset, then written anew, and greyed out by the mode."""

    dialog.show_page("network")
    form = dialog.form_of(URL)
    mode = dialog.widget("network/proxy_mode")
    mode.setCurrentIndex(mode.findData(ProxyMode.CUSTOM))
    form._reset_btns[URL].click()
    dialog.widget(URL).setText("http://new:8080")
    mode.setCurrentIndex(mode.findData(ProxyMode.SYSTEM))
    d.check("the proxy address is disabled", not dialog.widget(URL).isEnabled())


def _video_form(d, dialog):
    """The Playlist window's New Videos page, scrolled to the zoom."""

    dialog.show_page("video")
    d.app.processEvents()
    scroll = dialog.pages["video"].findChild(PageScrollArea)
    scroll.ensureWidgetVisible(dialog._video_form.widget(SCALE))
    d.app.processEvents()
    return dialog._video_form


def _accept_for_new_videos_only(d, dialog):
    """OK, and the videos already here left as they are."""

    def only_new(box):
        (button,) = [b for b in box.buttons() if b.text() == "Only new"]
        button.click()

    d.through_modal(dialog.accept, "only_new", only_new)


def _settings_cancelled(d, block):
    def cancel_global(dialog):
        _edit_network(d, dialog)
        dialog.reject()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "global_cancel", cancel_global
    )
    d.check("Cancel preserves the proxy address", Settings().get(URL) == SETTINGS[URL])


def _settings_saved(d, block):
    def save_global(dialog):
        _edit_network(d, dialog)
        d.shot("network_edited", dialog)
        dialog.accept()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "global_save", save_global
    )
    store = Settings()
    d.check(
        "the superseded reset does not save a disabled edit",
        store.get(URL) == SETTINGS[URL],
    )
    for key in (SCALE, "video_defaults/stream_quality", "video_defaults/subtitle_font"):
        d.check(
            f"untouched {key} keeps its original value", store.get(key) == SETTINGS[key]
        )


def _settings_page_reset(d, block):
    def press_reset(box):
        reset = next(
            button
            for button in box.buttons()
            if box.buttonRole(button) == QMessageBox.ButtonRole.DestructiveRole
        )
        reset.click()

    def reset_network(dialog):
        dialog.show_page("network")
        d.through_modal(dialog.resetPage.click, "reset_confirm", press_reset)
        d.check(
            "the reset page is no longer marked modified",
            dialog.resetPage.isHidden(),
        )
        d.shot("network_reset", dialog)
        dialog.accept()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "global_reset", reset_network
    )
    for key in (URL, "network/force_ipv4"):
        d.check(
            f"reset removes {key} from storage", not Settings().settings.contains(key)
        )

    def reopened_global(dialog):
        dialog.show_page("network")
        d.check("the reset address reopens empty", dialog.value(URL) == "")
        d.check(
            "the reset checkbox reopens off", not dialog.value("network/force_ipv4")
        )
        dialog.reject()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "global_reopened", reopened_global
    )


def _playlist_window_cancelled(d, block):
    def cancel_playlist(dialog):
        _video_form(d, dialog).widget(SCALE).setValue(2.0)
        dialog.reject()

    d.through_modal(
        lambda: d.act(block, "playlist.settings"),
        "playlist_cancel",
        cancel_playlist,
    )
    d.check(
        "playlist Cancel keeps zoom inherited",
        not PlaylistSettings().is_overridden(SCALE),
    )


def _playlist_window_untouched(d, block):
    def untouched_playlist(dialog):
        form = _video_form(d, dialog)
        d.check(
            "the inherited zoom has no override mark",
            not form.is_modified(SCALE),
        )
        d.shot("zoom_inherited", dialog)
        dialog.accept()

    d.through_modal(
        lambda: d.act(block, "playlist.settings"),
        "playlist_untouched",
        untouched_playlist,
    )
    session = PlaylistSettings()
    d.check(
        "accepting rounded zoom does not create an override",
        not session.is_overridden(SCALE),
    )
    d.check("inherited zoom retains its exact value", session.get(SCALE) == 1.05)


def _playlist_zoom_set(d, block):
    def edit_playlist(dialog):
        _video_form(d, dialog).widget(SCALE).setValue(2.0)
        d.shot("zoom_override", dialog)
        _accept_for_new_videos_only(d, dialog)

    d.through_modal(
        lambda: d.act(block, "playlist.settings"),
        "playlist_override",
        edit_playlist,
    )
    session = PlaylistSettings()
    d.check(
        "an edit creates a zoom override",
        session.is_overridden(SCALE) and session.get(SCALE) == 2.0,
    )
    d.open(d.media.clips[1])
    overridden = d.wait_for_cell("b.mp4")
    d.check("a new video uses the playlist zoom", overridden.video_params.scale == 2.0)
    d.act(overridden, "playback.play_pause")


def _playlist_zoom_reset(d, block):
    """Needs the playlist's own zoom set."""

    def reset_playlist(dialog):
        form = _video_form(d, dialog)
        d.check(
            "the override is shown on reopening",
            form.value(SCALE) == 2.0 and form.is_modified(SCALE),
        )
        form._reset_btns[SCALE].click()
        d.check("reset clears the override mark", not form.is_modified(SCALE))
        d.shot("zoom_reset", dialog)
        _accept_for_new_videos_only(d, dialog)

    d.through_modal(
        lambda: d.act(block, "playlist.settings"),
        "playlist_reset",
        reset_playlist,
    )
    session = PlaylistSettings()
    d.check(
        "playlist reset removes the zoom override", not session.is_overridden(SCALE)
    )
    d.check("reset restores the exact global zoom", session.get(SCALE) == 1.05)
    d.open(d.media.clips[2])
    inherited = d.wait_for_cell("c.mp4")
    d.check(
        "a new video inherits zoom after reset", inherited.video_params.scale == 1.05
    )
