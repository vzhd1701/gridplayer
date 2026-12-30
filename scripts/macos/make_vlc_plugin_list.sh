#!/bin/bash
# plugins.dat, VLC's list of its plugins, where VLC came without it, as
# VideoLAN's arm64 .dmg does: each start of VLC then opens all 335 plugins to
# see what they are, over a second with the window held up, and far longer the
# first time. Written by VLC itself. What the package bundles (build_mac.sh),
# and what CI's macOS tests play with.
#
#   scripts/macos/make_vlc_plugin_list.sh VLC_DIR    (holding lib and plugins)

set -euo pipefail

[ $# -eq 1 ] || { echo "usage: $0 VLC_DIR" >&2; exit 1; }

VLC_DIR="$1"
PLUGIN_LIST="$VLC_DIR/plugins/plugins.dat"

if [ -f "$PLUGIN_LIST" ]; then
    echo "VLC has its plugin list"
    exit 0
fi

# of the plugins' architecture, as it loads them
python3 - "$VLC_DIR" <<'PY'
import ctypes
import os
import sys

vlc_dir = sys.argv[1]
os.environ["VLC_PLUGIN_PATH"] = f"{vlc_dir}/plugins"

# libvlc asks for it by @rpath
ctypes.CDLL(f"{vlc_dir}/lib/libvlccore.dylib")
libvlc = ctypes.CDLL(f"{vlc_dir}/lib/libvlc.dylib")
libvlc.libvlc_new.restype = ctypes.c_void_p
libvlc.libvlc_release.argtypes = [ctypes.c_void_p]

args = (ctypes.c_char_p * 2)(b"--quiet", b"--reset-plugins-cache")
vlc = libvlc.libvlc_new(len(args), args)
if vlc is None:
    sys.exit("VLC didn't start")
libvlc.libvlc_release(vlc)
PY

# VLC says nothing where it couldn't write it
[ -s "$PLUGIN_LIST" ] || { echo "VLC wrote no plugin list" >&2; exit 1; }

echo "VLC's plugin list made"
