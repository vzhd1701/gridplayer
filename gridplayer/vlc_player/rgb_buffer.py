import ctypes
from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock
from typing import Protocol, Self

from gridplayer.multiprocess.safe_shared_memory import AnyLock

# A frame takes milliseconds to write. The writer can be another process,
# though, and one that dies holding the lock never gives it back.
FRAME_LOCK_TIMEOUT_S = 1.0


@contextmanager
def holding(lock: AnyLock) -> Generator[bool]:
    """Hold the lock if it comes within the timeout; says whether it did."""

    is_locked = lock.acquire(timeout=FRAME_LOCK_TIMEOUT_S)
    try:
        yield is_locked
    finally:
        if is_locked:
            lock.release()


class FrameMemory(Protocol):
    """What the frames are in."""

    @property
    def buf(self) -> memoryview | None: ...


class FrameBuffer(Protocol):
    """A frame buffer, in this process or shared with another: SafeSharedMemory."""

    @property
    def lock(self) -> AnyLock: ...

    @property
    def size(self) -> int | None: ...

    @property
    def ptr(self) -> ctypes.c_void_p | None: ...

    @property
    def memory(self) -> FrameMemory: ...

    def allocate(self, size: int) -> None: ...

    def attach(self, size: int) -> None: ...

    def close(self) -> None: ...

    def __enter__(self) -> object: ...

    def __exit__(self, *exc: object) -> None: ...


class InProcessRgbBuffer:
    """RGB32 frame buffer in this process. Same duck type as SafeSharedMemory."""

    def __init__(self) -> None:
        self.lock = Lock()
        self._data = bytearray()
        self._holder: ctypes.Array[ctypes.c_char] | None = None
        self._retired: tuple[ctypes.Array[ctypes.c_char] | None, bytearray] | None = (
            None
        )
        self._ptr: ctypes.c_void_p | None = None

    @property
    def size(self) -> int:
        return len(self._data)

    def allocate(self, size: int) -> None:
        """Make sure the buffer holds at least ``size`` bytes.

        It is never made smaller. A video output on its way out still copies
        frames of the size it was set up with, and shrinking underneath one
        puts that copy past the end of the buffer.
        """

        if size <= len(self._data):
            return

        data = bytearray(size)
        holder = (ctypes.c_char * size).from_buffer(data)

        # the buffer we just left is kept one round longer, for whoever has
        # not noticed yet that we moved on
        self._retired = (self._holder, self._data)

        self._data = data
        self._holder = holder
        # Not ctypes.cast: it puts the holder in its own _objects, a cycle
        # only the garbage collector frees, and the frame with it, a while
        # after. The holder above is what keeps the frame.
        self._ptr = ctypes.c_void_p(ctypes.addressof(holder))

    def attach(self, size: int) -> None:
        """Nothing to follow: reader and writer share this object itself."""

    def close(self) -> None:
        self._ptr = None
        self._holder = None
        self._retired = None
        self._data = bytearray()

    @property
    def ptr(self) -> ctypes.c_void_p | None:
        return self._ptr

    @property
    def memory(self) -> Self:
        return self

    @property
    def buf(self) -> memoryview:
        return memoryview(self._data)

    def __enter__(self) -> Self:
        self.lock.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.lock.release()


class FrameReader:
    """The reader's own copy of the latest frame, refilled in place.

    A fresh bytes object per frame costs an allocation the size of the frame,
    which is most of what the copy costs. The buffer here is kept instead and
    only replaced when the frame size changes, never resized: the QImage on
    show still points into the one it was made from.

    Refilling the buffer that is on show is only safe on the thread that
    paints it, so read() belongs there too. Called from any other thread it
    would write a frame into the picture while it is being drawn.

    The copy is a memoryview slice assignment, so Python checks both ends
    against the objects themselves and refuses a size that doesn't match
    rather than trusting the arithmetic.
    """

    def __init__(self) -> None:
        self._buf: bytearray | None = None

    def read(
        self, shared_memory: FrameBuffer, width: int, height: int
    ) -> bytearray | None:
        """Copy the frame out, or return None when the buffer can't hold it.

        Only ``width * height * 4`` bytes are taken, which is the frame as
        the decoder lays it out; the buffer only ever grows and can be much
        bigger than that.
        """

        size = width * height * 4

        with holding(shared_memory.lock) as is_locked:
            if not is_locked:
                return None

            frame = shared_memory.memory.buf
            if frame is None or len(frame) < size:
                return None

            if self._buf is None or len(self._buf) != size:
                self._buf = bytearray(size)

            memoryview(self._buf)[:] = frame[:size]

        return self._buf

    def clear(self) -> None:
        self._buf = None
