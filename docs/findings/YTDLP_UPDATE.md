# Updating yt-dlp without a new GridPlayer: what it rests on

Found 2026-12-11 while building the yt-dlp update (#155, `gridplayer/utils/ytdlp/ytdlp_update.py`, `ytdlp_runtime.py`,
`ytdlp_trial.py`). GridPlayer fetches a newer yt-dlp from PyPI into its data folder, tries it in a run of its own
and uses it from the next import. What follows is what that depends on, what was measured, and what each package
does. If one of the first points stops being true, the update breaks without saying so.

## What it depends on

- **yt-dlp is imported only once a link needs it.** After the player and the Settings dialog are imported, neither
  `yt_dlp` nor `streamlink` is in `sys.modules`; the first link imports them on a worker thread. The copy is chosen
  at that first import (`ytdlp_runtime`'s `sys.meta_path` hook) and never swapped in a session: a download made
  later is used from the next start. Importing `yt_dlp` at startup would make every download wait a restart.
- **PyInstaller lets `sys.path` decide.** From 6.10 (built with 6.22.3), the frozen importer is a `sys.path_hooks`
  entry tied to `sys._MEIPASS`, not a `sys.meta_path` finder, so a folder ahead of `_MEIPASS` on `sys.path` wins
  over the copy in the PYZ (`pyimod02_importers.py`; proved in a frozen exe and a signed `.app`).
- **yt-dlp and yt-dlp-ejs are pure Python.** One download fits every system and architecture. What they use that
  is native (`curl_cffi`, brotli, pycryptodomex, websockets' speedups) stays the bundled one, and is only checked
  against `requires_dist`, never downloaded.
- **The bundled version is read from metadata**, without importing it: the PyInstaller specs copy the metadata of
  yt-dlp and of every package it asks for (`yt_dlp_metadata()`).

## yt-dlp and PyPI

- **yt-dlp-ejs must come with it.** yt-dlp takes only the yt-dlp-ejs of its own major.minor (2026.12.6 asks for
  0.9.0). With the bundled 0.8.0 instead, YouTube's challenge failed ("n challenge solving failed"): 53 formats
  rather than 61. The scripts yt-dlp vendors (`jsc/_builtin/vendor`) are not used in its place with Deno.
- **yt-dlp's own updater checks a SHA-256 from the same release, nothing more** (`yt_dlp/update.py`): the GPG
  signature it publishes isn't checked by it. HTTPS with certificates always checked, plus PyPI's SHA-256, is the
  same bar.
- **One name, two spellings.** yt-dlp calls a nightly `2026.12.10.232943`, PyPI `2026.12.10.232943.dev0`.
  `loaded_version()` gives PyPI's (the folder's name, or the bundled package's metadata), so versions are compared
  in one form. Nightlies are PyPI pre-releases, newer than the stable before them, as pip counts them.
- **certifi's floor rises with each release** of yt-dlp: it is not held against an update.

## Compiling

- A frozen app never writes compiled files: PyInstaller sets `sys.dont_write_bytecode`, and the AppImage's
  `AppRun` sets `PYTHONDONTWRITEBYTECODE=1`. Left as source, a download was compiled again every session:
  `import yt_dlp` 330 ms instead of 130, the YouTube extractor 175 ms instead of 64. A wheel on `sys.path` as it
  is: 550 ms and 310 ms.
- So it is compiled once, by the Python that will import it: 1.4–1.7 s, about 1,050 files. It then imports as
  fast as the bundled one (128–162 ms and 63–73 ms, against 128–185 and 64–70).
- `compileall` with `workers=1`, never more: a process pool in a frozen app starts the app itself for each worker
  (no `freeze_support` there), which ran the whole program in each and broke the pool. `compileall` and
  `py_compile` have to be named in the specs' `hiddenimports`.

## Each package

| Package | Data folder | What to know |
|---|---|---|
| Windows | AppData, or the portable folder | The install folder is never written. Only the standard library our code and the bundled yt-dlp import is frozen: the trial reads a new yt-dlp's imports and refuses one needing another module ("Not in this GridPlayer: …") |
| macOS `.app` | Application Support | Nothing in the bundle changes: `codesign --verify --deep --strict` passes after an update. A download made by the app gets no quarantine flag. Same standard-library note |
| AppImage | the usual data folder | Python 3.14 with its whole standard library |
| Flatpak | `~/.var/app/<id>/data` | No permission it lacked. Every run is process 2: see below |
| Snap | `$SNAP_USER_DATA` | No new plug. Python 3.12 (core24), which yt-dlp drops around late 2028: `requires_python` stops updates then, and the snap must move to core26 |
| A distribution's package | — | The packager sets `UPDATES_ALLOWED = False` in `utils/ytdlp/ytdlp_update.py` |

No store rule against it was found: Flathub's requirements cover what goes into a build, not what an app downloads
while it runs; the Snap Store's policy page could not be read (404).

## Lock files in the Flatpak

The Flatpak's sandbox gives every run process id 2, on the same host and boot (and an empty machine id). Qt's
`QLockFile` judges a lock left behind by whether its process still runs, so one left by a run that was killed
looked held, for good, by the run going now. Shown in the Flatpak before the fix: Reset to Bundled never deleted
the download, and a lock left during an update made every later one "Busy". The subtitle cache's run folders were
never removed either. Windows never had it: Qt there tells a stale lock file by deleting it.

Anything that tells "still running" by a process id fails the same way there. `utils/held_file.py` holds a file
through the system's own lock (`flock`, `msvcrt.locking`), which the system lets go of when the process ends,
however it ends.

## Streamlink: not updated the same way

Possible with the same code (pure Python, on PyPI), but:

- the stream proxy is built on Streamlink's insides: its HLS playlist parser, segment and key types, its stream
  readers (`stream_proxy/wrappers.py`, `m3u8.py`, `server.py`). A minor release can change those so that the proxy
  fails while playing, which no trial run sees;
- what it needs includes native packages (lxml, pycryptodome), so a new one more often needs a new GridPlayer
  anyway;
- it breaks far less often than yt-dlp: mostly the Twitch plugin, every few months.
