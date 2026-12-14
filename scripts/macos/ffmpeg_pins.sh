# The ffmpeg CI's macOS tests make their media with, for BUILD_MACOS_ARCH
# (x86_64, the default, or arm64). Sourced by CI.

# Martin Riedl's static builds, with libx264: Homebrew has no Intel bottles
# of most of what its ffmpeg needs and builds them, past a job's hour. The
# SHA-256s are the ones published beside each file.
FFMPEG_VERSION="9.1"

case "${BUILD_MACOS_ARCH:-x86_64}" in
    x86_64)
        FFMPEG_BUILD="amd64/1795212433_$FFMPEG_VERSION"
        FFMPEG_SHA256="35b3d82cccc2c1d644d49d15f5e57eb913a08ef68f798042c90eecec62c51f1e"
        ;;
    arm64)
        FFMPEG_BUILD="arm64/1795207104_$FFMPEG_VERSION"
        FFMPEG_SHA256="1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1"
        ;;
    *)
        echo "Unsupported macOS architecture: $BUILD_MACOS_ARCH" >&2
        exit 1
        ;;
esac

FFMPEG_URL="https://ffmpeg.martin-riedl.de/download/macos/$FFMPEG_BUILD/ffmpeg.zip"
