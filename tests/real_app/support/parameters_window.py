"""The Video Parameters window."""


def open_parameters(d, block, card: str):
    """Opened on a video, at that card."""

    d.act(block, "picture.parameters")
    window = d.managers.video_parameters._window
    d.wait_until(window.isVisible, "the window is open")
    window.show_card(card)
    d.pump(0.5)

    return window
