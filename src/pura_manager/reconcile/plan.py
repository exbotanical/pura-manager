from collections import Counter
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Literal

from pura_manager.card.manifest import ArtEntry, AudioEntry, PlaylistEntry
from pura_manager.card.scan import STATE_DIR
from pura_manager.digests import sha256_bytes
from pura_manager.exfat.names import collision_key
from pura_manager.reconcile.checks import (
    PlanContext,
    renamed_directories,
    run_checks,
)
from pura_manager.reconcile.findings import Finding
from pura_manager.reconcile.wanted import PlannedArt, PlannedAudio, PlannedPlaylist

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping
    from pathlib import Path

    from music_manager_runtime.fs import Digest

    from pura_manager.card.manifest import FileEntry
    from pura_manager.card.scan import CardTree
    from pura_manager.devices.device import Device
    from pura_manager.exfat.upcase import UpcaseTable
    from pura_manager.reconcile.wanted import PlannedFile, WantedSet

type Reason = Literal[
    "add", "source", "transform", "genre", "missing on card", "size drift", "content"
]


@dataclass(frozen=True, slots=True)
class Write:
    path: PurePosixPath
    planned: PlannedFile
    reason: Reason
    previous: FileEntry | None

    @property
    def size(self) -> int:
        if isinstance(self.planned, PlannedPlaylist):
            return len(self.planned.data)
        return self.planned.stamp.size


@dataclass(frozen=True, slots=True)
class Delete:
    path: PurePosixPath
    entry: FileEntry


@dataclass(frozen=True, slots=True)
class Restamp:
    """The source changed its size or mtime but not its content."""

    path: PurePosixPath
    entry: FileEntry


@dataclass(frozen=True, slots=True)
class PlanInputs:
    wanted: WantedSet
    managed: Mapping[str, FileEntry]
    tree: CardTree
    version: str
    hasher: Callable[[Path], Digest]
    table: UpcaseTable
    device: str
    free_bytes: int
    protect: tuple[str, ...]
    player: Device


@dataclass
class SyncPlan:
    deletes: list[Delete] = field(default_factory=list[Delete])
    writes: list[Write] = field(default_factory=list[Write])
    playlist_writes: list[Write] = field(default_factory=list[Write])
    restamps: list[Restamp] = field(default_factory=list[Restamp])
    findings: list[Finding] = field(default_factory=list[Finding])
    unmanaged: list[PurePosixPath] = field(default_factory=list[PurePosixPath])
    # Directories that sync removes after the deletions, so that the writes
    # recreate them with the planned case.
    renamed_directories: list[PurePosixPath] = field(
        default_factory=list[PurePosixPath]
    )
    managed_count: int = 0

    @property
    def bytes_to_write(self) -> int:
        return sum(write.size for write in (*self.writes, *self.playlist_writes))

    @property
    def bytes_freed(self) -> int:
        return sum(delete.entry.card_size for delete in self.deletes)

    @property
    def blocking(self) -> list[Finding]:
        return [finding for finding in self.findings if finding.blocking]

    def reasons(self) -> Counter[Reason]:
        return Counter(write.reason for write in (*self.writes, *self.playlist_writes))

    def describe(self) -> list[str]:
        return [
            *(f"delete {delete.path}" for delete in self.deletes),
            *(
                f"remove directory {directory} (case change)"
                for directory in self.renamed_directories
            ),
            *(f"write {write.path} ({write.reason})" for write in self.writes),
            *(f"restamp {restamp.path}" for restamp in self.restamps),
            *(f"playlist {w.path} ({w.reason})" for w in self.playlist_writes),
            *(finding.render() for finding in self.findings),
        ]


def build_plan(inputs: PlanInputs) -> SyncPlan:
    """Diff the wanted files against the manifest and the card, then check it."""
    plan = SyncPlan(managed_count=len(inputs.wanted.files))
    wanted_paths = {str(path) for path in inputs.wanted.files}
    plan.deletes = [
        Delete(PurePosixPath(path), entry)
        for path, entry in sorted(inputs.managed.items())
        if path not in wanted_paths
    ]
    for path, planned in sorted(inputs.wanted.files.items()):
        previous = inputs.managed.get(str(path))
        outcome = _diff(inputs, path, planned, previous)
        if isinstance(outcome, Restamp):
            plan.restamps.append(outcome)
        elif outcome is not None:
            write = Write(path, planned, outcome, previous)
            target = (
                plan.playlist_writes
                if isinstance(planned, PlannedPlaylist)
                else plan.writes
            )
            target.append(write)
    plan.unmanaged = unmanaged_files(inputs.tree, inputs.managed, inputs.protect)
    plan.renamed_directories = renamed_directories(
        inputs.tree, inputs.wanted.files, inputs.table
    )
    plan.findings = [*inputs.wanted.findings, *run_checks(_context(inputs, plan))]
    return plan


def unmanaged_files(
    tree: CardTree, managed: Mapping[str, FileEntry], protect: Iterable[str]
) -> list[PurePosixPath]:
    """Return the card files the manifest does not track, outside protected trees."""
    patterns = (STATE_DIR, *protect)
    return [
        path
        for path in tree.files()
        if str(path) not in managed
        and not any(fnmatchcase(path.parts[0], pattern) for pattern in patterns)
    ]


def _context(inputs: PlanInputs, plan: SyncPlan) -> PlanContext:
    return PlanContext(
        wanted=inputs.wanted,
        tree=inputs.tree,
        managed=inputs.managed,
        table=inputs.table,
        device=inputs.device,
        player=inputs.player,
        free_bytes=inputs.free_bytes,
        bytes_to_write=plan.bytes_to_write,
        bytes_freed=plan.bytes_freed,
    )


def _diff(
    inputs: PlanInputs,
    path: PurePosixPath,
    planned: PlannedFile,
    entry: FileEntry | None,
) -> Reason | Restamp | None:
    match planned, entry:
        case _, None:
            return "add"
        case PlannedPlaylist(data=data), PlaylistEntry(card_sha256=card_sha256):
            if sha256_bytes(data) != card_sha256:
                return "content"
            return _card_drift(inputs, path, entry)
        case PlannedAudio() | PlannedArt(), AudioEntry() | ArtEntry():
            return _source_diff(inputs, path, planned, entry)
        case _:
            return "source"


def _source_diff(
    inputs: PlanInputs,
    path: PurePosixPath,
    planned: PlannedAudio | PlannedArt,
    entry: AudioEntry | ArtEntry,
) -> Reason | Restamp | None:
    if isinstance(planned, PlannedAudio) != isinstance(entry, AudioEntry):
        return "source"
    if entry.transform_version != inputs.version:
        return "transform"
    if entry.source != str(planned.source):
        return "source"
    restamp: Restamp | None = None
    stamp = planned.stamp
    if (entry.source_size, entry.source_mtime_ns) != (stamp.size, stamp.mtime_ns):
        if inputs.hasher(planned.source).hex() != entry.source_sha256:
            return "source"
        update = {"source_size": stamp.size, "source_mtime_ns": stamp.mtime_ns}
        restamp = Restamp(path, entry.model_copy(update=update))
    if (
        isinstance(planned, PlannedAudio)
        and isinstance(entry, AudioEntry)
        and entry.genre != planned.genre
    ):
        return "genre"
    return _card_drift(inputs, path, entry) or restamp


def _card_drift(
    inputs: PlanInputs, path: PurePosixPath, entry: FileEntry
) -> Reason | None:
    size = inputs.tree.file_size(path, collision_key(path.name, inputs.table))
    if size is None:
        return "missing on card"
    if size != entry.card_size:
        return "size drift"
    return None
