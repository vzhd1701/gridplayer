# The libmpv the Windows package bundles, for BUILD_WIN_ARCH (x64, the
# default, or arm64).
# Sourced by scripts/pyinstaller/build_win.sh and by CI's Windows tests.

# shinchiro's libmpv builds, the ones mpv.io points to for Windows. GitHub
# keeps only the last month of them, the SourceForge mirror keeps a weekly
# one for good, so it comes from there. SourceForge publishes no hashes:
# these are of the files as downloaded.
LIBMPV_BUILD="20261108-git-55d3feb45c"

# The Vulkan loader, vulkan-1.dll, which that libmpv takes to load at all:
# only a GPU driver or the Vulkan runtime puts it in System32, so a VM may
# have none (#343). LunarG's Vulkan runtime, of the Khronos loader; its
# hashes are those LunarG lists (vulkan.lunarg.com/sdk/files.json)
VULKAN_RT_VERSION="1.4.363.0"

case "${BUILD_WIN_ARCH:-x64}" in
    x64)
        LIBMPV_ARCHIVE="mpv-dev-x86_64-$LIBMPV_BUILD.7z"
        LIBMPV_SHA256="7c147cb7ceaba717414e782ef4398de728f679db6e86daaa8aeb175670cb7994"
        VULKAN_RT_ARCHIVE="VulkanRT-X64-$VULKAN_RT_VERSION-Components.zip"
        VULKAN_RT_SHA256="a25a927aa8b9f0371048f1861cf88ac3b9bc9b1fb332c42d897c8ab32695769a"
        VULKAN_RT_URL="https://sdk.lunarg.com/sdk/download/$VULKAN_RT_VERSION/windows/$VULKAN_RT_ARCHIVE"
        VULKAN_RT_LOADER="VulkanRT-X64-$VULKAN_RT_VERSION-Components/x64/vulkan-1.dll"
        ;;
    arm64)
        LIBMPV_ARCHIVE="mpv-dev-aarch64-$LIBMPV_BUILD.7z"
        LIBMPV_SHA256="f7d3b2d97d07b5758cb277412ed95dc55aac2112397b6d06161d0b58c3e941fc"
        VULKAN_RT_ARCHIVE="VulkanRT-ARM64-$VULKAN_RT_VERSION-Components.zip"
        VULKAN_RT_SHA256="fede2cc8b62e55d3b0607019e1f8ca612bc663ae9301be5de10a52329a552271"
        VULKAN_RT_URL="https://sdk.lunarg.com/sdk/download/$VULKAN_RT_VERSION/warm/$VULKAN_RT_ARCHIVE"
        VULKAN_RT_LOADER="VulkanRT-ARM64-$VULKAN_RT_VERSION-Components/vulkan-1.dll"
        ;;
    *)
        echo "Unsupported Windows architecture: $BUILD_WIN_ARCH" >&2
        exit 1
        ;;
esac

LIBMPV_URL="https://downloads.sourceforge.net/project/mpv-player-windows/libmpv/$LIBMPV_ARCHIVE"
# the mpv commit the build is of, which GitHub takes short
LIBMPV_COMMIT="${LIBMPV_BUILD##*-git-}"
