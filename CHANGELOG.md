# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.0] - 2026-12-19

### Changed

- Redesign the overlay: it shows when the pointer stops and fades in and out, its layout follows the cell's size, pick what it shows, with Previous and Next buttons ([fac7f1d](https://github.com/vzhd1701/gridplayer/commit/fac7f1defed97d05f75fa95286e7cf18edbf79a6)), ([cee2cce](https://github.com/vzhd1701/gridplayer/commit/cee2ccea202c741cbc95c550e62eafb2abb667da)), ([6f6ec4c](https://github.com/vzhd1701/gridplayer/commit/6f6ec4c8c9e833548431ea3225e8d9d2a8dd9de1))
- Keep the last picture up while the next file loads, black with VLC's hardware output and MPV's Direct output, instead of the gray loading box ([#352](https://github.com/vzhd1701/gridplayer/issues/352)) ([3c67042](https://github.com/vzhd1701/gridplayer/commit/3c67042b8a87fc324676e566aeed372d90739f04)), ([7af9ab1](https://github.com/vzhd1701/gridplayer/commit/7af9ab18a0b55724cf0596b66462a81ef25c049a))
- Remove the "Opaque overlay" setting, X11 without a compositor can use MPV ([ae63aa6](https://github.com/vzhd1701/gridplayer/commit/ae63aa69ff90faf34c4fa1a75c5a0c1fc8b77829))
- Show the video's name in the window title when one video is shown ([#82](https://github.com/vzhd1701/gridplayer/issues/82)) ([76f9e1a](https://github.com/vzhd1701/gridplayer/commit/76f9e1ab7c55bec33257b3a2d34c9dac733ace70))
- Make resolver patterns match the same on every system: a URL Regex matches anywhere in the link, wildcards ignore case, with examples of each kind and broken regexes marked ([943f8d9](https://github.com/vzhd1701/gridplayer/commit/943f8d966f78197c1ff4c85f3b6d628f5f04bc33)), ([650b086](https://github.com/vzhd1701/gridplayer/commit/650b086f3265b7c3a343e7296c84fdeb23f5067e)), ([5fe9e2d](https://github.com/vzhd1701/gridplayer/commit/5fe9e2d9408e91a521b6227e35ab8fc2a4b2aa86))

### Added

- Show a spinner on a cell while its video waits for data ([4cc50d1](https://github.com/vzhd1701/gridplayer/commit/4cc50d15cb5126264637f69d2bf409d7c19488ea))
- Add overlay options: show on load and play/pause, show on key press, stay while the pointer is on its controls ([#183](https://github.com/vzhd1701/gridplayer/issues/183)) ([625038d](https://github.com/vzhd1701/gridplayer/commit/625038d17e9ddbbb1b518dda23ee1eef49985eca)), ([e527aac](https://github.com/vzhd1701/gridplayer/commit/e527aacd82ca4eaa13c414b3ae758433e01c9b73)), ([2ea847a](https://github.com/vzhd1701/gridplayer/commit/2ea847a499ca6f63eb3ca1fda9571a3d2173508e))
- Show pictures and animated GIFs in cells ([#268](https://github.com/vzhd1701/gridplayer/issues/268), [#147](https://github.com/vzhd1701/gridplayer/issues/147)) ([f85bb33](https://github.com/vzhd1701/gridplayer/commit/f85bb333cf8913f972be171a6eaa8c67bc7fb347)), ([8f83d2b](https://github.com/vzhd1701/gridplayer/commit/8f83d2bb3d73f0c87aa98a2980287747a107ce6b))
- Update yt-dlp without a new GridPlayer ([#155](https://github.com/vzhd1701/gridplayer/issues/155)) ([e19bc23](https://github.com/vzhd1701/gridplayer/commit/e19bc23725990ec54ee70edd3a943315fd1149c4)), ([d95cdaa](https://github.com/vzhd1701/gridplayer/commit/d95cdaa6f5be2d27dbcba4c9172d266a89e19553))
- Sync videos with a time offset between them ([#284](https://github.com/vzhd1701/gridplayer/issues/284), [#321](https://github.com/vzhd1701/gridplayer/issues/321)) ([509958e](https://github.com/vzhd1701/gridplayer/commit/509958e374eb93546ffe45250ea2b4b142e80f3a)), ([2910a99](https://github.com/vzhd1701/gridplayer/commit/2910a996c057a98df21a3093621830e1e8d87c0c)), ([5b5472a](https://github.com/vzhd1701/gridplayer/commit/5b5472a6e461ba92c52534367131e1b39894c44f))
- Check for updates, off by default ([#65](https://github.com/vzhd1701/gridplayer/issues/65)) ([2fa252c](https://github.com/vzhd1701/gridplayer/commit/2fa252c16c0b64bb1bbcd866c8c32bb1069c3e13))
- Add Ask Before Auto-Arranging, and don't ask where arranging loses nothing ([#345](https://github.com/vzhd1701/gridplayer/issues/345)) ([5145a81](https://github.com/vzhd1701/gridplayer/commit/5145a81ca389a616e91e0792b5d71fcc8813a65d)), ([6db0c28](https://github.com/vzhd1701/gridplayer/commit/6db0c28ccf9f294da439c28c275c1a4a7031c5ea)), ([625ec09](https://github.com/vzhd1701/gridplayer/commit/625ec090c6994021c5209f4a425e5fd40e40ab0f))
- Add Parameters window to change each video's settings, with a map of the grid to pick videos ([#24](https://github.com/vzhd1701/gridplayer/issues/24)) ([2900161](https://github.com/vzhd1701/gridplayer/commit/2900161117dcbb2c0d7484d547e2dbd57ebbe717)), ([3dbeaf5](https://github.com/vzhd1701/gridplayer/commit/3dbeaf5ec711d870c8048c132843d20bd8506178)), ([becb1bd](https://github.com/vzhd1701/gridplayer/commit/becb1bd324d131f92469c6e75403afbe2f50b062))
- Add picture settings for each video: brightness, contrast, gamma, effects, film grain, turn and flip without reload ([#24](https://github.com/vzhd1701/gridplayer/issues/24)) ([6aaf798](https://github.com/vzhd1701/gridplayer/commit/6aaf798c50f503703250c996c8c8a584e512deda)), ([5aec7e5](https://github.com/vzhd1701/gridplayer/commit/5aec7e59f2fab6b06a5751c43819656126d6a292)), ([25dba90](https://github.com/vzhd1701/gridplayer/commit/25dba908a90304d314dd2a825cd7e6b1f74a8722))
- Add audio settings for each video: maximum volume up to 200%, even out volume, night mode, equalizer ([#24](https://github.com/vzhd1701/gridplayer/issues/24)) ([1823437](https://github.com/vzhd1701/gridplayer/commit/1823437f34d392e272acdc70a3f7e6d7771b274c)), ([5bf7bf3](https://github.com/vzhd1701/gridplayer/commit/5bf7bf378152f4978e442e1bc023ff4d476276af)), ([13bb208](https://github.com/vzhd1701/gridplayer/commit/13bb2085fadf298409f53f185180c6bd54e98f3e))
- Add subtitle look and style and playback settings for each video ([#24](https://github.com/vzhd1701/gridplayer/issues/24)) ([59f931e](https://github.com/vzhd1701/gridplayer/commit/59f931eadb1370e62deea60b8932a3225cba11b7)), ([a121161](https://github.com/vzhd1701/gridplayer/commit/a1211612940d4a56cbde9a48ff00719d3ae45851)), ([72d21b9](https://github.com/vzhd1701/gridplayer/commit/72d21b90b6318e27e950fec3ff2084db93542781))
- Import cookies from a browser ([#226](https://github.com/vzhd1701/gridplayer/issues/226)) ([203d68d](https://github.com/vzhd1701/gridplayer/commit/203d68d52b4b1956f2c4674a4f25d33a037f018f))
- Show subtitles of online videos ([#84](https://github.com/vzhd1701/gridplayer/issues/84)) ([2c8b1d4](https://github.com/vzhd1701/gridplayer/commit/2c8b1d4f9e300fb80f607d2a71acf64e632a7370)), ([a9d4c02](https://github.com/vzhd1701/gridplayer/commit/a9d4c02e85958856d2fca6fbfac7898d5f6d1d4b))
- Add Duplicate to play a cell's video again in a new cell, after [Brick2892](https://github.com/Brick2892) ([f67044d](https://github.com/vzhd1701/gridplayer/commit/f67044d8509ebaff2afa9da99fa8d7ab4e76e250))
- Close a cell with Ctrl+W too ([1bd6cae](https://github.com/vzhd1701/gridplayer/commit/1bd6caee8da30c6a8a908ae243303fbe6c08a1ea))
- Delete the playing file to the Recycle Bin or the Trash ([#238](https://github.com/vzhd1701/gridplayer/issues/238)) ([b5e2acb](https://github.com/vzhd1701/gridplayer/commit/b5e2acb3976c2dd33717fceac308a93d5a242d9b)), ([c485213](https://github.com/vzhd1701/gridplayer/commit/c4852131b53f4453d4d92488a24a10c936c612e7))
- Choose the color behind the videos ([#339](https://github.com/vzhd1701/gridplayer/issues/339)) ([c78c3ee](https://github.com/vzhd1701/gridplayer/commit/c78c3eee6d1a173d6d29ed327e5f62d2f6f6d185))
- Open .strm files, reading their link as they play, as Kodi and Jellyfin do ([#310](https://github.com/vzhd1701/gridplayer/issues/310)) ([12a1b38](https://github.com/vzhd1701/gridplayer/commit/12a1b38374232da4e58755aa684a76fc67ae9d39)), ([dc85dba](https://github.com/vzhd1701/gridplayer/commit/dc85dba99dbb958532aa275d52020ae4bbf9a549)), ([9d3aa9c](https://github.com/vzhd1701/gridplayer/commit/9d3aa9c5761a60e09854eaca77fd49a73878337d))

### Fixed

- Fix an error when picking Zoom to Selection again while its hint shows ([1eb3bb4](https://github.com/vzhd1701/gridplayer/commit/1eb3bb417d830bea79377811cd92d029726024e9))
- Fix a random crash with tooltips ([#349](https://github.com/vzhd1701/gridplayer/issues/349)) ([a9cc2dd](https://github.com/vzhd1701/gridplayer/commit/a9cc2dd6bf96d61c45f228a6f6fdd16e15e31551))
- Fix MPV stopping to respond after a stream goes bad ([5974c50](https://github.com/vzhd1701/gridplayer/commit/5974c500aa7aaae82ad7dd21a979541d13e25a3e))
- Fix synced videos drifting apart or starting late on a slow machine ([7b5578c](https://github.com/vzhd1701/gridplayer/commit/7b5578cc7156e439d966e6702f0ed5006b267ff8)), ([91ab9a3](https://github.com/vzhd1701/gridplayer/commit/91ab9a3bcda8725448792c25da3e896c82dd4bed)), ([317e108](https://github.com/vzhd1701/gridplayer/commit/317e108803448bb1e8c4524699e0b888d1866d1d))
- Fix macOS stalling when overlays over hardware videos hide ([1de38dd](https://github.com/vzhd1701/gridplayer/commit/1de38dd1cdbdd0548f462dcceff20105e78d85ef))
- Fix a picked subtitle file not showing on a playing video with multi-process VLC ([3119179](https://github.com/vzhd1701/gridplayer/commit/31191799fc247f2e9110399723775bd22f06c2da))
- Fix black picture when the video is turned back on while paused with Hardware MPV ([870958a](https://github.com/vzhd1701/gridplayer/commit/870958ae2abc4fdaa1fb0f89830c01c511da025a))
- Fix YouTube links failing on Windows when the app is installed in Program Files ([#347](https://github.com/vzhd1701/gridplayer/issues/347)) ([9399b41](https://github.com/vzhd1701/gridplayer/commit/9399b41dad51af71de17026b7ab14bb99788a73b))
- Fix disabled icons looking enabled in the dark theme ([7662a58](https://github.com/vzhd1701/gridplayer/commit/7662a58db7eed7054226e2ebda35a9176662d071))
- Fix scrolling the Settings dialog changing the lists it passes ([aad05af](https://github.com/vzhd1701/gridplayer/commit/aad05afb8598cb2f63f9f01ec4d03f950ce930f3))
- Fix hardware video's controls off their cells on a scaled second screen ([305d57b](https://github.com/vzhd1701/gridplayer/commit/305d57bd0a44b5422af46714924779a270617920)), ([d72e72f](https://github.com/vzhd1701/gridplayer/commit/d72e72fc90ebc5218018e61b0ce36b95b321ba4d))
- Fix SponsorBlock's segments missing after a failed load ([2015eb2](https://github.com/vzhd1701/gridplayer/commit/2015eb2358e849d8e780c8cc2889a545a1e6b272))
- Fix missing names in the right-click menu of the Lists page ([319b549](https://github.com/vzhd1701/gridplayer/commit/319b54922d6b0839215f7843eb73f25665d4a47d))
- Fix not starting on Wayland when the X server can't be reached ([257fb7e](https://github.com/vzhd1701/gridplayer/commit/257fb7e60cef39f0a7a4946988872cae4462430b))
- Fix a crash after closing a cell that played from a list ([30cd911](https://github.com/vzhd1701/gridplayer/commit/30cd911903353422b63aaaa958ebc575a7c19249))
- Fix media keys in the Flatpak ([e4df800](https://github.com/vzhd1701/gridplayer/commit/e4df800dcd0f59509c891f743f803b2ba87ca314)), ([8b16dd1](https://github.com/vzhd1701/gridplayer/commit/8b16dd1719d2b702bfecd6cfe7c5c7dd25f0b7f9))
- Fix the tray's note that the player is still running not showing in the Flatpak ([bf79b51](https://github.com/vzhd1701/gridplayer/commit/bf79b51e9498347962fabd88d9b06c85162cb20d))
- Fix VLC not found in the Snap on arm64 ([a1d0650](https://github.com/vzhd1701/gridplayer/commit/a1d0650feac21f24c1a47db690bd2e1d004131fa))

## [0.6.0] - 2026-11-26

### Changed

- Move to Qt 6: sharper windows at 125% and 150% on Wayland, macOS 14 or later needed, Windows 64-bit only ([3a900fb](https://github.com/vzhd1701/gridplayer/commit/3a900fbb2a5e573cb9e7bf0ce20986e6bc95a2e3)), ([5d2c0c2](https://github.com/vzhd1701/gridplayer/commit/5d2c0c28118bbb0e97637852fcd3986653c67088)), ([7d60c2b](https://github.com/vzhd1701/gridplayer/commit/7d60c2b259cbb181acad0d49cf3de387e86b55e4))
- Keep open videos as they are when a changed setting waits for a restart, rather than reloading them twice ([31ba337](https://github.com/vzhd1701/gridplayer/commit/31ba3377c93749c23b93d49ea790a11914626ee7))
- Draw a line under the window's header on GNOME with Wayland ([ff74ec9](https://github.com/vzhd1701/gridplayer/commit/ff74ec90ffcd9e7b07c5d0a941c656c641c8ea23))
- Make MPV the default video driver, VLC stays where libmpv is missing ([5a44d5f](https://github.com/vzhd1701/gridplayer/commit/5a44d5fe1e50af989adde21e97267d7b09b9ad3c)), ([c452f1e](https://github.com/vzhd1701/gridplayer/commit/c452f1e4c3da02b301853ee2bb68afac6df427ce)), ([2a1d41a](https://github.com/vzhd1701/gridplayer/commit/2a1d41a41cf6adbdc5cbf9e2908846979e5c7784))
- Build the AppImage on a newer base, it now needs glibc 2.34 or newer (Ubuntu 22.04, Debian 12, RHEL 9) ([fb66034](https://github.com/vzhd1701/gridplayer/commit/fb660346c21b489aec11759c8863592830686658)), ([abecc8a](https://github.com/vzhd1701/gridplayer/commit/abecc8a56da5c8b50a663a0a3d093a0f865189a5))
- Remove minimum cell size, reduce minimum window size, show only the overlay controls that fit in small cells ([5c17412](https://github.com/vzhd1701/gridplayer/commit/5c17412ade7e115f23fee27beb6b5ff7ef724f98)), ([f5be739](https://github.com/vzhd1701/gridplayer/commit/f5be7392de3e00ac3f4dadd751bea30886cca105))
- Rename grid Fit Cells to Fill Gaps, and Size to Per Row / Per Column ([7e7b702](https://github.com/vzhd1701/gridplayer/commit/7e7b702ac542fc04c5fdf904e99bbd25cd6fe285))
- Rename Aspect to View Mode: Fill, Fit and Stretch ([7c0247c](https://github.com/vzhd1701/gridplayer/commit/7c0247c1336ba973ce5b4a40b10f5a7dfbda967f))
- Merge Playlist Settings, Bookmarks and Lists dialogs into a single Playlist window ([1b4b00f](https://github.com/vzhd1701/gridplayer/commit/1b4b00f5f720a496a3c6dd24d4d1f00f89f80c26))
- Redesign Settings dialog: icons, cards with sections, switches, sub-options shown only when they apply, reset per page ([caaa861](https://github.com/vzhd1701/gridplayer/commit/caaa8612a53f2026eb6f2bdd194a20ac2ad331ba)), ([48aed0f](https://github.com/vzhd1701/gridplayer/commit/48aed0ffa05800eefeb69c57d10a2ab202c30635)), ([25f2fc8](https://github.com/vzhd1701/gridplayer/commit/25f2fc82304dc7870c6be1cc4e621088ae0677fd))
- Redesign cell overlay, loading status and error messages, with Stop, Try again and error details while loading ([8573138](https://github.com/vzhd1701/gridplayer/commit/857313814e3d60641a736c7274cab3ef229b6173)), ([0870e9a](https://github.com/vzhd1701/gridplayer/commit/0870e9a905eb23b172ffd371499ac7fca2f6bdf8)), ([0735d3f](https://github.com/vzhd1701/gridplayer/commit/0735d3f2d2364c3f7f0350925e402d3e9e842909))
- Make the add dialog and message boxes easier to read ([220a18f](https://github.com/vzhd1701/gridplayer/commit/220a18fe9764fc877aaf8f8a23fe8ecffaf5a4aa))
- Redesign tooltips ([62724d2](https://github.com/vzhd1701/gridplayer/commit/62724d2e45361f098beed74542ebaac5b51462e0))
- Improve the look of checked items in menus ([2c218af](https://github.com/vzhd1701/gridplayer/commit/2c218afb9997c5dfebe2c545a8da492ecda71467))
- Add Best and Audio only to the stream quality menu, drop Worst ([76c4dbc](https://github.com/vzhd1701/gridplayer/commit/76c4dbc1abaa0228028704f80826bb1f81f3c1d3))
- Save playlists as JSON, playlists written by this version will not open in GridPlayer 0.5.x and older ([3c7f4c9](https://github.com/vzhd1701/gridplayer/commit/3c7f4c9e01d0cda2db4ae6dfa9e63a945beab5b4))
- Rename Repeat to When finished: Loop this file, Play next/previous/random file, Pause at start, Stop, Close ([848487b](https://github.com/vzhd1701/gridplayer/commit/848487b7d6d552229a4b503fdf5cbdac6995e373)), ([b6a3733](https://github.com/vzhd1701/gridplayer/commit/b6a3733db34f90c466b8ba6b4d683e5f08fa924a))
- Rename video default "Paused" to "Initial state" with Playing, Paused, and Stopped ([848487b](https://github.com/vzhd1701/gridplayer/commit/848487b7d6d552229a4b503fdf5cbdac6995e373))
- Add ask, discard, auto save options replacing "unsaved changes" flag ([d7857cf](https://github.com/vzhd1701/gridplayer/commit/d7857cf0d3463fb6f301b984b35b7153a160b5a9))
- Move pause-on-single-mode, pause-when-minimized, overlay border, and overlay hide timeout to per-playlist settings ([be0cd5c](https://github.com/vzhd1701/gridplayer/commit/be0cd5c2274b052f10b96b40f676dd2a7d24efc0))
- Allow user to change empty playlist settings ([19dad78](https://github.com/vzhd1701/gridplayer/commit/19dad78ad52571e5dfb9642b13de09b8e8a5f865))
- Allow user to save/open empty playlist ([6ce6bb0](https://github.com/vzhd1701/gridplayer/commit/6ce6bb088827051ff74f60204023485005aa50cd))
- Stylize main window for Windows 11 ([c174e73](https://github.com/vzhd1701/gridplayer/commit/c174e73f22391aa5c85b0408661cf56239edd3eb))
- Show playlist name in the window title ([237ea43](https://github.com/vzhd1701/gridplayer/commit/237ea43e5a6d97ae171a9e258a31f7b58c6f8bd1))

### Added

- Fill in untranslated text with AI translations, the language list shows how much of each language is checked by people ([10254ac](https://github.com/vzhd1701/gridplayer/commit/10254ac4223a14d9ace25e7ecae679b955e8a679)), ([209040f](https://github.com/vzhd1701/gridplayer/commit/209040ff409fd148e511790f7d11afb6e33b2c23))
- Add MPV video driver, Hardware and Software, playing every video in one process, with libmpv in every package ([a6cfed9](https://github.com/vzhd1701/gridplayer/commit/a6cfed9822c46a5c9357a2c32a8df21b2080a5ef)), ([ecd0d71](https://github.com/vzhd1701/gridplayer/commit/ecd0d7152b936e84f2a21129b657de86fd8f1990)), ([0ef0c91](https://github.com/vzhd1701/gridplayer/commit/0ef0c91dd81f29a8cc06f49bd1d037812b10e449))
- Add MPV options: fast or exact seeking, picture quality, skipping frames to play more videos, and your own mpv.conf, the second and last after [Brick2892's fork](https://github.com/Brick2892/gridplayermpv) ([05e5201](https://github.com/vzhd1701/gridplayer/commit/05e52012622ba4e9c08991961f3e79898a2c8bd0)), ([dc63bb4](https://github.com/vzhd1701/gridplayer/commit/dc63bb4ffe86441318d95bacefce6049f1969800)), ([5eece0f](https://github.com/vzhd1701/gridplayer/commit/5eece0f7e382101b216e9df0c97b34da62ee3dbf))
- Add MPV video outputs: Copy, Shared (one surface for the whole window) and Direct (mpv's own window, MPV's default output on Windows) ([9dbe08c](https://github.com/vzhd1701/gridplayer/commit/9dbe08cdbb7974f2c5f3eafe6cadd9625e16ef69)), ([6bf0105](https://github.com/vzhd1701/gridplayer/commit/6bf01050f1e2030b0d2652b36d0a909d07a0c478)), ([31801ea](https://github.com/vzhd1701/gridplayer/commit/31801eaa6dd971b9ca1ec7fc34353f9667e4570e))
- Add Window system setting on Linux: X11, Wayland or Auto ([1b1003c](https://github.com/vzhd1701/gridplayer/commit/1b1003cf8f29ab916e42b4950363e89c13707f79)), ([681d4f3](https://github.com/vzhd1701/gridplayer/commit/681d4f37db4e14c028774781b6a93125c42ebdfd)), ([f328ca3](https://github.com/vzhd1701/gridplayer/commit/f328ca3d031f331171ffa5e959bdda3bcb729550))
- Add Mosaic grid mode, where tiles arrange themselves around the locked ones: size a tile to lock it, or lock every tile you move, with Pull to Edge, Animate Tiles and switching grid modes from the Edit Grid bar ([13e1589](https://github.com/vzhd1701/gridplayer/commit/13e1589c629c8c482e9bc8f3b2ea12263566944c)), ([9fe4c6e](https://github.com/vzhd1701/gridplayer/commit/9fe4c6efaa645506d751aee4ca20aea84b0e36db)), ([706d822](https://github.com/vzhd1701/gridplayer/commit/706d822aa8ea458b8a1ffb4434d94002682357ae))
- Add Free Tiles grid mode: place and size each video's tile by hand, with snapping, overlap, Push Aside, Lock Tile, Arrange Tiles and a tile editor ([d5089e6](https://github.com/vzhd1701/gridplayer/commit/d5089e60a53de626a8fd6c214bbcfdc27583f2b2)), ([60e3267](https://github.com/vzhd1701/gridplayer/commit/60e32679daf75797d73ac9ad0f61d61da9540333)), ([1038793](https://github.com/vzhd1701/gridplayer/commit/1038793702fcad686068fce899fc10ab9809b645))
- Add Crop limit for the video shown big in Single Mode, letting it fill more of the window ([286eee7](https://github.com/vzhd1701/gridplayer/commit/286eee7bf5e592acb14cb40b71e2083f31b6bc85)), ([97b1c01](https://github.com/vzhd1701/gridplayer/commit/97b1c015476442d1d8ede514660c187e38923e95))
- Add Fixed Grid mode with big cells, built-in and own templates, Edit Grid and undo ([2165a38](https://github.com/vzhd1701/gridplayer/commit/2165a38f1b83a4fe0ee28d7ad5c33103a68e73e5)), ([667ef86](https://github.com/vzhd1701/gridplayer/commit/667ef86882dc52f92d29b7bab3b1f8feb4232096)), ([16871a6](https://github.com/vzhd1701/gridplayer/commit/16871a699a1117c9057ee4f47ad5e1a8932f569b))
- Add Reopen Closed Video and a Recently Closed menu ([3456466](https://github.com/vzhd1701/gridplayer/commit/34564661ebd0aef85286f7a6951705250f8b2b38)), ([f0a2826](https://github.com/vzhd1701/gridplayer/commit/f0a2826128547032be49811487249e1f7080f40a))
- Add a strip of the other videos in Single Mode, keeping them in sight and playing beside the big one ([0f440df](https://github.com/vzhd1701/gridplayer/commit/0f440df4d89c58c4d7f2b0235b427797fe29f5f0)), ([7f60e7b](https://github.com/vzhd1701/gridplayer/commit/7f60e7b4ac529d5fd9b94f5bfdb77093451c50ca))
- Add dragging the lines between cells to resize rows and columns ([#329](https://github.com/vzhd1701/gridplayer/issues/329)) ([f53d305](https://github.com/vzhd1701/gridplayer/commit/f53d3059218cecab984427155eceeda41534e63c)), ([ecb0eab](https://github.com/vzhd1701/gridplayer/commit/ecb0eab69a67fdc92ede4e1beaa662f9d405298e))
- Add auto grid by the videos' shapes: Match Shapes picks the column count, Fit Shapes gives each video a tile of its own shape ([22bf069](https://github.com/vzhd1701/gridplayer/commit/22bf069a8e62f41485f35c8d3a4ed91e1e757bb5)), ([e3dc256](https://github.com/vzhd1701/gridplayer/commit/e3dc2565f5b2fe35ea8134f58930bd6dcf0dcabe)), ([9b2e80e](https://github.com/vzhd1701/gridplayer/commit/9b2e80e3dc02711c9a1d885f87c32d57110b86e2))
- Add aspect ratio and crop presets like in VLC, for one or all videos, also taken from m3u channel lists ([9ff16c5](https://github.com/vzhd1701/gridplayer/commit/9ff16c5d8e18426d98d3114617f4ef0bd0163256)), ([a1dc034](https://github.com/vzhd1701/gridplayer/commit/a1dc034f4e2f3fba5795f0839a2324b8b4495475)), ([9f1485c](https://github.com/vzhd1701/gridplayer/commit/9f1485cfa00ad91971de75892fa84909163e3382))
- Add search in Settings ([db10617](https://github.com/vzhd1701/gridplayer/commit/db10617b96b1ebc867ab6f3db122140addb717b8))
- Add option to save all settings in the playlist, so it plays the same on another computer ([32a2466](https://github.com/vzhd1701/gridplayer/commit/32a2466350369340ba9ce0af8b6ea1670355dd6f))
- Add tray icon with options to minimize or close to tray ([a17d858](https://github.com/vzhd1701/gridplayer/commit/a17d858a1128cf4dae4e218d2196800dc2ed67be)), ([2e3af35](https://github.com/vzhd1701/gridplayer/commit/2e3af35dc894562acdd4028cb5b7d66800ce309b))
- Add support for global media keys and system media controls ([f954e26](https://github.com/vzhd1701/gridplayer/commit/f954e26544ab834af4b411000bb493ef0e00c26d))
- Add option to allow http links in https stream playlists, needed by some IPTV streams ([9fa5ae8](https://github.com/vzhd1701/gridplayer/commit/9fa5ae8b6b09ca48741233d43367b0b38c044ed1))
- Add lists: play m3u/pls/xspf playlists, folders, YouTube playlists and IPTV channels in a single cell, with option to skip failed videos ([fd68d2c](https://github.com/vzhd1701/gridplayer/commit/fd68d2c0839556ecd1dae98c0d7aea6ab34880e2)), ([86e0b54](https://github.com/vzhd1701/gridplayer/commit/86e0b546311529db5d76671a5f9813ffc3d20955))
- Add Play random file action and option to include subfolders when playing next/previous/random file ([b6a3733](https://github.com/vzhd1701/gridplayer/commit/b6a3733db34f90c466b8ba6b4d683e5f08fa924a)), ([88ba4e5](https://github.com/vzhd1701/gridplayer/commit/88ba4e556d053bda36caef8e7fd208b9913b97e8))
- Add option to reopen last playlist on startup ([ad042aa](https://github.com/vzhd1701/gridplayer/commit/ad042aaaaf1e3766f60d1af59235a3ad6d7c04fe))
- Add option to set step size for seek and zoom ([efe8cc3](https://github.com/vzhd1701/gridplayer/commit/efe8cc31309bf2d6fe557d0e1261ece58874ba5b))
- Add "Copy path/URL" ([349a7f2](https://github.com/vzhd1701/gridplayer/commit/349a7f2d153b10306129756a7cf317cb7ea453c4))
- Add sync of zoom and position, play/pause and speed between videos ([3409aa8](https://github.com/vzhd1701/gridplayer/commit/3409aa8532f2380d0a1ca05ef5390c7931f4b173))
- Add zoom to cursor and zoom to selection ([831e1f3](https://github.com/vzhd1701/gridplayer/commit/831e1f38f76c636ab93595abd28c774409e12e72)), ([609b26e](https://github.com/vzhd1701/gridplayer/commit/609b26eefdf99325b623128bf34b2a3281b152a4))
- Add bookmarks ([6ac2ba2](https://github.com/vzhd1701/gridplayer/commit/6ac2ba22d611426b07ce93a2194a53a1502e4c97))
- Add SponsorBlock support with segment markers and auto skip ([31aab30](https://github.com/vzhd1701/gridplayer/commit/31aab306f1e135c56bc28f7d791defee7a544f53))
- Add chapters support, including YouTube chapters via yt-dlp ([6f0920a](https://github.com/vzhd1701/gridplayer/commit/6f0920aa6a690431e7117ac8c99e430d0dcb5436)), ([f76ca7b](https://github.com/vzhd1701/gridplayer/commit/f76ca7b1443be37e1b96627cbc32c919d851e1f7))
- Add Ctrl+wheel as default video zoom keys ([87231c6](https://github.com/vzhd1701/gridplayer/commit/87231c62f1e92d1176a7509a32406274824cced9))
- Add option to align video in its cell and move it around with mouse or dialog ([4560ca8](https://github.com/vzhd1701/gridplayer/commit/4560ca8648d70b1d9c716e11d063388d2564493a)), ([15ffef2](https://github.com/vzhd1701/gridplayer/commit/15ffef219e11bd16206b6474df29b971ea10be28)), ([d51e22b](https://github.com/vzhd1701/gridplayer/commit/d51e22b97ab02b8b31718554595cf92a8051bb66))
- Add option to take screenshots ([af9dbc8](https://github.com/vzhd1701/gridplayer/commit/af9dbc81d7b19b1823150e13ce3592d929082a7d))
- Add option to set deinterlace mode per video ([f6eeea8](https://github.com/vzhd1701/gridplayer/commit/f6eeea8e74ebc81160d74e53f32f3e9a2a71c3e9))
- Add `--platform` command line argument to force xcb or wayland on linux ([3b19205](https://github.com/vzhd1701/gridplayer/commit/3b192051738050add5b35f858c642929fae13431))
- Add browser impersonation for yt-dlp, for sites that block non-browser requests (not available in 32-bit Windows build) ([9a4ef05](https://github.com/vzhd1701/gridplayer/commit/9a4ef05a54d0a835fe07592d0d42cc0c89208dae))
- Add option to select audio output device per video ([c02a4b6](https://github.com/vzhd1701/gridplayer/commit/c02a4b639801ec8278eaa57848541efef13a9ec6))
- Add subtitles support with track selection, external subtitle files, encoding and style settings ([470e40c](https://github.com/vzhd1701/gridplayer/commit/470e40c56ee7067a8e43f3ae9e48d54c38452b2b)), ([f433b35](https://github.com/vzhd1701/gridplayer/commit/f433b3539f598059a346573f7e0d7adb4822136c)), ([58f370d](https://github.com/vzhd1701/gridplayer/commit/58f370d66ad2c389951276d61aeb438a4bba0ab3))
- Add option to set audio delay ([f6d46da](https://github.com/vzhd1701/gridplayer/commit/f6d46dad02eb3620a2bfdf4ee98f7e0675533632))
- Add option to attach external audio tracks ([30ddff9](https://github.com/vzhd1701/gridplayer/commit/30ddff9deb9272d0adb695a5c9a3dd98d434f591)), ([efea4fb](https://github.com/vzhd1701/gridplayer/commit/efea4fb44e2c70448fc921420af09cec47e6cfbf))
- Add option to set JS runtime path for yt-dlp, improve its auto detection ([ad13b69](https://github.com/vzhd1701/gridplayer/commit/ad13b69e530b34488001d52c3a41df5d3abc37a3))
- Add network and yt-dlp checks in settings ([9e16e83](https://github.com/vzhd1701/gridplayer/commit/9e16e83fb453026d2281cd20ad1ec91623a536fd)), ([7b1abd6](https://github.com/vzhd1701/gridplayer/commit/7b1abd6c557e11fd9fafb3b58a3da2b6604b5cb8))
- Add network settings: HTTP/SOCKS proxy, user agent, request timeout, force IPv4 and TLS verification ([d22ea68](https://github.com/vzhd1701/gridplayer/commit/d22ea6800fe25982b8bc045da84665c2282871f6))
- Add support for cookies exported from a browser, used by both yt-dlp and streamlink ([c3ba278](https://github.com/vzhd1701/gridplayer/commit/c3ba2785014a0515e11dbad7ba8786974fa699b9))
- Add option to pick a preferred audio track language, with support for multi-language streams ([6d4e987](https://github.com/vzhd1701/gridplayer/commit/6d4e98796ea26ab57831c3dfdf9644b6db2917b4)), ([b40dd6d](https://github.com/vzhd1701/gridplayer/commit/b40dd6dde5d5126b5f0854f9062c848000d7e2d9)), ([117b2ea](https://github.com/vzhd1701/gridplayer/commit/117b2ea5a7f8571fd16949f52add8b4d714f9cb4))
- Add auto mode for stream quality, picking the quality that fits the pane size ([654e906](https://github.com/vzhd1701/gridplayer/commit/654e9069dedc4873db8848fae2acf37608c5df99)), ([1a34d3b](https://github.com/vzhd1701/gridplayer/commit/1a34d3ba8397e110ebafdfccbcd5c64a02a77a35))
- Add option to retry a stream when it fails to load ([5450670](https://github.com/vzhd1701/gridplayer/commit/545067034c1f778739173b0f33caea86fb4f9ef2))
- Add single process software video decode mode ([dcf7ef4](https://github.com/vzhd1701/gridplayer/commit/dcf7ef49544787a6e540d4c23edfd97a84ba5b8a))
- Add option to save video paths relative to the playlist file ([9c4a9d3](https://github.com/vzhd1701/gridplayer/commit/9c4a9d3196ca3db3418216bc9bff6079ffa3c760))
- Add option to set custom portable user data dir via GP_USER_DATA_DIR env variable or --user-data-dir command line argument ([4b9d525](https://github.com/vzhd1701/gridplayer/commit/4b9d5253f9367d642cf641b5c038b660cee5b497))
- Add stopped video state ([848487b](https://github.com/vzhd1701/gridplayer/commit/848487b7d6d552229a4b503fdf5cbdac6995e373))
- Add "set crop" dialog ([0949a9b](https://github.com/vzhd1701/gridplayer/commit/0949a9b0db80985baad2ba0338179a7275e403af)), ([6178829](https://github.com/vzhd1701/gridplayer/commit/617882919a12cdc630e517a3fc45d929520597b4))
- Allow setting Video defaults for rate, scale, volume, color and crop ([177599c](https://github.com/vzhd1701/gridplayer/commit/177599ccdd608978123ed47cab7a649032bed35d))
- Add explicit per-playlist settings with global defaults, marked in Settings when the open playlist has its own value ([fb80dfa](https://github.com/vzhd1701/gridplayer/commit/fb80dfac99df633024bef6738c2cf59c4aed9671)), ([d7fb67f](https://github.com/vzhd1701/gridplayer/commit/d7fb67fe44d7823003500dde61ca7100381b0d50))
- Add "force native drag-n-drop for in-window drag" settings flag on linux ([08d91be](https://github.com/vzhd1701/gridplayer/commit/08d91bedaf78676b81b102a554489125de01be20))
- Add option to replace video on drag-n-drop while holding modifier key (default: shift) ([b8affe3](https://github.com/vzhd1701/gridplayer/commit/b8affe37f2bb0feef9e196c079db0901010125d3))
- Add visual drag-n-drop indicators with option to drop before/after ([98b674f](https://github.com/vzhd1701/gridplayer/commit/98b674fadb866688086232a652b9a468d097d4ad)), ([7912ea3](https://github.com/vzhd1701/gridplayer/commit/7912ea3c50cbc86f61c1891a54a77df64d253f46))
- Add option to start with maximized window ([74282df](https://github.com/vzhd1701/gridplayer/commit/74282df433867e45c7da95d10875979770933024))
- Add option to start in fullscreen mode ([02cb6fd](https://github.com/vzhd1701/gridplayer/commit/02cb6fd04272f8356a0223b031737f4addc21c62))
- Add option to manually select app color scheme ([6a59985](https://github.com/vzhd1701/gridplayer/commit/6a59985855ae5471a3a6d1d75a89829003764bfd))
- Add option to disable overlay ([2c7163f](https://github.com/vzhd1701/gridplayer/commit/2c7163f34231bb1180e57d296d00f7b7f6121030))
- Add shortcuts editor ([fa22fa7](https://github.com/vzhd1701/gridplayer/commit/fa22fa7d8767f580f701c7a5f0677b704330c5a7)), ([fcfce4a](https://github.com/vzhd1701/gridplayer/commit/fcfce4a5d6c6e4660d827a67927089ecadc0a2b4)), ([f1c6af0](https://github.com/vzhd1701/gridplayer/commit/f1c6af02ab955dbaa5a469e121ba160513549e3f))
- Add "save playlist as" option ([7cb07dd](https://github.com/vzhd1701/gridplayer/commit/7cb07dd7a275d5d82996aacd5ad2dcc6c8be7647))

### Fixed

- Make dragging the seek bar smoother with VLC, and keep seek-synced videos together while dragging ([#164](https://github.com/vzhd1701/gridplayer/issues/164)) ([92309b1](https://github.com/vzhd1701/gridplayer/commit/92309b16f452e595ffc7543ec2c3e635c8358ef2)), ([8af91b0](https://github.com/vzhd1701/gridplayer/commit/8af91b005bebc3a613f328a900349117a8e82096))
- Say briefly why a file or link can't be opened, instead of dropping it silently or crashing on an unreachable network share ([#240](https://github.com/vzhd1701/gridplayer/issues/240)) ([dfd4612](https://github.com/vzhd1701/gridplayer/commit/dfd46128238bd4567332bd5a70952b35965bc392)), ([c371f05](https://github.com/vzhd1701/gridplayer/commit/c371f056b297b5e30aaf14472af81cf01092959b)), ([603e948](https://github.com/vzhd1701/gridplayer/commit/603e948e49bab96b599f62a128383922bc862e19))
- Step frame by frame correctly through variable frame rate videos with MPV ([#305](https://github.com/vzhd1701/gridplayer/issues/305)) ([f69cbe5](https://github.com/vzhd1701/gridplayer/commit/f69cbe5761bf75e58ada61852e3ab480ec66d64b))
- Fix the first stream taking up to half a minute to start on some Macs ([7a41ad2](https://github.com/vzhd1701/gridplayer/commit/7a41ad2261d0d3f85453b89eca10929340207ebe))
- Fix videos stuttering while the mouse moves over them ([b958c14](https://github.com/vzhd1701/gridplayer/commit/b958c144bdb04f840779e863dcee3676bb23365e)), ([faaf96d](https://github.com/vzhd1701/gridplayer/commit/faaf96d916faaa13fa9a82668007566e7e530db6))
- Fix signed-in YouTube videos stopping after a minute, reload network videos that stall or start over, say when a stream's sound fails ([679c92c](https://github.com/vzhd1701/gridplayer/commit/679c92c63ce54b3e310790597398a1d16a9a9071)), ([19f9461](https://github.com/vzhd1701/gridplayer/commit/19f946138e81e73cf9d69b64490d045d1448a2a0)), ([d16ce76](https://github.com/vzhd1701/gridplayer/commit/d16ce7691e9f543d8a50817e2a888652af720d22))
- Fix macOS calling the downloaded app damaged ([e706f7c](https://github.com/vzhd1701/gridplayer/commit/e706f7c9a475161e06203d4c3eca34d010768388))
- Fix black video for turned files with VLC Software on macOS ([351e2a7](https://github.com/vzhd1701/gridplayer/commit/351e2a780d58b6cd21689544169838a70e7c6e5e))
- Open many links at once faster ([e7f92c9](https://github.com/vzhd1701/gridplayer/commit/e7f92c90697f920613c020b857e8dff20ed742ac))
- Fix keys reaching a closed video, and a crash on right-click after Reload All ([401a665](https://github.com/vzhd1701/gridplayer/commit/401a665a3f267c2fe2dce8155bb6a642197ed846)), ([bbbcfa8](https://github.com/vzhd1701/gridplayer/commit/bbbcfa895a57c2f0c637e4cb524f7776d24f8546))
- Stop loops and SponsorBlock skips running up to half a second late ([8ddfae4](https://github.com/vzhd1701/gridplayer/commit/8ddfae40d9bf70c18f19b118cde8cfe52831f2ce))
- Fix memory leaks and possible crash when closing videos, use less memory on Linux ([440ac1c](https://github.com/vzhd1701/gridplayer/commit/440ac1cdb4b850bf7948a44f07b72842e501b6a4)), ([ae64874](https://github.com/vzhd1701/gridplayer/commit/ae64874075bd79f7cb2b677288580545a8b8dc99)), ([6d45407](https://github.com/vzhd1701/gridplayer/commit/6d45407080557c6c659337b00b1fdc151951e1dd))
- Fix the app freezing with VLC in a single process, and its high CPU use on Windows ([c44348b](https://github.com/vzhd1701/gridplayer/commit/c44348b7f4b7bef079b5966bbdc1a582ba0c2c17)), ([6eeb46e](https://github.com/vzhd1701/gridplayer/commit/6eeb46e6290a83a833fbe7bf574dd7ec7d5280c5)), ([f57eb62](https://github.com/vzhd1701/gridplayer/commit/f57eb620463a71b4bcb660e4d71dc0f01688c562))
- Keep mouse drags going on Windows when a window under the pointer changes ([311d112](https://github.com/vzhd1701/gridplayer/commit/311d1128c8b1703b9f77525bf10366fc952e7ad5))
- Show videos with non-square pixels (e.g. DVB channels) in their real shape ([a1cc5e0](https://github.com/vzhd1701/gridplayer/commit/a1cc5e0202e9759ee148a2f7c950588bee7a91b4)), ([60366a5](https://github.com/vzhd1701/gridplayer/commit/60366a5e6c515286e02b75bee5d5c2ff448d41f2)), ([28a63fa](https://github.com/vzhd1701/gridplayer/commit/28a63fab8af8eb6a49a60439f1a05dd372cb1899))
- Avoid crash on mute with VLC PipeWire audio output ([b371603](https://github.com/vzhd1701/gridplayer/commit/b371603a335847972e465965bf122302c15d579f))
- Let previous/next file work while the video is still loading ([7bceaff](https://github.com/vzhd1701/gridplayer/commit/7bceaff9a1acacd927377cc2ac088dabe4c17b2e))
- Skip dropped files the player cannot play ([056d192](https://github.com/vzhd1701/gridplayer/commit/056d192be3436d06ebb2a6a08ba8b5bb6380b245))
- Avoid crashes with custom styles ([0d5b19a](https://github.com/vzhd1701/gridplayer/commit/0d5b19acd8aabe6c36fcd180127f590498c7d903)), ([afac43f](https://github.com/vzhd1701/gridplayer/commit/afac43f9b9d92777588115647ea3e67b9652e013))
- Make wheel actions smoother on touchpads ([d2759d4](https://github.com/vzhd1701/gridplayer/commit/d2759d47d44fd719b7969d23754a1f9604dff704))
- Don't change settings with the mouse wheel while scrolling the settings page ([48e2c9d](https://github.com/vzhd1701/gridplayer/commit/48e2c9d16bcc2aee93c3e1aec322f91766486ab5))
- Allow jumping to timecode with milliseconds ([0aa9abd](https://github.com/vzhd1701/gridplayer/commit/0aa9abda219689f597de8fb4e81137ad9741a140))
- Fix visual glitches in hardware mode when resizing, entering or leaving single mode, pausing live streams and closing a playlist ([50c3d11](https://github.com/vzhd1701/gridplayer/commit/50c3d11b67b739a8da2591ab9165f3a23c45303c)), ([8f5c249](https://github.com/vzhd1701/gridplayer/commit/8f5c249b6c93055aeb9cc9f5c39b7e9c044bf7f6)), ([71d055c](https://github.com/vzhd1701/gridplayer/commit/71d055c224518103274ee2bdb707e829d05a26f1))
- Fix video process crashes, especially on reload, and stop cells getting stuck when a process dies ([0dd178b](https://github.com/vzhd1701/gridplayer/commit/0dd178bc497f20da8d59d5bfe99eed1940b7aac7)), ([7fb0ad3](https://github.com/vzhd1701/gridplayer/commit/7fb0ad372e8c1698f0bf102f58549fed03f9c60f)), ([737fe79](https://github.com/vzhd1701/gridplayer/commit/737fe79619d6f929ede35205a89338a2e8385b12))
- Show video and its overlay only once the first picture is ready, avoiding glitches while loading ([39c76c0](https://github.com/vzhd1701/gridplayer/commit/39c76c00bf487c4d1da03d01a9d9d7834cab6cdc)), ([eb0ccca](https://github.com/vzhd1701/gridplayer/commit/eb0ccca35ea58e78d8cb325a44319d975bb3856e)), ([a9ed083](https://github.com/vzhd1701/gridplayer/commit/a9ed083e362a524362d2478d5c62bbbf64d5f0d4))
- Keep hardware video overlay inside the player window on Windows ([c089cb1](https://github.com/vzhd1701/gridplayer/commit/c089cb19e560787c0dda15649df64683a7a87055))
- Fix blank title and hover label on the opaque overlay ([492ea67](https://github.com/vzhd1701/gridplayer/commit/492ea677a9836bb4784a7c228f2d9034299b3716))
- Fix fit and crop of rotated and zoomed videos ([2cc4fc4](https://github.com/vzhd1701/gridplayer/commit/2cc4fc489d568811e0380fa97d42f8a0e5c2cfcb)), ([7c35ffe](https://github.com/vzhd1701/gridplayer/commit/7c35ffefef03f19c6baa5f49432d79977d072b14))
- Fix network requests failing with urllib3 2.8+ ([ab22135](https://github.com/vzhd1701/gridplayer/commit/ab2213575d92e657ae149356ebb9d025674085fd))
- Show an error instead of loading forever when a video never starts playing ([b0ce4f2](https://github.com/vzhd1701/gridplayer/commit/b0ce4f288c3dd4644f6f47e607d3984085a34976))
- Speed up app startup ([619f30d](https://github.com/vzhd1701/gridplayer/commit/619f30dd5631c43cac474a26100eda017c7d0852))
- Run on xcb (Xwayland) on linux for hardware video, fall back to software video decoding on pure wayland ([3b19205](https://github.com/vzhd1701/gridplayer/commit/3b192051738050add5b35f858c642929fae13431)), ([f5f77c2](https://github.com/vzhd1701/gridplayer/commit/f5f77c27d69167f2b204603414d2d4cba1c9dfc9))
- Play AES-128 encrypted HLS streams ([3b81f84](https://github.com/vzhd1701/gridplayer/commit/3b81f84c146d36034640ffe73782395312b1d557))
- Fix some HLS videos playing only the last minute, failing to load or taken for live streams ([f70eb2f](https://github.com/vzhd1701/gridplayer/commit/f70eb2f7f8106fe968ff1305bad3d240f9b4b350)), ([9525976](https://github.com/vzhd1701/gridplayer/commit/9525976c95d897a1214c5e104c48f766955de173)), ([7cabff8](https://github.com/vzhd1701/gridplayer/commit/7cabff8f045aaf6514c39968a0b056b7f4c634ad))
- Close videos faster while their URL is still resolving ([687ad79](https://github.com/vzhd1701/gridplayer/commit/687ad79beee63be2d44a7fbc6ebeb152ec7daa24))
- Make next/previous frame stepping more accurate ([fa490af](https://github.com/vzhd1701/gridplayer/commit/fa490af19cfb2b45bfdbcfd4f1d7f12e43c1c22c))
- Loop videos seamlessly, even very short clips ([b14e633](https://github.com/vzhd1701/gridplayer/commit/b14e6338c1b868c499ef971ff3b2640cc36dcd99))
- Keep counting playback time past 24 days instead of wrapping to a negative value ([5b61b54](https://github.com/vzhd1701/gridplayer/commit/5b61b5444a82e329b5eab56565114bdcb3d0a2f5))
- Improve streaming stability and seeking ([7d38b0d](https://github.com/vzhd1701/gridplayer/commit/7d38b0d89ff45183f17b21e503db7f6a29f97c58)), ([0964189](https://github.com/vzhd1701/gridplayer/commit/0964189a2668a6cc2ccdeb624223ab6e46954501)), ([5450670](https://github.com/vzhd1701/gridplayer/commit/545067034c1f778739173b0f33caea86fb4f9ef2))
- Force dav1d for AV1 adaptive streams to avoid glitches when seeking ([293b7cb](https://github.com/vzhd1701/gridplayer/commit/293b7cbd7725984bd5d2d6fe95f094dd80bc1411))
- Show bitrates and codecs correctly in the stream quality menu ([ed93371](https://github.com/vzhd1701/gridplayer/commit/ed933713847e4ce78f3cb1222284d9d05ab67098))
- Avoid freeze after changing stream quality ([3da0379](https://github.com/vzhd1701/gridplayer/commit/3da037985b80ebcbafaacd0dde3fd65ae1612f31))
- Play DASH streams that serve audio and video from separate URLs ([8966b77](https://github.com/vzhd1701/gridplayer/commit/8966b775786d965349abbe79561edf1feb6933cd))
- Ensure no orphan processes survive an app crash ([1139940](https://github.com/vzhd1701/gridplayer/commit/11399405e24913c0af5fdf401ca9ca0b17309a7e))
- Speed up video teardown on Windows in hardware mode ([d537b2d](https://github.com/vzhd1701/gridplayer/commit/d537b2dc36aea1ee9cc27cd7cb9addd5c4149ffa))
- Improve window responsiveness in hardware mode ([c4d0977](https://github.com/vzhd1701/gridplayer/commit/c4d0977cde75dbf4c8064d9943cf97b5141dbd3e))
- Improve software decoding mode: faster output, less jitter on static video ([ac435b7](https://github.com/vzhd1701/gridplayer/commit/ac435b78bd1a5a275bd57bbd54d520bc6303da18)), ([3266e68](https://github.com/vzhd1701/gridplayer/commit/3266e68ad2236968f07c8c01947ccf9379092b36))
- Keep the pause state in sync with actual playback ([3b481f6](https://github.com/vzhd1701/gridplayer/commit/3b481f6efc65eb7d5619792bf2cea81310ddf953))
- Optimize software mode output, speed up video loading ([0595343](https://github.com/vzhd1701/gridplayer/commit/05953431021274de0ae3b14ad81c9654a55c0d83))
- Hide glitchy video border on windows (nvidia) and add hw_crop_border_offset option ([7969baa](https://github.com/vzhd1701/gridplayer/commit/7969baa9db9d7ea358ad13ead5ad1970e9705ed1))
- Avoid crashes and freezes on spam play/pause for live streams in HW mode ([9957078](https://github.com/vzhd1701/gridplayer/commit/99570786cc23d18636f68a6e5063c11933a95d4b))
- Allow setting both crop and aspect mode at the same time ([59fa623](https://github.com/vzhd1701/gridplayer/commit/59fa62321410464523169d91bb39004b5f6fa4eb))
- Parse arguments before show to speed up playlist load ([e8f7ca7](https://github.com/vzhd1701/gridplayer/commit/e8f7ca7a59962c6466a1f6c0314a7ba78ccdb3d2))
- Don't start instance listener if single instance is disabled ([6d5d6de](https://github.com/vzhd1701/gridplayer/commit/6d5d6de547f62e5383a27611196df2d8b477edc6))
- Wait for vlc process cleanup on linux to avoid crashes ([04821b1](https://github.com/vzhd1701/gridplayer/commit/04821b1aff7cc761492f2f5ae4c2d74591d63e11))
- Prevent switching to single mode without active video (double click on empty space) ([526210f](https://github.com/vzhd1701/gridplayer/commit/526210f21f2ab8c46e5a250a0ccd114341d6bcba))
- Improve drag n drop on KDE ([a7b2def](https://github.com/vzhd1701/gridplayer/commit/a7b2def2448a9ad3ac6821c23bbb4ed120f0b72b)), ([6e53fad](https://github.com/vzhd1701/gridplayer/commit/6e53fada6fdd3d17890e07402e713b4ca0b6deaf))
- Reset playlist setting to defaults after closing playlist ([fd728f3](https://github.com/vzhd1701/gridplayer/commit/fd728f3f64c2cef240549458c51bdec30801ad62))
- Use setWindowFilePath to update playlist name in window title ([703b6ea](https://github.com/vzhd1701/gridplayer/commit/703b6eab58d71f528c9a4e9e7d1d37dc59e74743))
- Set proper parent to each submenu to avoid crashes on mac ([8ecffe9](https://github.com/vzhd1701/gridplayer/commit/8ecffe93a4d7b1f999e82d963cd99e335d0bc90b))
- Ensure that video is seekable if loaded in paused state ([71615d9](https://github.com/vzhd1701/gridplayer/commit/71615d993d9bb7e71a432ef45fa558be234a9315))
- Improve vlc frame offset detection to avoid glitches with KWin on linux ([03e812b](https://github.com/vzhd1701/gridplayer/commit/03e812b8bc5ac398917cebab1888cad657391470))
- Make loading animation and video status icon transparent ([a52bd47](https://github.com/vzhd1701/gridplayer/commit/a52bd4781677ef8d2fe517990a0e65360fc03989))
- Set overlay opacity on child widgets to avoid clipping glitches on linux ([7d2d5b3](https://github.com/vzhd1701/gridplayer/commit/7d2d5b341c54867082182e71f737f6f8efaf3ace))
- Unset QT_XCB_GL_INTEGRATION on linux to avoid forked process crash ([839bf83](https://github.com/vzhd1701/gridplayer/commit/839bf83394d8d402c36e85b678072b3a5c9e26da))
- Adjust video on vout to ensure correct aspect on video load in Mac and Linux ([878b817](https://github.com/vzhd1701/gridplayer/commit/878b817009bd4b47494996726e39bd2c6b765019))
- Add compositor detection on linux to avoid black overlay ([e22e91c](https://github.com/vzhd1701/gridplayer/commit/e22e91cc8dd9fc2562483317d2368097c93dfe65))
- Add newly saved playlist into recent list ([1682959](https://github.com/vzhd1701/gridplayer/commit/16829599d0b864e1659036ba49b62f95cdf2ca6d))
- Improve system color theme sync on linux and windows ([d012824](https://github.com/vzhd1701/gridplayer/commit/d012824c4964b6890b3be859503db66408c505a2)), ([e41cc36](https://github.com/vzhd1701/gridplayer/commit/e41cc361967d7f9cb405718d51bb68ba3801d5a3)), ([ab062b3](https://github.com/vzhd1701/gridplayer/commit/ab062b340ddd00352262b6402aa621472359faf4))
- Unify app style and colors ([61d90b0](https://github.com/vzhd1701/gridplayer/commit/61d90b04df15e31d67ed4bb9b2de9269a420e375))
- Improve language selection section in settings ([65bc49d](https://github.com/vzhd1701/gridplayer/commit/65bc49da7c32edc48552bd67976ac089877ca33b))
- Avoid memory leaks on menus ([bbde797](https://github.com/vzhd1701/gridplayer/commit/bbde7977ede3694d68ec629f68fe9da494f692b4))
- Handle invalid track metadata and duplicate closes ([#319](https://github.com/vzhd1701/gridplayer/issues/319)) ([b0ade83](https://github.com/vzhd1701/gridplayer/commit/b0ade837afaecb86b77fe4ced0f4c0a4935568bf))
- Improve missing libvlc handling ([fd4539f](https://github.com/vzhd1701/gridplayer/commit/fd4539f80742fa0bf70c850cf3a41c39e4bc843c))
- Check if action is enabled on invoke to keep hotkeys always active ([5a18d0c](https://github.com/vzhd1701/gridplayer/commit/5a18d0c48a99bd82fa19fffcdeb12e789a696339))

## [0.5.5] - 2026-07-24

### Added

- Native Apple Silicon (arm64) macOS build support, with arch-aware build scripts and a `BUILD_MACOS_ARCH` override for Intel (`x86_64`) builds ([de4a54a](https://github.com/vzhd1701/gridplayer/commit/de4a54a))
- Czech, Norwegian, Swedish, Taiwanese, Vietnamese translations ([fd35bf2](https://github.com/vzhd1701/gridplayer/commit/fd35bf2cac5e8f9a222635ad4c09bf043ad71bdf)), ([c52c5de](https://github.com/vzhd1701/gridplayer/commit/c52c5de8ca055f2b22bb108b4ef048a2861f86be)), ([0867eea](https://github.com/vzhd1701/gridplayer/commit/0867eea48a2cbbdb154fb9ca5fe1f1c79fd58767))

### Fixed

- Update translations ([c52c5de](https://github.com/vzhd1701/gridplayer/commit/c52c5de8ca055f2b22bb108b4ef048a2861f86be))
- Update streamlink and yt-dlp ([8e172e5](https://github.com/vzhd1701/gridplayer/commit/8e172e5))
- Avoid checkbox shrinking in language select dialog ([d510a80](https://github.com/vzhd1701/gridplayer/commit/d510a809ce76a3d3eff312c4ac01b3b3a7ec4566))
- Force load app icon to avoid default icon on Windows 11 ([51d0d92](https://github.com/vzhd1701/gridplayer/commit/51d0d92cfe75efdc8a15d16874dd246fee658c57))
- Restore URI parsing for playlists ([b02b31b](https://github.com/vzhd1701/gridplayer/commit/b02b31bd3be7e0fbaa278dee1d9740835f005635)), closes [#294](https://github.com/vzhd1701/gridplayer/issues/294) [#311](https://github.com/vzhd1701/gridplayer/issues/311)
- Show error when picking missing local video from recent list ([de03e3b](https://github.com/vzhd1701/gridplayer/commit/de03e3b12969e625acdc35609cbea1c33583de54))
- Improve file validation when importing from clipboard ([7ca8208](https://github.com/vzhd1701/gridplayer/commit/7ca820875c772e4d3c839c00369d635f8f4cac98)), closes [#296](https://github.com/vzhd1701/gridplayer/issues/296)
- Safeguard playback position updates ([52c706d](https://github.com/vzhd1701/gridplayer/commit/52c706d3c106dc8ae2b50a36ba09a90a581c23c4)), closes [#309](https://github.com/vzhd1701/gridplayer/issues/309)

## [0.5.4] - 2025-11-24

### Added

- Allow rtmp protocol ([#165](https://github.com/vzhd1701/gridplayer/issues/165)) ([939dd5a](https://github.com/vzhd1701/gridplayer/commit/939dd5a5235e8a852aa1b0e51b00538923a5bbbe))

### Fixed

- Update streamlink, yt-dlp and minimum python version ([#271](https://github.com/vzhd1701/gridplayer/issues/271)) ([763745c](https://github.com/vzhd1701/gridplayer/commit/763745c987beb0e333e3521a362f0f00bf1af6d9))

## [0.5.3] - 2023-10-17

### Added

- Option to crop video ([8b1fba3](https://github.com/vzhd1701/gridplayer/commit/8b1fba3658fc9af7cac3c6604342a71165a6e455))

### Fixed

- Update yt-dlp and Streamlink ([c5790f2](https://github.com/vzhd1701/gridplayer/commit/c5790f231173b965369d8afc1a205e884323e2cd))
- Update translations ([48ff112](https://github.com/vzhd1701/gridplayer/commit/48ff1125236f1c0ac76620fb4c32c1bc97d8f235))
- Prevent video distortion when rotation is enabled ([d0dc5be](https://github.com/vzhd1701/gridplayer/commit/d0dc5bee1ea7c54cabc9985a4f3e3b7ccda0868f))
- Add h265 and hevc to video extensions ([6cbc01f](https://github.com/vzhd1701/gridplayer/commit/6cbc01ffdfd3ded6acd7cfebcf942c1f0031a0bd))
- Allow opening any files ([c775315](https://github.com/vzhd1701/gridplayer/commit/c775315df5bcb3ed4e635cd8465a9272a1020a1d)), closes [#170](https://github.com/vzhd1701/gridplayer/issues/170)
- Increase maximum zoom scale to 10 (max for VLC) ([3a346fb](https://github.com/vzhd1701/gridplayer/commit/3a346fbc51f727816293d4cc6b6ddafccad808af))

## [0.5.2] - 2023-08-23

### Fixed

- Update yt-dlp and Streamlink ([442f71f](https://github.com/vzhd1701/gridplayer/commit/442f71fe3dcf6254b9bfb7a750752dcaff7733fd))
- Show stream bitrate and codec name if parsed by yt-dlp ([75f84cd](https://github.com/vzhd1701/gridplayer/commit/75f84cd6149690d804cb265262e3e5b4f35716a3))
- Retry if HLS video time is not initialized ([66c6e48](https://github.com/vzhd1701/gridplayer/commit/66c6e48940a793e7647efb3fbf2cb95294b68b15))
- Fix compatibility with new Streamlink API ([90c3adc](https://github.com/vzhd1701/gridplayer/commit/90c3adc1cfd083f7ad78237db1946828669fcef6))
- Fix m3u8 format generated by HLS proxy ([b12e370](https://github.com/vzhd1701/gridplayer/commit/b12e37026ff7558da8e1a8a6dbd8d2d5265eeb3d))
- Fix relay proxy chunked encoding ([57e5aef](https://github.com/vzhd1701/gridplayer/commit/57e5aef3efa2aaa13cca79d6a246e0daa0e2f639))

## [0.5.1] - 2023-06-05

### Added

- Option to transform video (rotate, mirror, transpose) ([236b989](https://github.com/vzhd1701/gridplayer/commit/236b9895b9fc9b5ba7b9ccda503271466a108103))

### Fixed

- Update translations ([042e3b7](https://github.com/vzhd1701/gridplayer/commit/042e3b7b8716ffd1a0c6b851c089af49700a38fc))
- Prevent video freeze on MacOS ([fe37336](https://github.com/vzhd1701/gridplayer/commit/fe3733606e78e30c1245e7126cda842cc847d94f))
- Access URL directly if yt-dlp reports a direct link ([6aa0a13](https://github.com/vzhd1701/gridplayer/commit/6aa0a1397db68311cf3295e53ddc83d4a996b4d6))
- Add support for relative paths ([884b687](https://github.com/vzhd1701/gridplayer/commit/884b687d4b0a85bcef6eb63bae6865c4e24d7dd8))
- Filter video streams only if preferred quality is configured ([f9a98bf](https://github.com/vzhd1701/gridplayer/commit/f9a98bf9f712a2d80a12c6d03c5aef84127002dc))

## [0.5.0] - 2023-05-18

### Added

- Arabic translation ([7cf8b06](https://github.com/vzhd1701/gridplayer/commit/7cf8b06a240c576c30d5cc4bb2f7f29f5fa1ef02))
- Chinese Simplified translation ([681c403](https://github.com/vzhd1701/gridplayer/commit/681c403235eaad95d3b5c43b6a141f171caabb80))
- Dutch translation ([d27d47a](https://github.com/vzhd1701/gridplayer/commit/d27d47a45aaabfa1c79183609cae775406923b67))
- French translation ([aa5d48a](https://github.com/vzhd1701/gridplayer/commit/aa5d48af693af359d1673ad86b4293b9d79de387))
- German translation ([11f9136](https://github.com/vzhd1701/gridplayer/commit/11f913651c97a4451aa1b1cc6500102483f116eb))
- Italian translation ([b16b0b3](https://github.com/vzhd1701/gridplayer/commit/b16b0b34f28d1669cc3b47806c5a8fbd64ed739e))
- Japanese translation ([79876de](https://github.com/vzhd1701/gridplayer/commit/79876defe67bd3d7c4cf8114c41cfd4218293b59))
- Korean translation ([61423ea](https://github.com/vzhd1701/gridplayer/commit/61423ea46584352bf9216e049712979ba7afaa60))
- Polish translation ([06d2fc3](https://github.com/vzhd1701/gridplayer/commit/06d2fc353ba0b70043da10875394ef89d79dda21))
- Portuguese, Brazilian translation ([b16d352](https://github.com/vzhd1701/gridplayer/commit/b16d3525f937c4fca5a515d8eb1b4a18af117f3e))
- Spanish translation ([3b76290](https://github.com/vzhd1701/gridplayer/commit/3b762903401be985d8e6ef7c7d07638687002918))
- Option to paste files/links from clipboard ([f300c22](https://github.com/vzhd1701/gridplayer/commit/f300c228f0f992537c5faeeac164137f7376d702))
- Option to select audio mode (stereo, mono, etc) ([ef9be61](https://github.com/vzhd1701/gridplayer/commit/ef9be61c0eed96820334c7677c3509d4fe6bad0b))
- Option to select audio only stream when available ([b77e409](https://github.com/vzhd1701/gridplayer/commit/b77e4093244da2d8a2124292ae8d3f9504fb1e3b))
- Option to select audio/video track ([009917f](https://github.com/vzhd1701/gridplayer/commit/009917f4fe3e00b453f68dc926cdac317383a13c))
- Stay on top setting ([1227bab](https://github.com/vzhd1701/gridplayer/commit/1227bab6369adf8e9a83069d508bee6ae7000cb7))
- Recent list support for videos/playlists ([48acba1](https://github.com/vzhd1701/gridplayer/commit/48acba1db0ac5fb73eee528106682b5756daf9f3))
- Single mode switch in context menu ([faf8d5f](https://github.com/vzhd1701/gridplayer/commit/faf8d5f22e5741ce9fd97c222ec786c91ab3a1d0))
- Volume controls in context menu ([f749821](https://github.com/vzhd1701/gridplayer/commit/f7498218b5a64bdfe4ad64bf60d78fce8ca2b7bc))

### Fixed

- Update yt-dlp and Streamlink ([635aaf5](https://github.com/vzhd1701/gridplayer/commit/635aaf5a26e43a061c08108cd42dbe14bf756e02))
- Terminate child processes on app exit (Windows) ([5045337](https://github.com/vzhd1701/gridplayer/commit/50453373d425df0f5b903af7f11a8b4100827c6e))
- Reorganize context menu ([3070fd5](https://github.com/vzhd1701/gridplayer/commit/3070fd53b9e16cf5ec0e70b92aad9b08b2934c8c))
- Avoid moving overlay during paintEvent to prevent app crash ([10b141b](https://github.com/vzhd1701/gridplayer/commit/10b141b0f75277eaa53b35c637fc3af2e3465772))
- Avoid rare exception on app close ([1968173](https://github.com/vzhd1701/gridplayer/commit/19681731e50544a84be46721a3f431a25cb76dc9))
- Avoid wide text cramming on main screen ([f4b63be](https://github.com/vzhd1701/gridplayer/commit/f4b63befc8488c1fd1845cceb257f3f0e068b5a9))
- Disable video controls if no video track ([c439ce2](https://github.com/vzhd1701/gridplayer/commit/c439ce2529b4b4282a0ed25aa95ccd5fdcbf1f82))
- Crash on missing VLC ([d76b089](https://github.com/vzhd1701/gridplayer/commit/d76b08944003322d7abe70181f8e5d090a4488d9)), closes [#112](https://github.com/vzhd1701/gridplayer/issues/112)
- Crash when loop start/end unset in playlist ([c2b7b34](https://github.com/vzhd1701/gridplayer/commit/c2b7b340dcfcd52ac34a3d2d10b8f77b19c18663))
- Crash when opening a playlist ([d1bb3ae](https://github.com/vzhd1701/gridplayer/commit/d1bb3ae95056710bc5a327bb544171e1e80c5533))
- Icon glitches ([cab0eed](https://github.com/vzhd1701/gridplayer/commit/cab0eed6b3ed9fa488538b3207b3127dcce0ec6f))
- Hide FPS from track description if it's empty ([ca3dd61](https://github.com/vzhd1701/gridplayer/commit/ca3dd6150c9618e9f42abe4566b125dd7ac1af32))
- Hide volume button if no audio tracks ([f4ce4cd](https://github.com/vzhd1701/gridplayer/commit/f4ce4cd20d885f318d4cc5fcdcbfc3e711654823))
- Kill process silently on KeyboardInterrupt ([92ccfd7](https://github.com/vzhd1701/gridplayer/commit/92ccfd712ecbbb714d9193f2624841945dcb4ad6))
- Loop videos via VLC playlist to avoid abrupt video stop ([7247d57](https://github.com/vzhd1701/gridplayer/commit/7247d5738b43b26bf3ebd4960d8d47d2d6bbc284))
- Make context menu scrollable if it exceeds screen size ([fa0f741](https://github.com/vzhd1701/gridplayer/commit/fa0f7414bf208ca75c33a9f4c631646b0cbc5b64))
- Prevent missing overlay in SW mode ([28378f7](https://github.com/vzhd1701/gridplayer/commit/28378f7f668436e4b05cf5d453e8bc3dd5abf0d4))
- Update icon for [ALL] ([c80c759](https://github.com/vzhd1701/gridplayer/commit/c80c759bc60052b408c30d2ebff661f208a4ec63))
- Use different font color for disabled context menu entries ([1ca5863](https://github.com/vzhd1701/gridplayer/commit/1ca58638604af1b7bb904bc4ba08506a03023699))

## [0.4.3] - 2022-07-18

### Fixed

- Update yt-dlp to 2022.07.18 ([b206753](https://github.com/vzhd1701/gridplayer/commit/b206753))
- Prevent video double initialization ([0e7824d](https://github.com/vzhd1701/gridplayer/commit/0e7824d))
- Add missing VLC plugins (Windows) ([c9ff21e](https://github.com/vzhd1701/gridplayer/commit/c9ff21e))

## [0.4.2] - 2022-07-16

### Fixed

- Prevent timeout when loading HLS streams directly ([f5b8164](https://github.com/vzhd1701/gridplayer/commit/f5b8164111aa11bfb9188cde059694e71ed10a05))
- Improve overlay workarounds for Linux ([70963b5](https://github.com/vzhd1701/gridplayer/commit/70963b5ee71bd08d7b5bb9284e5629de0af3262b))

## [0.4.1] - 2022-07-15

### Fixed

- Add fix setting for overlay appearing on top of other windows with some window managers (Linux) ([748e79d](https://github.com/vzhd1701/gridplayer/commit/748e79dfef9b2c4adddb353b0444ae14a41b7786))
- Fix transparency mask for opaque overlay (Linux) ([542a6fb](https://github.com/vzhd1701/gridplayer/commit/542a6fbc6fca9d57afcd8cbc03acfbd6f73f9999))

## [0.4.0] - 2022-07-14

### Added

- New setting to control URL resolver priority ([fc72744](https://github.com/vzhd1701/gridplayer/commit/fc7274428c1af496be30ab84dc2fc673691d7e40), [47150b6](https://github.com/vzhd1701/gridplayer/commit/47150b6b87114028c9aece370c2d03994e0db30a))
- New setting to show overlay border for active video ([60d513d](https://github.com/vzhd1701/gridplayer/commit/60d513dff01192152547281b2bbb20ec72c92259))
- New setting to control video init timeout ([7346792](https://github.com/vzhd1701/gridplayer/commit/7346792a97287098a0a4bfa6e64ebbda83d320c4))
- New setting to limit log file size ([71c4fdc](https://github.com/vzhd1701/gridplayer/commit/71c4fdc991e95538161ba9b41f3195a08bbc15e9))
- New setting to set custom VLC options ([8ee6424](https://github.com/vzhd1701/gridplayer/commit/8ee6424efc7774d9bc6d80e15e89043d72b005fe))
- New option to set auto reload timer for live videos ([305e890](https://github.com/vzhd1701/gridplayer/commit/305e89044f84eb1d3af91eabaeb74f2f77adf846))
- Added paste button to add urls dialog ([0ebcfa4](https://github.com/vzhd1701/gridplayer/commit/0ebcfa4d72c6f0292e294bcf165c58b965b14176))

### Changed

- Overhauled settings dialog ([6fc329e](https://github.com/vzhd1701/gridplayer/commit/6fc329ef1154de6959ba5974979b662e6d02bf45), [704dd98](https://github.com/vzhd1701/gridplayer/commit/704dd98cf4a686237a842153ea0f3f88a1859f5a), [3d82901](https://github.com/vzhd1701/gridplayer/commit/3d829016add15f1c3e35dd4078bc14f8e0a4ad03))
- Visual style is now same for every OS ([d24832a](https://github.com/vzhd1701/gridplayer/commit/d24832a4c1b9dd0436685241c088ef44dceec455), [54a4772](https://github.com/vzhd1701/gridplayer/commit/54a4772c0a3be48c3bb3b3da7e89c457b7860ccc))

### Fixed

- Improved streaming URLs playback ([021e61a](https://github.com/vzhd1701/gridplayer/commit/021e61a6a0fe23b3fe3b70d272d83e9d48165ae2), [8c33a6f](https://github.com/vzhd1701/gridplayer/commit/8c33a6f339ca5ad9e2406c20848cd13084e809c2))
- Improved video init timeouts ([7492565](https://github.com/vzhd1701/gridplayer/commit/749256584b57519d80bd5705f855d587e06d4e8d), [c174be5](https://github.com/vzhd1701/gridplayer/commit/c174be5b933fafa363a7358b99a8f25467272be5))
- Improved video init speed ([8408551](https://github.com/vzhd1701/gridplayer/commit/84085514e96659cf57b267bea3f2bfa5b429b12a))
- Avoid crash on bulk seek (seconds) ([ef72d6a](https://github.com/vzhd1701/gridplayer/commit/ef72d6a5a487eeabdc9c0a625f434d748f5087b5)), closes [#59](https://github.com/vzhd1701/gridplayer/issues/59)
- Set video aspect & scale on video load ([d80bec3](https://github.com/vzhd1701/gridplayer/commit/d80bec3703aebc00b039647926f0baeb72527ce3))
- Prevent overlay from showing above other windows (Linux) ([98caea7](https://github.com/vzhd1701/gridplayer/commit/98caea76126ecdfd9704ae72639a8d895e369f84))
- Show black screen instead of error if pause snapshot fail (livestreams) ([9ba942d](https://github.com/vzhd1701/gridplayer/commit/9ba942d81c110f9f27a12f1f5621f00f72ae5556))
- Avoid exception on malformed VLC log message ([5f0c23d](https://github.com/vzhd1701/gridplayer/commit/5f0c23dbe9eb9c197d1b089fda732c72508cb9b6))
- Added missing header title for file dialogs ([c950928](https://github.com/vzhd1701/gridplayer/commit/c95092868846b3388eec7efb28f71f52d3d913cf))

## [0.3.0] - 2022-06-24

### Added

- Support for streaming URLs, which allows playing any URL that is supported by [streamlink](https://github.com/streamlink/streamlink) or [yt-dlp](https://github.com/yt-dlp/yt-dlp), plus mms, mmsh, rtp, rtsp and udp protocols ([9425343](https://github.com/vzhd1701/gridplayer/commit/9425343450bc282aecbc1456cbc03c81d3e7d80e))
- Support for audio files ([8507bcb](https://github.com/vzhd1701/gridplayer/commit/8507bcb69ed4a1e708036f6ab896d92e770acc60))
- Playlist state snapshots, which allow keeping multiple grid & video presets ([2b19e97](https://github.com/vzhd1701/gridplayer/commit/2b19e97bc9bfe0e22b507ec87d36a8b05f7ec9a0))
- New command to sync other videos according to active video position or timecode ([90a0449](https://github.com/vzhd1701/gridplayer/commit/90a04498ef84d55ec373c5f827a4d86f8278a03e))
- New command that allows jumping to video time percent ([9e2a377](https://github.com/vzhd1701/gridplayer/commit/9e2a3777ccab1ab3636ea1fcad0bd61f8a5ace51))
- New command that allows jumping to video timecode ([59cc6cc](https://github.com/vzhd1701/gridplayer/commit/59cc6cc8cfb9cf12aafefcbcb14226fd865746b5))
- New command to shuffle video blocks ([2d040da](https://github.com/vzhd1701/gridplayer/commit/2d040da20c0fa35b72dfa34a8908211f2a402e87))
- New command to reload videos (useful in case of network errors) ([8861b73](https://github.com/vzhd1701/gridplayer/commit/8861b73e806c21db3318a9730a00f116696c6734))
- Option to seek sync using timecode ([37b3e34](https://github.com/vzhd1701/gridplayer/commit/37b3e34b9792e5a5ea5f36942bd6e51512d2270e))
- Option to cancel when closing unsaved playlist ([4254a7a](https://github.com/vzhd1701/gridplayer/commit/4254a7a272292bcefae9510b5f642a6128bc0f59))
- Playlist settings to disable pausing videos with left mouse click & seeking using mouse wheel ([b3b9bde](https://github.com/vzhd1701/gridplayer/commit/b3b9bde5de3df485c211384a4b5318a0ded8d994))
- Info label that displays video loading status ([4c14188](https://github.com/vzhd1701/gridplayer/commit/4c141886fa3535b91bd546cce1418a73878bfdec))
- Animation while video is loading ([d874bea](https://github.com/vzhd1701/gridplayer/commit/d874bea367a2130dcbd20b7952a5ddb628201a13))
- Animation for status change on play/pause button, will appear mostly when pausing/unpausing live streams ([432f933](https://github.com/vzhd1701/gridplayer/commit/432f93392336c8d6ed0effc66e7a09718e583bf0))
- Installer file associations and context menu option (Windows)

### Changed

- Videos opened via file explorer or command line will be added to the current playlist ([857d959](https://github.com/vzhd1701/gridplayer/commit/857d959727abf9e41578618030481c6fd0f662a3))
- All single video commands & options are now in sync with bulk commands ([26150bd](https://github.com/vzhd1701/gridplayer/commit/26150bd3d680beb1c3f8d345afed1887b71dadd0), [3ea89b5](https://github.com/vzhd1701/gridplayer/commit/3ea89b5fb1bd1560d4a4db600a686bed2f99212b), [56f7465](https://github.com/vzhd1701/gridplayer/commit/56f7465d6a770d45a3399fde8316ee2a30876135))
- Single video command hotkeys are all mirrored with Shift+ equivalents for bulk commands
- Improved context menu visual style ([9d3e489](https://github.com/vzhd1701/gridplayer/commit/9d3e48967c65c37a63f7d25e2afe3c05eac10832), [e764ce2](https://github.com/vzhd1701/gridplayer/commit/e764ce2ea18c2700150c1a429e95d85e1f58f578))
- Improved settings window visual style (MacOS) ([aaf9d6b](https://github.com/vzhd1701/gridplayer/commit/aaf9d6b3fcfdf2ab4928eefb26007261b8046c15))
- Improved video startup speed ([8311e7c](https://github.com/vzhd1701/gridplayer/commit/8311e7ce352039db9b81efd2553e662d16d81d64))
- Imporved application shutdown speed ([18f48a5](https://github.com/vzhd1701/gridplayer/commit/18f48a5a7d8d53f13170347abad46d5bebc005a1), [6454fa2](https://github.com/vzhd1701/gridplayer/commit/6454fa290eea0e0ecaaee7983758d78d1c58d9c0))
- Optimized some context menu icons ([4f9a908](https://github.com/vzhd1701/gridplayer/commit/4f9a9085f5c0646eaf6847fd72421de5fd30f0d0))

### Fixed

- Fix drag-n-drop between different player instances ([38c8235](https://github.com/vzhd1701/gridplayer/commit/38c82353f966c8abb32aa98be62a0d1714a2af1d)), closes [#49](https://github.com/vzhd1701/gridplayer/issues/49)
- Fix crash on bad setting ([8ce0d4b](https://github.com/vzhd1701/gridplayer/commit/8ce0d4b5c539079cc6dbc7ee8ea76ecbb7098108))
- Fix minor stability & performance issues

## [0.2.2] - 2022-04-09

### Added

- Hungarian translation ([5cd6892](https://github.com/vzhd1701/gridplayer/commit/5cd68929ce72954738005f044a77b956298c71cc))
- New option to control warning about unsaved playlist changes ([380ad92](https://github.com/vzhd1701/gridplayer/commit/380ad9219254edc588d939eadd2a6f1d041ab0a0))

### Fixed

- Fix crash on some setups ([2334439](https://github.com/vzhd1701/gridplayer/commit/233443916c5727a8f287bf18e8ca47dcd8a2f6bf)), closes [#40](https://github.com/vzhd1701/gridplayer/issues/40)
- Unpause videos when window is restored ([8c82293](https://github.com/vzhd1701/gridplayer/commit/8c82293c8e3b77dc65f4124cfd8e85979046f1a9))

## [0.2.1] - 2022-02-03

### Added

- Ability to switch focus using keyboard ([f441f88](https://github.com/vzhd1701/gridplayer/commit/f441f88569db3548c0bd5f1825f4622b6de8ace0))

### Fixed

- Fix handling files with uppercase extension ([74e8648](https://github.com/vzhd1701/gridplayer/commit/74e8648b68ecc8ad2b20846570d7ac49897211f5))
- Prevent error when opening second instance without arguments ([3c33209](https://github.com/vzhd1701/gridplayer/commit/3c33209dd427a0de8cb55cb05075341ea3c81759)), closes [#23](https://github.com/vzhd1701/gridplayer/issues/23)

## [0.2.0] - 2021-12-29

### Added

- Internationalization support ([2c436e6](https://github.com/vzhd1701/gridplayer/commit/2c436e60c66101405204520c164f0a9f460d110e))
- New option to disable overlay timeout ([4d0782a](https://github.com/vzhd1701/gridplayer/commit/4d0782aa1ee46c20068bc9022ac2cee6e8c9a966))
- New option to loop through videos in directory ([cd78f48](https://github.com/vzhd1701/gridplayer/commit/cd78f48ff0466226951a5e4449e66f4cbad84d8e))
- New option to rename videos and set custom color ([a2cba33](https://github.com/vzhd1701/gridplayer/commit/a2cba335c7cc45995b4d5f204cff1b1b5d8b36f7))
- Russian translation ([e1d81c3](https://github.com/vzhd1701/gridplayer/commit/e1d81c33bdd29fcd3b045dc01f0deef707f738ce))

### Fixed

- Fix name for about dialog ([c9bbda5](https://github.com/vzhd1701/gridplayer/commit/c9bbda5ca2088352c67444c4442953e8c411d4a9))

## [0.1.6] - 2021-12-01

### Fixed

- Fix UI scaling with high DPI ([ddbf005](https://github.com/vzhd1701/gridplayer/commit/ddbf005447971b631e8fc5aebceb982a2ee5fd3c))

## [0.1.5] - 2021-11-22

### Added

- New option to synchronize seek ([b85c554](https://github.com/vzhd1701/gridplayer/commit/b85c554b6086e127e71df390bf59ef9c62225a1d))
- Ability to seek while dragging cursor ([a3a7024](https://github.com/vzhd1701/gridplayer/commit/a3a7024834a9a152e178099cd53183ec485bd854))

### Fixed

- Added missing library to avoid startup error (windows) ([0193ee8](https://github.com/vzhd1701/gridplayer/commit/0193ee870102dbf909b2bd6dc9127d5a260c9c15))

## [0.1.4] - 2021-11-15

### Fixed

- Fix error when opening some formats (ts, wmv) ([4c8b19c](https://github.com/vzhd1701/gridplayer/commit/4c8b19cba10050fb775a8c82b69099894905560a))

## [0.1.3] - 2021-11-09

### Added

- Missing jump seek actions ([caac5f5](https://github.com/vzhd1701/gridplayer/commit/caac5f5f6d924ecf6de530d90827ed4e641afb46))
- Fit grid modes ([c19b22d](https://github.com/vzhd1701/gridplayer/commit/c19b22d725ed0137e5cdcb6bd3aa187392f9584a))
- Grid size adjustment ([1dd4d61](https://github.com/vzhd1701/gridplayer/commit/1dd4d6116880c0ae12b14dbfa0d8a198493e125f))

### Fixed

- Fix hardware decoding in MacOS ([899ca3b](https://github.com/vzhd1701/gridplayer/commit/899ca3b97aafa93a72dd3c8c5fa7c7b696e3ebdf))

## [0.1.2] - 2021-11-01

### Fixed

- Fix random loop context menu icon ([347bbde](https://github.com/vzhd1701/gridplayer/commit/347bbde7e47dc4dbe7915f17f9a591a87c86f754))
- Prevent cursor from hiding while dragging ([b08f360](https://github.com/vzhd1701/gridplayer/commit/b08f3607f6d186ed7b9c8f1b5eab69f82862ee48))
- Prevent double click on overlay buttons ([b8d59f8](https://github.com/vzhd1701/gridplayer/commit/b8d59f8a59a1f94b20038d504ae8815bb797f314))
- Show source video overlay when dragging ([c33e7e0](https://github.com/vzhd1701/gridplayer/commit/c33e7e0305f448f1ea57d96aed0537227fbe1f8e))
- Fix adding files from context menu
- Prevent window from going background on drag-n-drop

## [0.1.1] - 2021-10-19

### Added

- Dark mode compatibility ([cd778e2](https://github.com/vzhd1701/gridplayer/commit/cd778e2b3841cfb0d2c28a74ee8134f43009c072))
- Better message if VLC is not installed ([9b23823](https://github.com/vzhd1701/gridplayer/commit/9b23823864a102715d48d6fb149cbf2469ff6673))

### Fixed

- Added special setting to fix KDE black screen bug ([0997d3c](https://github.com/vzhd1701/gridplayer/commit/0997d3c377219b085c3088825a8a2d4ff34b6384))
- Prevent accidental playlist overwrite if placeholder is not available ([f686e6e](https://github.com/vzhd1701/gridplayer/commit/f686e6e05031764f262ce74e20ec43e6589387be))

## [0.1.0] - (2021-10-13)

### Added

- Initial release

[Unreleased]: https://github.com/vzhd1701/gridplayer/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/vzhd1701/gridplayer/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/vzhd1701/gridplayer/compare/v0.5.5...v0.6.0
[0.5.5]: https://github.com/vzhd1701/gridplayer/compare/v0.5.4...v0.5.5
[0.5.4]: https://github.com/vzhd1701/gridplayer/compare/v0.5.3...v0.5.4
[0.5.3]: https://github.com/vzhd1701/gridplayer/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/vzhd1701/gridplayer/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/vzhd1701/gridplayer/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/vzhd1701/gridplayer/compare/v0.4.3...v0.5.0
[0.4.3]: https://github.com/vzhd1701/gridplayer/compare/v0.4.2...v0.4.3
[0.4.2]: https://github.com/vzhd1701/gridplayer/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/vzhd1701/gridplayer/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/vzhd1701/gridplayer/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/vzhd1701/gridplayer/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/vzhd1701/gridplayer/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/vzhd1701/gridplayer/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/vzhd1701/gridplayer/compare/v0.1.6...v0.2.0
[0.1.6]: https://github.com/vzhd1701/gridplayer/compare/v0.1.5...v0.1.6
[0.1.5]: https://github.com/vzhd1701/gridplayer/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/vzhd1701/gridplayer/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/vzhd1701/gridplayer/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/vzhd1701/gridplayer/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/vzhd1701/gridplayer/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/vzhd1701/gridplayer/releases/tag/v0.0.1
