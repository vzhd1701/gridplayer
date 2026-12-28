"""The overlay of a video on its own: the mouse on its seek bar."""

from PyQt6.QtCore import QPoint


def hover_bar(overlay, fraction):
    """The label over the bar, the mouse at this fraction of it."""

    bar = overlay.progress_bar
    x = round(bar.width() * fraction)

    overlay.floating_progress.on_mouse_over(
        bar.mapToParent(QPoint(x, 0)), x / bar.width(), bar.width()
    )

    return overlay.floating_progress
