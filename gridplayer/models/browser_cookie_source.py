from pydantic import BaseModel, ConfigDict


class BrowserCookieSource(BaseModel):
    """Where the cookies of some sites were last taken from a browser, so
    they can be taken again: the browser's profile and the sites, never a
    cookie."""

    model_config = ConfigDict(frozen=True)

    # yt-dlp's name of the browser: "firefox", "chrome", "safari"
    browser: str = ""
    # the profile's folder (Safari: its cookie file)
    path: str = ""
    # as the browser list showed it: "Firefox · default-release"
    title: str = ""
    # as "youtube.com": the site and every host under it
    sites: tuple[str, ...] = ()

    @property
    def is_set(self) -> bool:
        return bool(self.browser and self.path and self.sites)
