import logging
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, TypeAdapter, ValidationError

from pura_manager.card.scan import PARTIAL_SUFFIX, STATE_DIR
from pura_manager.config.model import FrozenModel
from pura_manager.runtime.errors import ManifestError
from pura_manager.runtime.fs import fsync_path, write_all

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

log = logging.getLogger(__name__)

MANIFEST_NAME = "manifest.json"
JOURNAL_NAME = "journal.jsonl"
FILE_MODE = 0o644


class AudioEntry(FrozenModel):
    kind: Literal["audio"] = "audio"
    source: str
    source_size: int
    source_mtime_ns: int
    source_sha256: str
    genre: str | None
    transform_version: str
    card_size: int
    card_sha256: str


class ArtEntry(FrozenModel):
    kind: Literal["art"] = "art"
    source: str
    source_size: int
    source_mtime_ns: int
    source_sha256: str
    transform_version: str
    card_size: int
    card_sha256: str


class PlaylistEntry(FrozenModel):
    kind: Literal["playlist"] = "playlist"
    playlist: str
    card_size: int
    card_sha256: str


type FileEntry = Annotated[
    AudioEntry | ArtEntry | PlaylistEntry, Field(discriminator="kind")
]


class Manifest(FrozenModel):
    """The files the tool manages on the card, keyed by card-root-relative path."""

    schema_: Annotated[Literal[1], Field(alias="schema")]
    generation: Annotated[int, Field(ge=0)]
    card_uuid: str
    files: dict[str, FileEntry]


class Intent(FrozenModel):
    """Recorded before a rename replaces or creates ``path``."""

    op: Literal["intent"] = "intent"
    generation: int = 0
    seq: int = 0
    path: str
    entry: FileEntry
    previous: FileEntry | None


class Wrote(FrozenModel):
    op: Literal["wrote"] = "wrote"
    generation: int = 0
    seq: int = 0
    path: str


class Deleted(FrozenModel):
    op: Literal["deleted"] = "deleted"
    generation: int = 0
    seq: int = 0
    path: str


class Restamped(FrozenModel):
    op: Literal["restamped"] = "restamped"
    generation: int = 0
    seq: int = 0
    path: str
    entry: FileEntry


type JournalRecord = Annotated[
    Intent | Wrote | Deleted | Restamped, Field(discriminator="op")
]

_RECORD = TypeAdapter[JournalRecord](JournalRecord)


@dataclass(frozen=True, slots=True)
class LoadedManifest:
    manifest: Manifest
    # Intents without a later wrote record: the rename may or may not have run.
    pending: list[Intent]


