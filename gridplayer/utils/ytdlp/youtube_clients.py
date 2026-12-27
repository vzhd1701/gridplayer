"""Which of YouTube's players yt-dlp asks as."""

# Signed in, yt-dlp asks YouTube as its embedded player first, and that one's links
# to a format win over the TV app's. They now stop a minute in, refused past it, with
# no PO token for the video along, which yt-dlp 2026.10.26 has no way to make: VLC
# froze there and MPV, asking for the whole file, was refused at once. The TV app's
# play through. Asked first, its links win; the rest are asked as yt-dlp would.
YOUTUBE_CLIENTS_SIGNED_IN = ("tv_samsung", "default")


def ytdl_client_opts(has_cookies: bool) -> dict:
    """Which of YouTube's players a YoutubeDL is to ask as: see
    YOUTUBE_CLIENTS_SIGNED_IN. With no cookies, yt-dlp's own choice."""

    if not has_cookies:
        return {}

    return {
        "extractor_args": {
            "youtube": {"player_client": list(YOUTUBE_CLIENTS_SIGNED_IN)}
        }
    }
