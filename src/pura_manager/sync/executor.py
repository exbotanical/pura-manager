import logging
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from pura_manager.card.manifest import (
    ArtEntry,
    AudioEntry,
    Deleted,
    PlaylistEntry,
    Restamped,
    Wrote,
)
from pura_manager.card.scan import ROOT
from pura_manager.digests import sha256_bytes
from pura_manager.reconcile.wanted import PlannedArt, PlannedAudio, PlannedPlaylist
from pura_manager.sync.recovery import Drop, KeepNew, KeepPrevious, RemoveFile
from pura_manager.transform.stage import (
    ArtTransform,
    AudioTransform,
    SkippedFile,
    StagedFile,
    StageRequest,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from music_manager_runtime.progress import ProgressSink
    from music_manager_runtime.signals import ShutdownController

    from pura_manager.card.manifest import FileEntry, ManifestStore
    from pura_manager.card.writer import CardWriter
    from pura_manager.config.model import Settings
    from pura_manager.reconcile.plan import SyncPlan, Write
    from pura_manager.sync.recovery import RecoveryPlan
    from pura_manager.transform.art import ArtPolicy
    from pura_manager.transform.stage import Stager, StageResult

log = logging.getLogger(__name__)


@dataclass
class SyncReport:
    written: int = 0
    deleted: int = 0
    restamped: int = 0
    skipped: list[str] = field(default_factory=list[str])
    playlists_written: list[str] = field(default_factory=list[str])
    playlists_deleted: list[str] = field(default_factory=list[str])
    interrupted: bool = False

    @property
    def changed(self) -> bool:
        return bool(
            self.written
            or self.deleted
            or self.playlists_written
            or self.playlists_deleted
        )


@dataclass(frozen=True, slots=True)
class CardServices:
    """The card a sync writes, and how it writes it."""

    mount: Path
    store: ManifestStore
    writer: CardWriter
    stager: Stager
    # Writes back the card filesystem; a writeback error raises OSError.
    sync_mount: Callable[[], None]


@dataclass(frozen=True, slots=True)
class TransformServices:
    settings: Settings
    policy: ArtPolicy
    version: str
    workers: int


class SyncExecutor:
    """Runs a plan: recovery, deletions, copies, playlists, compaction, syncfs."""

    def __init__(
        self,
        card: CardServices,
        transform: TransformServices,
        shutdown: ShutdownController,
        progress: ProgressSink,
    ) -> None:
        self._card: CardServices = card
        self._transform: TransformServices = transform
        self._shutdown: ShutdownController = shutdown
        self._progress: ProgressSink = progress

    def run(self, plan: SyncPlan, recovery: RecoveryPlan) -> SyncReport:
        report = SyncReport()
        self._recover(recovery)
        self._delete(plan, report)
        self._remove_renamed(plan)
        files = len(plan.writes) + len(plan.playlist_writes)
        self._progress.begin("writing", files, plan.bytes_to_write)
        try:
            self._write(plan, report)
            self._write_playlists(plan, report)
        finally:
            self._progress.end()
            self._card.stager.clear()
        report.interrupted = self._shutdown.draining
        self._card.store.compact()
        self._card.sync_mount()
        return report

    def _recover(self, recovery: RecoveryPlan) -> None:
        card = self._card
        card.store.remove_stale_partial()
        for partial in recovery.partials:
            (card.mount / partial).unlink(missing_ok=True)
            log.info("removed the partial %s", partial)
        for resolution in recovery.resolutions:
            match resolution:
                case KeepNew(path=path):
                    card.store.append(Wrote(path=path), fsync=False)
                case KeepPrevious(path=path, entry=entry):
                    card.store.append(Restamped(path=path, entry=entry), fsync=False)
                case Drop(path=path):
                    card.store.append(Deleted(path=path), fsync=False)
                case RemoveFile(path=path):
                    (card.mount / path).unlink(missing_ok=True)
                    card.store.append(Deleted(path=path), fsync=False)
        card.stager.clear()

    def _delete(self, plan: SyncPlan, report: SyncReport) -> None:
        for delete in plan.deletes:
            self._card.writer.delete(delete.path, self._stop_at(delete.path))
            if isinstance(delete.entry, PlaylistEntry):
                report.playlists_deleted.append(delete.entry.playlist)
            else:
                report.deleted += 1
        self._card.store.fsync_journal()

    def _remove_renamed(self, plan: SyncPlan) -> None:
        # The deletions emptied each directory of files; an empty directory
        # left by an interrupted run is removed here as well.
        for directory in plan.renamed_directories:
            target = self._card.mount / directory
            if not target.is_dir():
                continue
            for root, directories, _ in target.walk(top_down=False):
                for name in directories:
                    (root / name).rmdir()
            target.rmdir()
            log.info("removed the directory %s, whose case changes", directory)

    def _write(self, plan: SyncPlan, report: SyncReport) -> None:
        for restamp in plan.restamps:
            self._card.store.append(
                Restamped(path=str(restamp.path), entry=restamp.entry), fsync=False
            )
            report.restamped += 1
        writes = dict(enumerate(plan.writes))
        requests = (self._request(index, write) for index, write in writes.items())
        staged_all = self._card.stager.stage_all(requests, self._transform.workers)
        # Closing the generator waits for the staging threads to finish.
        with closing(staged_all):
            for result in staged_all:
                if self._shutdown.draining:
                    break
                self._write_one(writes[result.request.seq], result, report)

    def _write_one(self, write: Write, result: StageResult, report: SyncReport) -> None:
        match result:
            case SkippedFile(reason=reason):
                report.skipped.append(f"{write.path}: {reason}")
            case StagedFile():
                entry = self._entry(write, result)
                self._card.writer.write(
                    result.path,
                    write.path,
                    entry,
                    write.previous,
                    counted_bytes=write.size,
                )
                result.path.unlink(missing_ok=True)
                report.written += 1

    def _write_playlists(self, plan: SyncPlan, report: SyncReport) -> None:
        for write in plan.playlist_writes:
            if self._shutdown.draining or not isinstance(
                write.planned, PlannedPlaylist
            ):
                return
            data = write.planned.data
            staged = self._card.stager.stage_bytes(write.path.name, data)
            entry = PlaylistEntry(
                playlist=write.planned.name,
                card_size=len(data),
                card_sha256=sha256_bytes(data),
            )
            self._card.writer.write(
                staged, write.path, entry, write.previous, counted_bytes=write.size
            )
            report.playlists_written.append(write.planned.name)

    def _request(self, index: int, write: Write) -> StageRequest:
        planned = write.planned
        policy = self._transform.policy
        if isinstance(planned, PlannedAudio):
            transform = AudioTransform(planned.item.format, planned.genre, policy)
            return StageRequest(index, planned.source, write.path.name, transform)
        if isinstance(planned, PlannedArt):
            return StageRequest(
                index, planned.source, write.path.name, ArtTransform(policy)
            )
        message = f"{write.path} is a playlist, not a staged file"
        raise TypeError(message)

    def _entry(self, write: Write, staged: StagedFile) -> FileEntry:
        common = {
            "source": str(staged.request.source),
            "source_size": staged.source_stamp.size,
            "source_mtime_ns": staged.source_stamp.mtime_ns,
            "source_sha256": staged.source_sha256,
            "transform_version": self._transform.version,
            "card_size": staged.size,
            "card_sha256": staged.card_sha256,
        }
        if isinstance(write.planned, PlannedAudio):
            return AudioEntry.model_validate({**common, "genre": write.planned.genre})
        return ArtEntry.model_validate(common)

    def _stop_at(self, path: PurePosixPath) -> PurePosixPath:
        card = self._transform.settings.card
        for root in (PurePosixPath(card.music_root), PurePosixPath(card.playlist_dir)):
            if path.is_relative_to(root):
                return root
        return ROOT
