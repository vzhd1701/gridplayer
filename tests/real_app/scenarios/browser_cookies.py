"""Cookies imported from a browser through the Cookies page of Settings, and read again.

A Firefox profile of the run's own, under its folder, stands in for the
user's: the app is pointed at it by where apps keep their data.
"""

SETTINGS = {"cookies/enabled": True}

LATER_MS = 2_000_000_000_000


def _profile(folder, rows):
    import sqlite3

    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "cookies.sqlite"
    path.unlink(missing_ok=True)

    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE moz_cookies (id INTEGER PRIMARY KEY, originAttributes TEXT"
        " DEFAULT '', name TEXT, value TEXT, host TEXT, path TEXT, expiry INTEGER,"
        " isSecure INTEGER)"
    )
    connection.executemany(
        "INSERT INTO moz_cookies (name, value, host, path, expiry, isSecure)"
        " VALUES (?, ?, ?, '/', ?, 1)",
        [(name, value, host, LATER_MS) for host, name, value in rows],
    )
    connection.execute("PRAGMA user_version = 17")
    connection.commit()
    connection.close()


def scenario(d):

    from gridplayer.settings import Settings
    from gridplayer.utils.net import browser_cookies
    from gridplayer.utils.net.cookies import cookie_store

    apps = d.out / "apps"
    root = apps / "Mozilla" / "Firefox"
    profile = root / "Profiles" / "abc.default-release"
    _profile(
        profile,
        [
            (".youtube.com", "LOGIN_INFO", "one"),
            (".youtube.com", "SID", "one"),
            (".x.com", "auth_token", "x"),
            (".bank.com", "session", "secret"),
        ],
    )
    (root / "profiles.ini").write_text(
        "[Profile0]\nName=default-release\nIsRelative=1\n"
        "Path=Profiles/abc.default-release\nDefault=1\n",
        encoding="utf-8",
    )
    browser_cookies._app_data_dirs = lambda: [apps]

    d.open(d.media.clips[0])
    block = d.wait_for_cell("a.mp4")
    d.act(block, "playback.play_pause")

    def ticked(dialog):
        return dialog.ticked_sites

    def pick(dialog):
        d.wait_until(lambda: dialog.sites.topLevelItemCount() == 3, "the sites listed")
        d.check(
            "the profile is listed by the browser's name",
            dialog.browsers.currentText() == "Firefox",
            dialog.browsers.currentText(),
        )
        d.check(
            "YouTube and X are ticked from the start, the bank isn't",
            sorted(ticked(dialog)) == ["x.com", "youtube.com"],
            ticked(dialog),
        )
        d.shot("import_dialog", dialog)
        dialog.accept()

    def import_and_save(dialog):
        dialog.show_page("cookies")
        card = dialog.cookiesList.browser_card
        d.check(
            "with nothing taken yet, the browser's card offers the import",
            card.import_button.isVisible() and not card.read_button.isVisible(),
        )
        d.shot("cookies_page_empty", dialog)
        d.through_modal(card.import_button.click, "import", pick)
        d.check(
            "the card shows the browser, its sites and the read",
            card.title.text() == "Firefox"
            and card.count.text() == "Cookies: 3"
            and card.when.text().startswith("Today, "),
            (card.title.text(), card.count.text(), card.when.text()),
        )
        d.check(
            "the page shows what was taken",
            sorted(c.domain for c in dialog.cookiesList.jar)
            == [".x.com", ".youtube.com", ".youtube.com"],
        )
        d.check("nothing is saved before OK", cookie_store().jar is None)
        d.shot("cookies_page", dialog)
        dialog.accept()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "settings", import_and_save
    )

    stored = cookie_store().jar
    d.check(
        "OK saves the ticked sites only",
        stored is not None and {c.domain for c in stored} == {".youtube.com", ".x.com"},
    )
    source = Settings().get("cookies/browser_source")
    d.check(
        "where they came from is kept, to read again",
        set(source.sites) == {"youtube.com", "x.com"} and source.path == str(profile),
        source,
    )

    # the browser rotated YouTube's cookies since
    _profile(
        profile,
        [(".youtube.com", "LOGIN_INFO", "two"), (".x.com", "auth_token", "x")],
    )
    browser_cookies.read_again_on_start()

    def values():
        return {(c.domain, c.name): c.value for c in cookie_store().jar}

    d.wait_until(
        lambda: (
            values()
            == {
                (".youtube.com", "LOGIN_INFO"): "two",
                (".x.com", "auth_token"): "x",
            }
        ),
        "the browser's cookies read again in place of the old ones",
    )

    # logged in to X again in the browser: Read now takes it
    _profile(
        profile,
        [
            (".youtube.com", "LOGIN_INFO", "two"),
            (".x.com", "auth_token", "x"),
            (".x.com", "twid", "x"),
        ],
    )

    def help_box(box):
        d.shot("how_it_works", box)
        box.accept()

    def read_now(dialog):
        dialog.show_page("cookies")
        card = dialog.cookiesList.browser_card
        d.check(
            "the card counts what the read on start took",
            card.count.text() == "Cookies: 2",
            card.count.text(),
        )
        card.read_button.click()
        d.wait_until(
            lambda: card.count.text() == "Cookies: 3", "Read now takes what is new"
        )
        d.check(
            "Read now puts it in the store at once",
            values().get((".x.com", "twid")) == "x",
        )
        d.shot("cookies_page_linked", dialog)
        d.through_modal(card.help_button.click, "how it works", help_box)
        dialog.reject()

    d.through_modal(
        lambda: d.act(block, "program.settings"), "settings again", read_now
    )
