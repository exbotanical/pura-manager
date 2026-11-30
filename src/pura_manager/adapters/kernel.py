import ctypes
import ctypes.util
import os

# sync_file_range(2) flags; Python's os module binds neither call.
SYNC_FILE_RANGE_WAIT_BEFORE = 1
SYNC_FILE_RANGE_WRITE = 2
SYNC_FILE_RANGE_WAIT_AFTER = 4
SYNC_FILE_RANGE_ALL = (
    SYNC_FILE_RANGE_WAIT_BEFORE | SYNC_FILE_RANGE_WRITE | SYNC_FILE_RANGE_WAIT_AFTER
)
FAILED = -1

_libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
_sync_file_range = _libc.sync_file_range
_sync_file_range.argtypes = (
    ctypes.c_int,
    ctypes.c_int64,
    ctypes.c_int64,
    ctypes.c_uint,
)
_sync_file_range.restype = ctypes.c_int
_syncfs = _libc.syncfs
_syncfs.argtypes = (ctypes.c_int,)
_syncfs.restype = ctypes.c_int


def sync_file_range(descriptor: int, offset: int, nbytes: int, flags: int) -> None:
    if _sync_file_range(descriptor, offset, nbytes, flags) == FAILED:
        _raise_errno()


def syncfs(descriptor: int) -> None:
    """Write back the filesystem of ``descriptor`` and report its writeback errors."""
    if _syncfs(descriptor) == FAILED:
        _raise_errno()


def _raise_errno() -> None:
    number = ctypes.get_errno()
    raise OSError(number, os.strerror(number))
