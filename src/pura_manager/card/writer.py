import logging
import os
from typing import TYPE_CHECKING

from music_manager_runtime.fs import write_all

from pura_manager.adapters.kernel import SYNC_FILE_RANGE_ALL, sync_file_range
from pura_manager.card.manifest import Deleted, Intent, Wrote
from pura_manager.card.scan import PARTIAL_SUFFIX, ROOT

if TYPE_CHECKING:
    from pathlib import Path, PurePosixPath

    from music_manager_runtime.progress import ProgressSink
    from music_manager_runtime.signals import ShutdownController

    from pura_manager.card.manifest import FileEntry, ManifestStore

log = logging.getLogger(__name__)

FILE_MODE = 0o644


class CardWriter:
    """Writes each file to the card as a partial, then journals and renames it."""

    def __init__(
        self,
        card_root: Path,
        store: ManifestStore,
        shutdown: ShutdownController,
        progress: ProgressSink,
        chunk_bytes: int,
    ) -> None:
        self._root: Path = card_root
        self._store: ManifestStore = store
        self._shutdown: ShutdownController = shutdown
        self._progress: ProgressSink = progress
        self._chunk_bytes: int = chunk_bytes

    def write(
        self,
        source: Path,
        path: PurePosixPath,
        entry: FileEntry,
        previous: FileEntry | None,
        *,
        counted_bytes: int,
    ) -> None:
        """Copy ``source`` to ``path`` on the card and record ``entry`` for it.

        The copy reports ``counted_bytes`` to the progress view in proportion to
        the bytes written, because the phase total counts the planned size of each
        file and a retagged copy differs in size from its source.
        """
        target = self._root / path
        partial = target.with_name(target.name + PARTIAL_SUFFIX)
        self._make_parents(path)
        self._progress.started(path)
        try:
            self._copy(source, partial, counted_bytes)
            self._store.append(
                Intent(path=str(path), entry=entry, previous=previous), fsync=True
            )
            _ = partial.rename(target)
            self._store.append(Wrote(path=str(path)), fsync=False)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        self._progress.finished(path)
        log.info("wrote %s", path)

    def delete(self, path: PurePosixPath, stop_at: PurePosixPath) -> None:
        """Remove the managed ``path`` and its emptied parents below ``stop_at``."""
        (self._root / path).unlink(missing_ok=True)
        self._store.append(Deleted(path=str(path)), fsync=False)
        log.info("deleted %s", path)
        self.remove_empty_parents(path, stop_at)

    def remove_unmanaged(self, path: PurePosixPath) -> None:
        """Remove ``path``, which the manifest does not track, and emptied parents."""
        (self._root / path).unlink(missing_ok=True)
        log.info("removed the unmanaged file %s", path)
        self.remove_empty_parents(path, ROOT)

    def remove_empty_parents(self, path: PurePosixPath, stop_at: PurePosixPath) -> None:
        for parent in path.parents:
            if parent == stop_at or not parent.is_relative_to(stop_at):
                return
            directory = self._root / parent
            if any(directory.iterdir()):
                return
            directory.rmdir()
            log.info("removed the empty directory %s", parent)

    def _make_parents(self, path: PurePosixPath) -> None:
        for parent in reversed(path.parents):
            directory = self._root / parent
            if not directory.is_dir():
                directory.mkdir()
                log.info("created the directory %s", parent)

    def _copy(self, source: Path, partial: Path, counted_bytes: int) -> None:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC
        descriptor = os.open(partial, flags, FILE_MODE)
        try:
            with source.open("rb") as reader:
                size = os.fstat(reader.fileno()).st_size
                offset = counted = 0
                while chunk := reader.read(self._chunk_bytes):
                    write_all(descriptor, chunk)
                    sync_file_range(descriptor, offset, len(chunk), SYNC_FILE_RANGE_ALL)
                    offset += len(chunk)
                    reached = _counted_share(offset, size, counted_bytes)
                    self._progress.flushed(reached - counted)
                    counted = reached
                    self._shutdown.checkpoint()
            if remaining := counted_bytes - counted:
                self._progress.flushed(remaining)
            os.fsync(descriptor)
            os.posix_fadvise(descriptor, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(descriptor)


def _counted_share(offset: int, size: int, counted_bytes: int) -> int:
    """Return the part of ``counted_bytes`` that ``offset`` of ``size`` bytes is."""
    if offset >= size:
        return counted_bytes
    return offset * counted_bytes // size
