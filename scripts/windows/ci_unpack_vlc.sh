#!/bin/bash
# CI's Windows tests on arm64: the VLC the package bundles, for
# BUILD_WIN_ARCH, unpacked into build/vlc and given to the app by
# PYTHON_VLC_LIB_PATH. Chocolatey has only the x64 VLC, which an arm64
# Python can't load.

set -e

. "scripts/windows/vlc_pins.sh"

mkdir -p build/vlc
curl -fsSL -o "build/$VLC_ARCHIVE" "$VLC_URL"
echo "$VLC_SHA256 *build/$VLC_ARCHIVE" | sha256sum -c -
# Windows' own tar, which reads zip: the arm64 image's Git Bash has no
# unzip (2026-12-12)
"$(cygpath -S)/tar.exe" -xf "build/$VLC_ARCHIVE" -C build/vlc

libvlc="$PWD/build/vlc/vlc-$VLC_VERSION/libvlc.dll"
test -f "$libvlc"

# VLC's list of its plugins, made as for the package (build_win.sh): the zip
# comes without. Each start of VLC loaded every plugin to see what it is, and
# the 83rd in one process ended it (exit code 3221226505)
plugins="$(dirname "$libvlc")/plugins"
"$(dirname "$libvlc")/vlc-cache-gen.exe" "$(cygpath -w "$plugins")"
test -f "$plugins/plugins.dat"

echo "PYTHON_VLC_LIB_PATH=$(cygpath -w "$libvlc")" >> "$GITHUB_ENV"
