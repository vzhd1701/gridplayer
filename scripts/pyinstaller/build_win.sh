#!/bin/bash

set -e

SCRIPT_DIR="$( cd "$( dirname $0 )" && pwd )"

. "scripts/init_app_vars.sh"

# x64 (the default) or arm64, BUILD_WIN_ARCH, each built by a Python of its
# own architecture: PyInstaller makes a package for the one it runs on. No
# 32-bit: Qt 6 has no 32-bit Windows build
BUILD_ARCH="$APP_TARGET_ARCH_SUFFIX"

# which VLC, also what CI's Windows arm64 tests play with
BUILD_WIN_ARCH="$APP_TARGET_ARCH" . "scripts/windows/vlc_pins.sh"

# the Python that builds it, as sysconfig names its own architecture
# (platform.machine() names the CPU's, even to an x64 Python run on arm64)
case "$APP_TARGET_ARCH" in
    x64)
        PYTHON_PLATFORM="win-amd64"
        ;;
    arm64)
        PYTHON_PLATFORM="win-arm64"
        ;;
esac

assert_python_arch() {
    local platform
    platform=$("$1" -c 'import sysconfig; print(sysconfig.get_platform())')
    if [ "$platform" != "$PYTHON_PLATFORM" ]; then
        die "$1 is $platform, but BUILD_WIN_ARCH=$APP_TARGET_ARCH takes $PYTHON_PLATFORM: use a native $APP_TARGET_ARCH Python."
    fi
}
PYINSTALLER_VERSION="6.22.3"

# which libmpv, also what CI's Windows tests play with
BUILD_WIN_ARCH="$APP_TARGET_ARCH" . "scripts/windows/libmpv_pins.sh"

mkdir -p "$BUILD_DIR"

# the one the venv is made with, before it's kept for good, and the venv's
assert_python_arch python3
init_venv "$BUILD_DIR/venv-pyinstaller-$APP_TARGET_ARCH"
assert_python_arch python

# Reduce size by installing src version of pydantic
export PIP_NO_BINARY="pydantic"

pip install -r "$BUILD_DIR/requirements.txt"
pip install pyinstaller=="$PYINSTALLER_VERSION"

# Copy icons to build dir
cp "$RESOURCES_DIR/icons/main/sys/windows.ico" "$BUILD_DIR/main.ico"
cp "$RESOURCES_DIR/icons/playlist/sys/windows.ico" "$BUILD_DIR/mime.ico"

# Make version_info
copy_with_app_vars "$SCRIPT_DIR/version_info.py" "$BUILD_DIR"

copy_with_app_vars "$SCRIPT_DIR/pyinstaller_win.spec" "$BUILD_DIR/$APP_NAME.spec"

pyinstaller --clean --noconfirm "$BUILD_DIR/$APP_NAME.spec"

# Post-build
# =============

echo "Embedding VLC"

# each architecture's apart, should one build dir make both
VLC_EMBED_SRC=$(realpath "$BUILD_DIR")/libVLC-$APP_TARGET_ARCH
VLC_ZIP="$BUILD_DIR/vlc-$APP_TARGET_ARCH.zip"
VLC_UNPACKED="$BUILD_DIR/vlc-$APP_TARGET_ARCH"

