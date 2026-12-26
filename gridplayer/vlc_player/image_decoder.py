import ctypes
import logging
import zlib
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from gridplayer.multiprocess.safe_shared_memory import releasing
from gridplayer.vlc_player.libvlc import vlc

if TYPE_CHECKING:
    from gridplayer.vlc_player.rgb_buffer import FrameBuffer


# vendored VideoFormatCb uses c_char_p for chroma, which ctypes converts to
# bytes so writes never reach VLC. Keep a raw pointer instead.
_VideoFormatCb = ctypes.CFUNCTYPE(
    ctypes.c_uint,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_uint),
    ctypes.POINTER(ctypes.c_uint),
    ctypes.POINTER(ctypes.c_uint),
    ctypes.POINTER(ctypes.c_uint),
)

# Frames are only deduplicated while paused, so this sampling never runs in
# the playing hot path. Stripes are spread over the whole buffer: sampling
# just the start of it only covered the top row of the image, so any source
# with a static top edge (sky, a letterbox bar, a fixed camera) looked
# unchanged and its frames were dropped.
_FRAME_SAMPLE_STRIPES = 64
_FRAME_SAMPLE_STRIPE_SIZE = 1024

# How long stop() waits for the frame lock. Whoever holds it gives it back
# within a frame copy, this only bounds one that never does.
_STOP_LOCK_TIMEOUT = 1.0


