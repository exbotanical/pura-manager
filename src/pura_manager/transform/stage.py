import hashlib
import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from mutagen import MutagenError

from pura_manager.runtime.errors import SourceChangedError
from pura_manager.runtime.fs import FileStamp, sha256_file
from pura_manager.transform.documents import FORMAT_DOCUMENTS, retag

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterable
    from pathlib import Path

    from pura_manager.transform.art import ArtPolicy

log = logging.getLogger(__name__)

# Staged files that may wait for the card writer at once.
STAGED_AHEAD = 2


class Transform(Protocol):
    def apply(self, path: Path) -> bool:
        """Transform the staged copy at ``path``; return whether it changed."""
        ...


@dataclass(frozen=True, slots=True)
class AudioTransform:
    file_format: str
    genre: str | None
    policy: ArtPolicy

    def apply(self, path: Path) -> bool:
        return retag(FORMAT_DOCUMENTS[self.file_format](path), self.genre, self.policy)


@dataclass(frozen=True, slots=True)
class ArtTransform:
    policy: ArtPolicy

    def apply(self, path: Path) -> bool:
        data = path.read_bytes()
        if not self.policy.needs_conversion(data):
            return False
        _ = path.write_bytes(self.policy.convert(data))
        return True


@dataclass(frozen=True, slots=True)
class StageRequest:
    seq: int
    source: Path
    name: str
    transform: Transform


@dataclass(frozen=True, slots=True)
class StagedFile:
    request: StageRequest
    path: Path
    source_stamp: FileStamp
    source_sha256: str
    card_sha256: str
    size: int


@dataclass(frozen=True, slots=True)
class SkippedFile:
    request: StageRequest
    reason: str


type StageResult = StagedFile | SkippedFile


class Stager:
    """Copies sources into the cache and transforms the copies there."""

    def __init__(
        self,
        directory: Path,
        chunk_bytes: int,
        stamp: Callable[[Path], FileStamp] = FileStamp.of,
    ) -> None:
        self.directory: Path = directory
        self._chunk_bytes: int = chunk_bytes
        self._stamp: Callable[[Path], FileStamp] = stamp

    def clear(self) -> None:
        shutil.rmtree(self.directory, ignore_errors=True)

    def stage(self, request: StageRequest) -> StageResult:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / f"{request.seq}-{request.name}"
        try:
            stamp, source_sha256 = self._copy(request.source, target)
            changed = request.transform.apply(target)
        except (SourceChangedError, MutagenError, FileNotFoundError) as error:
            target.unlink(missing_ok=True)
            log.warning("skipped %s: %s", request.source, error)
            return SkippedFile(request, str(error))
        card_sha256 = sha256_file(target) if changed else source_sha256
        size = target.stat().st_size
        return StagedFile(request, target, stamp, source_sha256, card_sha256, size)

    def stage_bytes(self, name: str, data: bytes) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / name
        _ = target.write_bytes(data)
        return target

    def stage_all(
        self, requests: Iterable[StageRequest], workers: int
    ) -> Generator[StageResult]:
        """Stage on ``workers`` threads, at most ``STAGED_AHEAD`` files ahead."""
        with ThreadPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(self.stage, requests, buffersize=STAGED_AHEAD)

    def _copy(self, source: Path, target: Path) -> tuple[FileStamp, str]:
        before = self._stamp(source)
        digest = hashlib.sha256()
        with source.open("rb") as reader, target.open("wb") as writer:
            while chunk := reader.read(self._chunk_bytes):
                digest.update(chunk)
                _ = writer.write(chunk)
        if self._stamp(source) != before:
            message = f"{source} changed while it was copied"
            raise SourceChangedError(message)
        return before, digest.hexdigest()
