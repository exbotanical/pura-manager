from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, ClassVar, Protocol

from rich.filesize import decimal

from pura_manager.card.scan import PARTIAL_SUFFIX, ROOT
from pura_manager.exfat.names import (
    code_points_above,
    collision_key,
    validate_component,
)
from pura_manager.reconcile.findings import Finding
from pura_manager.reconcile.wanted import PlannedAudio
from pura_manager.transform.documents import FORMAT_DOCUMENTS

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from pura_manager.card.manifest import FileEntry
    from pura_manager.card.scan import CardTree, Entry
    from pura_manager.devices.device import Device
    from pura_manager.exfat.upcase import UpcaseTable
    from pura_manager.reconcile.wanted import WantedSet


@dataclass(frozen=True, slots=True)
class PlanContext:
    wanted: WantedSet
    tree: CardTree
    managed: Mapping[str, FileEntry]
    table: UpcaseTable
    device: str
    player: Device
    free_bytes: int
    bytes_to_write: int
    bytes_freed: int


class PlanCheck(Protocol):
    name: ClassVar[str]

    def run(self, context: PlanContext) -> list[Finding]: ...


def fsck_advice(device: str) -> str:
    return f"run sudo fsck.exfat -y {device} on the unmounted card"


class NameCheck:
    name: ClassVar[str] = "name"

    def run(self, context: PlanContext) -> list[Finding]:
        findings: list[Finding] = []
        for path in context.wanted.files:
            names = [*path.parts, path.name + PARTIAL_SUFFIX]
            problems = sorted(
                {str(p) for name in names for p in validate_component(name)}
            )
            if problems:
                findings.append(Finding(self.name, str(path), ", ".join(problems)))
            player = context.player
            if unopenable := code_points_above(str(path), player.highest_code_point):
                detail = player.unopenable_name(unopenable)
                findings.append(Finding(self.name, str(path), detail))
        return findings


class CollisionCheck:
    name: ClassVar[str] = "collision"

    def run(self, context: PlanContext) -> list[Finding]:
        names: defaultdict[tuple[tuple[int, ...], ...], set[PurePosixPath]] = (
            defaultdict(set)
        )
        for path in context.wanted.files:
            for depth in range(1, len(path.parts) + 1):
                prefix = PurePosixPath(*path.parts[:depth])
                key = tuple(collision_key(part, context.table) for part in prefix.parts)
                names[key].add(prefix)
        return [
            Finding(self.name, " and ".join(map(str, sorted(paths))), "names collide")
            for paths in names.values()
            if len(paths) > 1
        ]


class ConflictCheck:
    """Refuses a planned name that an untracked card file or directory occupies."""

    name: ClassVar[str] = "conflict"

    def run(self, context: PlanContext) -> list[Finding]:
        return [
            Finding(self.name, str(path), detail)
            for path in context.wanted.files
            if (detail := self._conflict(context, path)) is not None
        ]

    def _conflict(self, context: PlanContext, path: PurePosixPath) -> str | None:
        last = len(path.parts) - 1
        for index, (parent, entry) in enumerate(_existing(context, path)):
            if entry.kind == "unresolvable":
                return None
            occupied = parent / entry.name
            if index < last and entry.kind != "dir":
                return f"the card has {entry.kind} {occupied} where a directory goes"
            if index < last and entry.name != path.parts[index]:
                # Sync deletes a directory of managed files and rewrites it.
                if only_managed(context.tree, context.managed, occupied):
                    return None
                return f"the card has {occupied}, holding untracked files, in its place"
            if index == last and str(occupied) not in context.managed:
                return f"the card has untracked {entry.kind} {occupied}"
        return None


class UnresolvableCheck:
    name: ClassVar[str] = "unresolvable"

    def run(self, context: PlanContext) -> list[Finding]:
        found: dict[PurePosixPath, Finding] = {}
        for path in context.wanted.files:
            for parent, entry in _existing(context, path):
                if entry.kind == "unresolvable":
                    occupied = parent / entry.name
                    detail = f"the card lists {occupied} but cannot open it; "
                    found[occupied] = Finding(
                        self.name, str(occupied), detail + fsck_advice(context.device)
                    )
        return list(found.values())


class PlaylistResolutionCheck:
    name: ClassVar[str] = "playlist"

    def run(self, context: PlanContext) -> list[Finding]:
        return list(context.wanted.unresolved)


class FormatCheck:
    name: ClassVar[str] = "format"

    def run(self, context: PlanContext) -> list[Finding]:
        return [
            Finding(
                self.name, str(path), f"no transform for format {planned.item.format}"
            )
            for path, planned in context.wanted.files.items()
            if isinstance(planned, PlannedAudio)
            and planned.item.format not in FORMAT_DOCUMENTS
        ]


class SpaceCheck:
    name: ClassVar[str] = "space"

    def run(self, context: PlanContext) -> list[Finding]:
        available = context.free_bytes + context.bytes_freed
        if context.bytes_to_write <= available:
            return []
        detail = (
            f"{decimal(context.bytes_to_write)} to write,"
            f" {decimal(available)} free after deletions"
        )
        return [Finding(self.name, context.device, detail)]


PLAN_CHECKS: tuple[type[PlanCheck], ...] = (
    NameCheck,
    CollisionCheck,
    ConflictCheck,
    UnresolvableCheck,
    PlaylistResolutionCheck,
    FormatCheck,
    SpaceCheck,
)


def renamed_directories(
    tree: CardTree, paths: Iterable[PurePosixPath], table: UpcaseTable
) -> list[PurePosixPath]:
    """Return the card directories whose names differ only in case from planned ones.

    The deepest directories come first, so each is empty when its turn comes.
    """
    found: set[PurePosixPath] = set()
    for path in paths:
        for index, (parent, entry) in enumerate(_walk(tree, table, path)):
            if index == len(path.parts) - 1 or entry.kind != "dir":
                break
            if entry.name != path.parts[index]:
                found.add(parent / entry.name)
                break
    return sorted(found, key=lambda directory: (-len(directory.parts), directory))


def only_managed(
    tree: CardTree, managed: Mapping[str, FileEntry], directory: PurePosixPath
) -> bool:
    """Return whether every file under ``directory`` is one the manifest tracks."""
    return all(
        entry.kind == "dir" or (entry.kind == "file" and str(path) in managed)
        for path, entry in tree.entries_under(directory)
    )


def run_checks(context: PlanContext) -> list[Finding]:
    return [finding for check in PLAN_CHECKS for finding in check().run(context)]


def _existing(
    context: PlanContext, path: PurePosixPath
) -> Iterator[tuple[PurePosixPath, Entry]]:
    return _walk(context.tree, context.table, path)


def _walk(
    tree: CardTree, table: UpcaseTable, path: PurePosixPath
) -> Iterator[tuple[PurePosixPath, Entry]]:
    """Yield the card entry that each component of ``path`` would meet."""
    parent = ROOT
    for part in path.parts:
        entry = tree.entries(parent).get(collision_key(part, table))
        if entry is None:
            return
        yield parent, entry
        if entry.kind != "dir":
            return
        parent /= entry.name
