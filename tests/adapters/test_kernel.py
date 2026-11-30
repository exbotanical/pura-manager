import errno
import os
from typing import TYPE_CHECKING

import pytest

from pura_manager.adapters.kernel import SYNC_FILE_RANGE_ALL, sync_file_range, syncfs

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def test_calls_succeed_on_tmp_file(tmp_path: Path) -> None:
    path = tmp_path / "data"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT)
    try:
        written = os.write(descriptor, b"x" * 8192)
        sync_file_range(descriptor, 0, written, SYNC_FILE_RANGE_ALL)
        syncfs(descriptor)
    finally:
        os.close(descriptor)
    assert path.stat().st_size == 8192


def _errno(call: Callable[[], None]) -> int | None:
    try:
        call()
    except OSError as error:
        return error.errno
    return None


@pytest.mark.parametrize("descriptor", [-1])
def test_bad_fd_raises_oserror(descriptor: int) -> None:
    assert (
        _errno(lambda: syncfs(descriptor)),
        _errno(lambda: sync_file_range(descriptor, 0, 1, SYNC_FILE_RANGE_ALL)),
    ) == (errno.EBADF, errno.EBADF)
