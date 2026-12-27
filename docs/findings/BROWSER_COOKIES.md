# Reading a browser's cookies: what yt-dlp and the packages do

Found 2026-11-28/29 while building cookies from the browser (#226, `gridplayer/utils/net/browser_cookies.py`). GridPlayer reads
a profile through yt-dlp's `extract_cookies_from_browser`, keeps only the sites picked, and reads them again on start and when
YouTube's login goes. What follows is what yt-dlp, the browsers and the packages do on the way, and what we do about it.

## yt-dlp

- **Firefox's write-ahead log.** Firefox keeps `cookies.sqlite` in WAL mode: what it set lately sits in `cookies.sqlite-wal`
  until it folds that in, at quiet times and as it closes. yt-dlp copies the database alone, so a profile read while Firefox
  runs gives its cookies as they were, YouTube's rotated ones the last to show (the user's Firefox: a 688 KB WAL, 458 cookies
  read without it, 466 with). We copy both into a private folder and fold the WAL in first (`_with_recent_changes`). If
  Firefox folds while we copy, the WAL of after it lands on the database of before: the copy is taken again while the
  database's size or time changed under it (`_copy_with_wal`). Chrome's database isn't WAL.
- **GNOME's keyring.** yt-dlp's own lookup (through `secretstorage`) walks the keyring's items in turn and fails on the first
  one listed that can't be read. Chrome makes and deletes an item of its own as it starts, to see the keyring works, and
  gnome-keyring 46 (Ubuntu 24.04) goes on listing it: a read worked or failed by the order the items came in. Ours goes past
  such items, through `jeepney` alone (`_gnome_keyring_password`): no `secretstorage`, so no `cryptography` to build.
- **No key, blank cookies.** Without the browser's key yt-dlp goes on with an empty one. A cookie that needed the key comes
  out blank, or is left out: with KWallet missing the key (`kwallet-query` returns 4) the cookie came back with an empty
  value and wasn't counted as failed. Taken in, it would replace a site's login with nothing. yt-dlp asks for the key only
  once a cookie needs it (`_v11_key` is a cached property): Chrome without a keyring (`--password-store=basic`, a bare
  sway) keeps every cookie as `v10` under its built-in key and no keyring is asked. So whatever yt-dlp says of a key not
  found means some cookies came out wrong, and the whole read is refused (`NO_KEY`). "Possibly the key is wrong" alone
  is one cookie the key doesn't open; it refuses only when most of them failed.
- **macOS's keychain.** yt-dlp runs the `security` tool, which macOS names in its prompt ("«security» wants to use … «Chrome
  Safe Storage»"), and whose "Always Allow" lets it read the key from then on, for any program that runs it. Ours asks
  through the Security framework (`_keychain_password`): the prompt names GridPlayer, and Always Allow trusts only it. An
  ad hoc signed app is asked again after each update: a new signature is a new app to the keychain.
- **Safari without Full Disk Access.** macOS hides `Cookies.binarycookies`: `os.path.isfile` says no (the stat fails with
  EPERM) and yt-dlp reports the file missing. We stat it first, and a `PermissionError` says to allow Full Disk Access.
- **Programs yt-dlp starts.** `kwallet-query`, `dbus-send` and the JavaScript engines all go through `yt_dlp.utils.Popen`,
  which hands every environment, its own or one given, to `Popen._fix_pyinstaller_issues`. That is the one place to change
  what they start with (`host_env.yt_dlp_programs_in_host_environment`, below).

## Browsers

- **Chromium on Windows: left out.** Chrome, Edge, Brave, Opera and Vivaldi encrypt with app-bound keys, which only the
  browser's own service hands out, and keep the database locked while the browser or its background process runs. Only
  cookies not rewritten since Chrome 127 would read. The import window says to use Firefox or a cookies.txt.
- **The key is named after the browser.** "Chrome Safe Storage", "Brave Safe Storage" and so on: a Chromium profile picked by
  hand has to be read as the browser it is, which its folder tells (`_chromium_browser_of`). Read as `chromium`, it asks
  for the wrong key and fails as locked.
- **YouTube rotates its cookies** while a tab is open: hours with one open, weeks without. A copy read before goes stale,
  and YouTube clears `LOGIN_INFO` from the cookies yt-dlp hands back (yt-dlp warns "The provided YouTube account cookies
  are no longer valid"). We read again on start, and when `LOGIN_INFO` goes, at most once a minute, then try the video
  once more. Most other sites' logins last for years.

## Packages

- **AppImage.** AppRun puts its own libraries first on `LD_LIBRARY_PATH`. The system's `dbus-send` then loads the bundled,
  older libdbus and stops (`LIBDBUS_PRIVATE_1.16.2 not found`), so yt-dlp's lookup of KDE's network wallet failed and fell
  back to `kdewallet`. Every program yt-dlp starts now gets the system's values of what AppRun changed (`GRIDPLAYER_HOST_*`).
  Checked: the read through KWallet, and deno solving YouTube's challenge without the AppImage's library path.
- **Flatpak.** `--filesystem=host` gives the home but not other apps' `~/.var/app`: the Flatpak Firefox stays hidden. The
  file chooser portal doesn't help: it takes that folder for one the app already sees and hands back the plain path, which
  the sandbox still hides. Only the user's own `flatpak override --filesystem=~/.var/app/org.mozilla.firefox:ro` (or
  Flatseal) reaches it; `/.flatpak-info`, `[Context] filesystems`, shows when it's set. Chromium browsers would need the
  Secret Service too (`--talk-name=org.freedesktop.secrets`). Decided: no new permission in the manifest; the import
  window and the README say how to allow it.
- **Snap.** The `home` interface leaves out hidden folders at the top of home (`~/.mozilla`) and other snaps' folders
  (`~/snap/firefox`): no Firefox at all. A `personal-files` plug would reach them but needs the store's approval for each
  path; decided against. The Snap leaves out Qt's platform themes, so `QFileDialog` there is Qt's own and sees only the
  sandbox. Asked directly over D-Bus, the file chooser portal shows the desktop's own chooser, and a folder picked comes
  back as `/run/user/UID/doc/ID/NAME`: readable from then on, on later starts and after the document portal restarts
  (`utils/system/portal_folder_linux.py`). The answer comes on the request object the call returns; we listen on the path the
  portal is expected to use, move to the one it gives back, and stop waiting if the portal leaves the bus.
- **How others do it.** Of the yt-dlp front ends on Flathub (late 2026) only Parabolic reads browsers: its manifest asks for
  each browser's folder read-only, the Snap Firefox's among them, and the Secret Service; Flathub took that. The others
  read a cookies.txt only. No snap of a yt-dlp front end was found asking for a browser's profile.