class ManifestStore:
    """The manifest and its append-only journal in the card's state directory."""

    def __init__(self, card_root: Path, uuid: str) -> None:
        self.directory: Path = card_root / STATE_DIR
        self.manifest_path: Path = self.directory / MANIFEST_NAME
        self.partial_path: Path = self.directory / (MANIFEST_NAME + PARTIAL_SUFFIX)
        self.journal_path: Path = self.directory / JOURNAL_NAME
        self._uuid: str = uuid
        self._generation: int = 0
        self._next_seq: int = 0
        self._files: dict[str, FileEntry] = {}
        self._pending: dict[str, Intent] = {}
        self._valid_journal_bytes: int = 0
        self._journal_trimmed: bool = False
        self.stale_partial: bool = False

    @property
    def files(self) -> Mapping[str, FileEntry]:
        return self._files

    def load(self) -> LoadedManifest:
        manifest = self._read_manifest()
        if manifest.card_uuid != self._uuid:
            message = (
                f"{self.manifest_path} belongs to card {manifest.card_uuid},"
                f" not {self._uuid}"
            )
            raise ManifestError(message)
        self._generation = manifest.generation
        self._files = dict(manifest.files)
        self._pending = {}
        self._next_seq = 0
        for record in self._read_journal():
            if record.generation == self._generation:
                self._next_seq = max(self._next_seq, record.seq + 1)
                self._apply(record)
        return LoadedManifest(self.snapshot(), list(self._pending.values()))

    def snapshot(self) -> Manifest:
        return Manifest.model_validate(
            {
                "schema": 1,
                "generation": self._generation,
                "card_uuid": self._uuid,
                "files": self._files,
            }
        )

    def append(self, record: JournalRecord, *, fsync: bool) -> None:
        """Journal ``record`` and apply it to the files this store holds."""
        stamped = record.model_copy(
            update={"generation": self._generation, "seq": self._next_seq}
        )
        self._next_seq += 1
        self.directory.mkdir(exist_ok=True)
        descriptor = os.open(
            self.journal_path,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_CLOEXEC,
            FILE_MODE,
        )
        try:
            if not self._journal_trimmed:
                # A torn final line from an interrupted run is cut off first.
                os.truncate(descriptor, self._valid_journal_bytes)
                self._journal_trimmed = True
            write_all(descriptor, stamped.model_dump_json().encode() + b"\n")
            if fsync:
                os.fsync(descriptor)
        finally:
            os.close(descriptor)
        log.info("journal %s", stamped.model_dump_json())
        self._apply(stamped)

    def remove_stale_partial(self) -> None:
        if self.stale_partial:
            self.partial_path.unlink(missing_ok=True)
            self.stale_partial = False

    def fsync_journal(self) -> None:
        if not self.journal_path.exists():
            return
        descriptor = os.open(self.journal_path, os.O_RDONLY | os.O_CLOEXEC)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def compact(self) -> None:
        """Write the files as the next manifest generation and empty the journal."""
        self._generation += 1
        data = self.snapshot().model_dump_json(by_alias=True, indent=1).encode()
        self.directory.mkdir(exist_ok=True)
        _write_synced(self.partial_path, data)
        _ = self.partial_path.replace(self.manifest_path)
        fsync_path(self.manifest_path)
        descriptor = os.open(self.journal_path, os.O_WRONLY | os.O_CREAT, FILE_MODE)
        try:
            os.truncate(descriptor, 0)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        self._next_seq = 0
        self._valid_journal_bytes = 0
        self._journal_trimmed = True
        self._pending = {}
        log.info("compacted the manifest to generation %d", self._generation)

    def _apply(self, record: JournalRecord) -> None:
        match record:
            case Intent(path=path):
                self._pending[path] = record
            case Wrote(path=path):
                intent = self._pending.pop(path, None)
                if intent is None:
                    message = f"{self.journal_path}: wrote {path} without an intent"
                    raise ManifestError(message)
                self._files[path] = intent.entry
            case Deleted(path=path):
                _ = self._pending.pop(path, None)
                _ = self._files.pop(path, None)
            case Restamped(path=path, entry=entry):
                _ = self._pending.pop(path, None)
                self._files[path] = entry

    def _read_manifest(self) -> Manifest:
        manifest = _parse_manifest(self.manifest_path)
        if isinstance(manifest, Manifest):
            # An interrupted compaction leaves a partial that the journal supersedes.
            self.stale_partial = self.partial_path.exists()
            return manifest
        partial = _parse_manifest(self.partial_path)
        if isinstance(partial, Manifest):
            log.warning("using %s in place of %s", self.partial_path, manifest)
            return partial
        if manifest is None and partial is None:
            return Manifest.model_validate(
                {"schema": 1, "generation": 0, "card_uuid": self._uuid, "files": {}}
            )
        message = f"{self.manifest_path} is not valid: {manifest or partial}"
        raise ManifestError(message)

    def _read_journal(self) -> list[JournalRecord]:
        try:
            data = self.journal_path.read_bytes()
        except FileNotFoundError:
            return []
        lines = data.split(b"\n")
        records: list[JournalRecord] = []
        offset = 0
        for number, line in enumerate(lines, start=1):
            if not line:
                offset += 1
                continue
            try:
                records.append(_RECORD.validate_json(line))
            except ValidationError:
                if number == len(lines):
                    log.warning("ignoring the torn last line of %s", self.journal_path)
                    break
                message = f"{self.journal_path}:{number} is not a journal record"
                raise ManifestError(message) from None
            offset += len(line) + 1
        self._valid_journal_bytes = min(offset, len(data))
        self._journal_trimmed = False
        return records


def _parse_manifest(path: Path) -> Manifest | str | None:
    """Return the manifest at ``path``, the reason it is invalid, or None if absent."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return None
    try:
        return Manifest.model_validate_json(data)
    except ValidationError as error:
        return str(error.errors(include_input=False, include_url=False)[0]["msg"])


def _write_synced(path: Path, data: bytes) -> None:
    descriptor = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_CLOEXEC, FILE_MODE
    )
    try:
        write_all(descriptor, data)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