if [ ! -d "$VLC_EMBED_SRC" ]; then
    # Downloaded to a side name first, so a broken download is not kept
    # as the zip by the next run
    if [ ! -f "$VLC_ZIP" ]; then
        wget -q -O "$VLC_ZIP.part" "$VLC_URL"
        echo "$VLC_SHA256 *$VLC_ZIP.part" | sha256sum -c -
        mv "$VLC_ZIP.part" "$VLC_ZIP"
    fi

    rm -rf "$VLC_UNPACKED"
    7z x -y -o"$VLC_UNPACKED" "$VLC_ZIP" > /dev/null

    mkdir -p "$VLC_EMBED_SRC/plugins"

    mkdir "$VLC_EMBED_SRC/plugins/audio_output"

    cp "$VLC_UNPACKED"/vlc-*/plugins/audio_output/libdirectsound_plugin.dll "$VLC_EMBED_SRC/plugins/audio_output"

    cp -a "$VLC_UNPACKED"/vlc-*/plugins/access "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/audio_filter "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/audio_mixer "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/codec "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/demux "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/misc "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/packetizer "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/stream_filter "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/video_chroma "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/video_output "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/d3d9 "$VLC_EMBED_SRC/plugins"
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/d3d11 "$VLC_EMBED_SRC/plugins"

    mkdir -p "$VLC_EMBED_SRC/plugins/video_filter"
    cp "$VLC_UNPACKED"/vlc-*/plugins/video_filter/libtransform_plugin.dll "$VLC_EMBED_SRC/plugins/video_filter"

    # Subtitles need both of these, and neither says so when it is missing:
    # the track is decoded and selected, and nothing is ever drawn.
    # blend composites the subpicture onto the frame, scale fits bitmap
    # subtitles (DVD, PGS) to it.
    cp "$VLC_UNPACKED"/vlc-*/plugins/video_filter/libblend_plugin.dll "$VLC_EMBED_SRC/plugins/video_filter"
    cp "$VLC_UNPACKED"/vlc-*/plugins/video_filter/libscale_plugin.dll "$VLC_EMBED_SRC/plugins/video_filter"

    # freetype draws the text ones
    cp -a "$VLC_UNPACKED"/vlc-*/plugins/text_renderer "$VLC_EMBED_SRC/plugins"

    "$VLC_UNPACKED"/vlc-*/vlc-cache-gen.exe "$VLC_EMBED_SRC/plugins"

    cp -a "$VLC_UNPACKED"/vlc-*/libvlc.dll "$VLC_EMBED_SRC"
    cp -a "$VLC_UNPACKED"/vlc-*/libvlccore.dll "$VLC_EMBED_SRC"
fi

if [ ! -d "$DIST_DIR/$APP_NAME/libVLC" ]; then
    mv "$VLC_EMBED_SRC" "$DIST_DIR/$APP_NAME/libVLC"
fi

echo "Embedding libmpv"

# libmpv-2.dll is all of it, ffmpeg and the rest built in
LIBMPV_EMBED_SRC="$BUILD_DIR/libmpv-$BUILD_ARCH"

if [ ! -d "$LIBMPV_EMBED_SRC" ]; then
    if [ ! -f "$BUILD_DIR/$LIBMPV_ARCHIVE" ]; then
        wget -q -O "$BUILD_DIR/$LIBMPV_ARCHIVE.part" "$LIBMPV_URL"
        mv "$BUILD_DIR/$LIBMPV_ARCHIVE.part" "$BUILD_DIR/$LIBMPV_ARCHIVE"
    fi

    echo "$LIBMPV_SHA256 *$BUILD_DIR/$LIBMPV_ARCHIVE" | sha256sum -c -

    mkdir -p "$LIBMPV_EMBED_SRC.part"
    7z e -y -o"$LIBMPV_EMBED_SRC.part" "$BUILD_DIR/$LIBMPV_ARCHIVE" libmpv-2.dll
    mv "$LIBMPV_EMBED_SRC.part" "$LIBMPV_EMBED_SRC"
fi

if [ ! -d "$DIST_DIR/$APP_NAME/libmpv" ]; then
    cp -a "$LIBMPV_EMBED_SRC" "$DIST_DIR/$APP_NAME/libmpv"
fi

echo "Embedding the Vulkan loader"

# in a folder of its own, where Windows doesn't look: the app loads it only
# where the system has no vulkan-1.dll (gridplayer/mpv_player/libmpv.py)
VULKAN_RT_EMBED_SRC="$BUILD_DIR/vulkan-rt-$BUILD_ARCH-$VULKAN_RT_VERSION"

