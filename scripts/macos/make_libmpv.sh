#!/bin/bash
# libmpv.2.dylib for one architecture, in BUILD_DIR/libmpv-ARCH, from
# MPVKit's GPL build (see scripts/pyinstaller/libmpv_mac.txt): its static
# libraries linked into one library exporting only mpv's API and needing
# only what macOS has. Not on macOS 10.15 and 11: VLC plays there. What the
# package bundles (build_mac.sh), and what CI's macOS tests play with.
#
#   scripts/macos/make_libmpv.sh ARCH BUILD_DIR    (ARCH: x86_64 or arm64)

set -euo pipefail

die() {
    printf '%s\n' "$*" >&2
    exit 1
}

[ $# -eq 2 ] || die "usage: $0 ARCH BUILD_DIR"

APP_TARGET_ARCH="$1"
BUILD_DIR="$2"

LIBMPV_MIN_MACOS="12.0"
LIBMPV_LIST="$(dirname "$0")/../pyinstaller/libmpv_mac.txt"
LIBMPV_PARTS="$BUILD_DIR/mpvkit"
LIBMPV_EMBED_SRC="$BUILD_DIR/libmpv-$APP_TARGET_ARCH"

macos_slice() {
    local name="$1"
    local file

    # a framework's binary or a .a: whatever lipo reads, for this architecture
    while IFS= read -r -d '' file; do
        if lipo -archs "$file" 2> /dev/null | grep -w "$APP_TARGET_ARCH" > /dev/null; then
            echo "$file"
            return
        fi
    done < <(find "$LIBMPV_PARTS/x/$name" -path '*/macos-*' -type f -print0)

    die "No macOS $APP_TARGET_ARCH library in $name"
}

if [ ! -f "$LIBMPV_EMBED_SRC/libmpv.2.dylib" ]; then
    LIBMPV_LIBS="$LIBMPV_PARTS/lib-$APP_TARGET_ARCH"
    rm -rf "$LIBMPV_LIBS" "$LIBMPV_EMBED_SRC.part"
    mkdir -p "$LIBMPV_PARTS/zips" "$LIBMPV_PARTS/x" "$LIBMPV_LIBS" "$LIBMPV_EMBED_SRC.part"

    while read -r name url sha256; do
        case "$name" in "" | "#"*) continue ;; esac

        zip="$LIBMPV_PARTS/zips/$name.zip"
        if [ ! -f "$zip" ]; then
            wget -q -O "$zip.part" "$url"
            mv "$zip.part" "$zip"
        fi
        echo "$sha256 *$zip" | shasum -a 256 -c -

        if [ ! -d "$LIBMPV_PARTS/x/$name" ]; then
            unzip -q "$zip" -d "$LIBMPV_PARTS/x/$name.part"
            mv "$LIBMPV_PARTS/x/$name.part" "$LIBMPV_PARTS/x/$name"
        fi

        slice="$(macos_slice "$name")"
        if [ "$(lipo -archs "$slice")" = "$APP_TARGET_ARCH" ]; then
            cp "$slice" "$LIBMPV_LIBS/$name.a"
        else
            lipo "$slice" -thin "$APP_TARGET_ARCH" -output "$LIBMPV_LIBS/$name.a"
        fi
    done < "$LIBMPV_LIST"

    echo "_mpv_*" > "$LIBMPV_PARTS/exports.txt"

    LIBMPV_DEPS=()
    for lib in "$LIBMPV_LIBS"/*.a; do
        [ "$(basename "$lib")" = "Libmpv-GPL.a" ] || LIBMPV_DEPS+=("$lib")
    done

    # mpv's macOS parts are Swift: the system's Swift libraries, and the
    # toolchain's for what the system has none of
    SWIFT_TOOLCHAIN_LIBS="$(dirname "$(xcrun --find swiftc)")/../lib/swift/macosx"

    xcrun clang -dynamiclib -arch "$APP_TARGET_ARCH" -mmacosx-version-min="$LIBMPV_MIN_MACOS" \
        -o "$LIBMPV_EMBED_SRC.part/libmpv.2.dylib" -install_name @rpath/libmpv.2.dylib \
        -Wl,-force_load,"$LIBMPV_LIBS/Libmpv-GPL.a" "${LIBMPV_DEPS[@]}" \
        -Wl,-exported_symbols_list,"$LIBMPV_PARTS/exports.txt" -Wl,-dead_strip_dylibs \
        -L"$(xcrun --show-sdk-path)/usr/lib/swift" -L"$SWIFT_TOOLCHAIN_LIBS" -Wl,-rpath,/usr/lib/swift \
        -framework AVFoundation -framework AudioToolbox -framework CoreAudio \
        -framework CoreFoundation -framework CoreMedia -framework CoreVideo \
        -framework VideoToolbox -framework Metal -framework IOSurface \
        -framework QuartzCore -framework Cocoa -framework IOKit -framework OpenGL \
        -framework CoreText -framework CoreGraphics -framework Security \
        -framework SystemConfiguration -framework MediaPlayer -framework Carbon \
        -framework ApplicationServices -framework GameController \
        -lbz2 -liconv -lexpat -lresolv -lxml2 -lz -lc++

    # mpv's API there, and nothing of its own to find beside it (no grep -q:
    # with pipefail, nm cut off by it would fail the check)
    nm -gU "$LIBMPV_EMBED_SRC.part/libmpv.2.dylib" | grep " _mpv_create$" > /dev/null \
        || die "libmpv.2.dylib has no mpv_create"
    if otool -L "$LIBMPV_EMBED_SRC.part/libmpv.2.dylib" | tail -n +3 \
        | grep -vE "^\s+(/System/Library/|/usr/lib/)"; then
        die "libmpv.2.dylib needs libraries macOS doesn't have (above)"
    fi

    mv "$LIBMPV_EMBED_SRC.part" "$LIBMPV_EMBED_SRC"
fi
