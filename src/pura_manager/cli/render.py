from collections import Counter
from typing import TYPE_CHECKING

from rich.filesize import decimal

from pura_manager.devices.device import SyncOutcome

if TYPE_CHECKING:
    from pathlib import Path

    from pura_manager.card.identity import MountedCard
    from pura_manager.devices.device import Device
    from pura_manager.library.records import AlbumRecord
    from pura_manager.reconcile.plan import SyncPlan
    from pura_manager.selection.service import Totals
    from pura_manager.sync.executor import SyncReport
    from pura_manager.sync.session import PreparedSync


def plural(count: int, noun: str, nouns: str | None = None) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {nouns or noun + 's'}"


def size(nbytes: int) -> str:
    return decimal(nbytes)


def album_line(album: AlbumRecord, nbytes: int) -> str:
    tracks = plural(len(album.items), "track")
    return (
        f"{album.albumartist} - {album.album} ({album.year})  {tracks}  {size(nbytes)}"
    )


def totals_line(label: str, totals: Totals) -> str:
    return (
        f"{label}: {plural(totals.albums, 'album')}, "
        f"{plural(totals.tracks, 'track')}, {size(totals.bytes)}"
    )


UPDATE_REASONS = (
    "source",
    "transform",
    "genre",
    "content",
    "missing on card",
    "size drift",
)
FINDING_KINDS = ("conflict", "name", "collision", "unresolvable", "playlist")


def status_lines(prepared: PreparedSync, warn_above: int) -> list[str]:
    plan = prepared.plan
    reasons = plan.reasons()
    kinds = Counter(finding.check for finding in plan.findings)
    updates = ", ".join(f"{reason} {reasons[reason]}" for reason in UPDATE_REASONS)
    problems = ", ".join(f"{kind} {kinds[kind]}" for kind in FINDING_KINDS)
    lines = [
        f"adds: {reasons['add']}",
        f"updates: {updates}",
        f"restamps: {len(plan.restamps)}",
        f"deletes: {len(plan.deletes)}",
        f"unmanaged files: {len(plan.unmanaged)}",
        f"findings: {problems}",
        (
            f"to write: {size(plan.bytes_to_write)}; freed: {size(plan.bytes_freed)};"
            f" free: {size(prepared.free_bytes)}"
        ),
    ]
    if plan.managed_count > warn_above:
        lines.append(f"warning: {plan.managed_count} managed files exceed {warn_above}")
    return [*lines, *(finding.render() for finding in plan.findings)]


def plan_header(card: MountedCard, prepared: PreparedSync) -> list[str]:
    plan = prepared.plan
    files = plural(len(plan.writes) + len(plan.playlist_writes), "file")
    return [
        f"card: {card.describe()}",
        (
            f"plan: write {files} ({size(plan.bytes_to_write)}), delete"
            f" {len(plan.deletes)}, restamp {len(plan.restamps)};"
            f" {size(prepared.free_bytes)} free"
        ),
    ]


def sync_question(card: MountedCard, plan: SyncPlan) -> str:
    files = plural(len(plan.writes) + len(plan.playlist_writes), "file")
    deletes = plural(len(plan.deletes), "file")
    return (
        f"write {files} ({size(plan.bytes_to_write)}) and delete {deletes}"
        f" on {card.partition}?"
    )


def safe_to_eject(mount: Path) -> str:
    return f"pura-manager: {mount} is synced; it is safe to eject (pura-manager eject)"


def sync_summary(report: SyncReport, device: Device) -> list[str]:
    lines = [
        (
            f"wrote {plural(report.written, 'file')}, deleted {report.deleted},"
            f" restamped {report.restamped},"
            f" {plural(len(report.playlists_written), 'playlist')} written,"
            f" {len(report.playlists_deleted)} deleted"
        ),
        *(f"skipped {line}" for line in report.skipped),
    ]
    if report.interrupted:
        lines.append("interrupted: run sync again to copy the rest")
    outcome = SyncOutcome(
        files_changed=report.changed,
        playlists_written=bool(report.playlists_written),
        playlists_deleted=tuple(report.playlists_deleted),
    )
    return [*lines, *device.instructions(outcome)]
