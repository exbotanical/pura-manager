import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

from music_manager_runtime.fs import sha256_file

from pura_manager.card.manifest import ManifestStore
from pura_manager.card.scan import CardScanner
from pura_manager.devices.registry import device_for
from pura_manager.exfat.upcase import UpcaseTable
from pura_manager.playlists.loader import load_playlists
from pura_manager.playlists.resolve import PlaylistResolver
from pura_manager.reconcile.plan import PlanInputs, SyncPlan, build_plan
from pura_manager.reconcile.wanted import WantedBuilder, WantedInputs
from pura_manager.selection.service import SelectionService
from pura_manager.sync.recovery import RecoveryPlan, card_sha256, plan_recovery
from pura_manager.transform.art import ArtPolicy
from pura_manager.transform.version import transform_version

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pura_manager.card.identity import MountedCard
    from pura_manager.config.model import Settings
    from pura_manager.library.reader import LibraryReader
    from pura_manager.selection.store import RuleStore


def free_bytes(mount: Path) -> int:
    status = os.statvfs(mount)
    return status.f_bavail * status.f_frsize


@dataclass(frozen=True, slots=True)
class SyncInputs:
    settings: Settings
    card: MountedCard
    reader: LibraryReader
    rules: RuleStore
    playlist_dir: Path
    lstat: Callable[[Path], os.stat_result] = os.lstat


@dataclass(frozen=True, slots=True)
class PreparedSync:
    """A card's manifest, its pending recovery, and the plan that follows it."""

    store: ManifestStore
    recovery: RecoveryPlan
    plan: SyncPlan
    free_bytes: int
    version: str
    policy: ArtPolicy

    @property
    def empty(self) -> bool:
        plan = self.plan
        writes = (
            plan.deletes,
            plan.renamed_directories,
            plan.writes,
            plan.playlist_writes,
            plan.restamps,
        )
        stale = self.store.stale_partial
        return self.recovery.empty and not stale and not any(writes)


def prepare_sync(inputs: SyncInputs) -> PreparedSync:
    """Load the card state and plan a sync without writing anything."""
    settings = inputs.settings
    mount = inputs.card.mount
    table = UpcaseTable.load()
    store = ManifestStore(mount, settings.card.uuid)
    loaded = store.load()
    tree = CardScanner(table, inputs.lstat).scan(mount)
    recovery = plan_recovery(
        store.files, loaded.pending, tree, card_sha256(mount), table
    )
    device = device_for(settings.device.model)
    policy = ArtPolicy(settings.transform, device.converted_art_modes)
    wanted = WantedBuilder(settings, policy, table, device).build(
        WantedInputs(
            selected=SelectionService(inputs.reader, inputs.rules).selected_albums(),
            playlists=load_playlists(inputs.playlist_dir),
            reader=inputs.reader,
            resolver=PlaylistResolver(inputs.reader),
        )
    )
    version = transform_version(settings.transform)
    free = free_bytes(mount)
    plan = build_plan(
        PlanInputs(
            wanted=wanted,
            managed=recovery.managed,
            tree=tree,
            version=version,
            hasher=sha256_file,
            table=table,
            device=inputs.card.partition,
            free_bytes=free,
            protect=settings.card.protect,
            player=device,
        )
    )
    return PreparedSync(store, recovery, plan, free, version, policy)