if [ ! -d "$VULKAN_RT_EMBED_SRC" ]; then
    if [ ! -f "$BUILD_DIR/$VULKAN_RT_ARCHIVE" ]; then
        wget -q -O "$BUILD_DIR/$VULKAN_RT_ARCHIVE.part" "$VULKAN_RT_URL"
        echo "$VULKAN_RT_SHA256 *$BUILD_DIR/$VULKAN_RT_ARCHIVE.part" | sha256sum -c -
        mv "$BUILD_DIR/$VULKAN_RT_ARCHIVE.part" "$BUILD_DIR/$VULKAN_RT_ARCHIVE"
    fi

    mkdir -p "$VULKAN_RT_EMBED_SRC.part"
    # 7z says nothing when the file isn't there: an empty one is a failure
    7z e -so "$BUILD_DIR/$VULKAN_RT_ARCHIVE" "$VULKAN_RT_LOADER" > "$VULKAN_RT_EMBED_SRC.part/vulkan-1.dll"
    7z e -so "$BUILD_DIR/$VULKAN_RT_ARCHIVE" "${VULKAN_RT_LOADER%%/*}/VulkanRT-License.txt" > "$VULKAN_RT_EMBED_SRC.part/VulkanRT-License.txt"
    test -s "$VULKAN_RT_EMBED_SRC.part/vulkan-1.dll"
    test -s "$VULKAN_RT_EMBED_SRC.part/VulkanRT-License.txt"
    mv "$VULKAN_RT_EMBED_SRC.part" "$VULKAN_RT_EMBED_SRC"
fi

mkdir -p "$DIST_DIR/$APP_NAME/libmpv/vulkan"
cp "$VULKAN_RT_EMBED_SRC/vulkan-1.dll" "$DIST_DIR/$APP_NAME/libmpv/vulkan"

echo "Adding licences"

# VLC and libmpv are GPL builds: their licences go with them, and where
# their source is
LICENSES_DIR="$DIST_DIR/$APP_NAME/licenses"
LIBMPV_LICENSES="$BUILD_DIR/libmpv-licenses-$LIBMPV_COMMIT"

if [ ! -d "$LIBMPV_LICENSES" ]; then
    mkdir -p "$LIBMPV_LICENSES.part"
    wget -q -O "$LIBMPV_LICENSES.part/mpv-Copyright.txt" "https://raw.githubusercontent.com/mpv-player/mpv/$LIBMPV_COMMIT/Copyright"
    wget -q -O "$LIBMPV_LICENSES.part/mpv-GPL-2.0.txt" "https://raw.githubusercontent.com/mpv-player/mpv/$LIBMPV_COMMIT/LICENSE.GPL"
    mv "$LIBMPV_LICENSES.part" "$LIBMPV_LICENSES"
fi

rm -rf "$LICENSES_DIR"
mkdir -p "$LICENSES_DIR"

cp "$ROOT_DIR/LICENSE" "$LICENSES_DIR/GridPlayer-GPL-3.0.txt"
7z e -so "$VLC_ZIP" "vlc-$VLC_VERSION/COPYING.txt" > "$LICENSES_DIR/VLC-GPL-2.0.txt"
test -s "$LICENSES_DIR/VLC-GPL-2.0.txt"
cp "$LIBMPV_LICENSES"/* "$LICENSES_DIR"
cp "$VULKAN_RT_EMBED_SRC/VulkanRT-License.txt" "$LICENSES_DIR/Vulkan-Runtime-License.txt"

cat > "$LICENSES_DIR/SOURCES.txt" <<EOF
Where the source of what is bundled here is:

GridPlayer $APP_VERSION
    $APP_URL

libmpv ($LIBMPV_ARCHIVE)
    mpv: https://github.com/mpv-player/mpv/tree/$LIBMPV_COMMIT
    built with FFmpeg and the libraries it takes by
    https://github.com/shinchiro/mpv-winbuild-cmake, whose build files name
    each one's source; the build: $LIBMPV_URL

Vulkan loader (libmpv/vulkan/vulkan-1.dll), LunarG's Vulkan runtime $VULKAN_RT_VERSION
    https://github.com/KhronosGroup/Vulkan-Loader
    the build: $VULKAN_RT_URL

VLC $VLC_VERSION (libVLC)
    https://download.videolan.org/pub/videolan/vlc/$VLC_VERSION/vlc-$VLC_VERSION.tar.xz
    the build: $VLC_URL
EOF