class ImageDecoder:
    def __init__(
        self,
        shared_memory: "FrameBuffer",
        frame_ready_cb: Callable[[], object] | None = None,
        size_ready_cb: Callable[[int, int, int], object] | None = None,
    ) -> None:
        super().__init__()

        self._log = logging.getLogger(self.__class__.__name__)

        self.is_paused = True

        self.lock_cb = self.libvlc_lock_callback()
        self.unlock_cb = self.libvlc_unlock_callback()
        self.format_cb = self.libvlc_format_callback()
        self.cleanup_cb = self.libvlc_cleanup_callback()

        self._stopped = False

        self._row_size: int | None = None
        self._width: int | None = None
        self._height: int | None = None

        self._shared_memory = shared_memory
        self._frame_ready_cb = frame_ready_cb
        self._size_ready_cb = size_ready_cb

        self._prev_frame_digest: int | None = None

    def set_frame(self, width: int, height: int) -> bool:
        if width == self._width and height == self._height and self._row_size:
            return True

        self._log.debug(f"Sizing frame buffer for {width}x{height} frame")

        row_size = width * 4

        # VLC hands the buffer to the decoder in lock() and only takes it back
        # in unlock(), so resizing outside that pair moves memory out from
        # under a decoder that is still writing into it. The same lock holds
        # off the reader, whose view of the buffer would otherwise be what
        # keeps the old one from being released at all.
        try:
            with self._shared_memory:
                self._shared_memory.allocate(height * row_size)
        except (OSError, RuntimeError, MemoryError, ValueError) as err:
            # the old buffer is still whatever it was, and too small for this
            # frame, so VLC must not be let near it
            self._log.error(f"Failed to allocate {width}x{height} frame: {err}")
            return False

        self._width = width
        self._height = height
        self._row_size = row_size

        return True

    def attach_media_player(self, media_player: vlc.MediaPlayer) -> None:
        # display=None: VLC 3 vmem copies into our buffer in Prepare (lock/
        # unlock). A Python display callback races that copy on live streams
        # (multiple pooled pictures, one app buffer) and can access-violate.
        media_player.video_set_callbacks(self.lock_cb, self.unlock_cb, None, None)
        media_player.video_set_format_callbacks(self.format_cb, self.cleanup_cb)

    def libvlc_format_callback(self) -> "ctypes._CFunctionType":
        @_VideoFormatCb
        def _cb(
            opaque: int | None,
            chroma: Any,
            width: Any,
            height: Any,
            pitches: Any,
            lines: Any,
        ) -> int:
            if chroma:
                ctypes.memmove(chroma, b"RV32", 4)

            frame_w = width[0]
            frame_h = height[0]
            if not frame_w or not frame_h:
                return 0

            for i in range(5):
                pitches[i] = 0
                lines[i] = 0
            pitches[0] = frame_w * 4
            lines[0] = frame_h

            # 0 tells VLC the format is not usable, which beats letting it
            # decode into a buffer that is the wrong size or already gone
            if not self.set_frame(frame_w, frame_h):
                return 0

            # the buffer size goes along, since it is what tells the reader
            # which buffer this frame is in
            buffer_size = self._shared_memory.size
            if self._size_ready_cb is not None and buffer_size is not None:
                self._size_ready_cb(frame_w, frame_h, buffer_size)
            # VLC's internal vout pool size; lock still uses one app buffer.
            return 3

        return _cb

    def libvlc_cleanup_callback(self) -> "ctypes._CFunctionType":
        @vlc.CallbackDecorators.VideoCleanupCb
        def _cb(opaque: int | None) -> None:
            self._log.debug("vmem format cleanup")

        return _cb

    def libvlc_lock_callback(self) -> "ctypes._CFunctionType":
        @vlc.CallbackDecorators.VideoLockCb
        def _cb(opaque: int | None, planes: Any) -> None:
            self._shared_memory.lock.acquire()
            planes[0] = self._shared_memory.ptr
            for i in range(1, 5):
                planes[i] = None

        return _cb

    def libvlc_unlock_callback(self) -> "ctypes._CFunctionType":
        @vlc.CallbackDecorators.VideoUnlockCb
        def _cb(opaque: int | None, picta: int | None, planes: Any) -> None:
            skip = True
            with releasing(self._shared_memory.lock):
                if self._stopped:
                    skip = True
                elif self.is_paused and not self._is_frame_changed():
                    skip = True
                else:
                    skip = False
            if not skip:
                self._on_unlock()

        return _cb

    def _on_unlock(self) -> None:
        if self._stopped:
            return

        if self._frame_ready_cb is not None:
            self._frame_ready_cb()

    def stop(self) -> None:
        self._log.debug("Stopping image decoder")

        self._stopped = True

        # VLC has been let go of by now, so the lock is held at most by the
        # reader copying a frame out, which in multi-process mode is another
        # process. Releasing it from here took it out from under the reader,
        # whose own release then came on top of ours and raised. A holder that
        # never gives it back is not waited on forever: the mapping closed
        # here is this side's own.
        lock = self._shared_memory.lock
        is_locked = lock.acquire(timeout=_STOP_LOCK_TIMEOUT)
        if not is_locked:
            self._log.warning("Frame lock was not given back, closing without it")

        try:
            self._shared_memory.close()
        finally:
            if is_locked:
                lock.release()

    def _is_frame_changed(self) -> bool:
        # Called from unlock while the memory lock is already held.
        try:
            new_frame_digest = self._frame_digest()
        except (AttributeError, RuntimeError):
            return False

        if new_frame_digest == self._prev_frame_digest:
            return False

        self._prev_frame_digest = new_frame_digest
        return True

    def _frame_digest(self) -> int:
        frame = self._shared_memory.memory.buf
        if frame is None:
            raise RuntimeError("The frame buffer is closed")

        frame_size = len(frame)

        if frame_size <= _FRAME_SAMPLE_STRIPES * _FRAME_SAMPLE_STRIPE_SIZE:
            return zlib.crc32(frame)

        step = frame_size // _FRAME_SAMPLE_STRIPES

        digest = 0
        for offset in range(0, frame_size - _FRAME_SAMPLE_STRIPE_SIZE, step):
            stripe = frame[offset : offset + _FRAME_SAMPLE_STRIPE_SIZE]
            digest = zlib.crc32(stripe, digest)

        return digest
