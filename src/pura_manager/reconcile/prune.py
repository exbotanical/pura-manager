from dataclasses import dataclass
from typing import TYPE_CHECKING

from rich.filesize import decimal

from pura_manager.exfat.names import collision_key
from pura_manager.reconcile.checks import fsck_advice
from pura_manager.reconcile.plan import unmanaged_files

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import PurePosixPath

    from pura_manager.card.manifest import FileEntry
    from pura_manager.card.scan import CardTree
    from pura_manager.exfat.upcase import UpcaseTable


@dataclass(frozen=True, slots=True)
class PrunePlan:
    files: list[tuple[PurePosixPath, int]]
    unresolvable: list[PurePosixPath]
    device: str

    @property
    def total_bytes(self) -> int:
        return sum(size for _, size in self.files)

    def describe(self) -> list[str]:
        cannot = f"(cannot delete; {fsck_advice(self.device)})"
        return [
            *(f"{path}  {decimal(size)}" for path, size in self.files),
            f"unmanaged: {len(self.files)} files, {decimal(self.total_bytes)}",
            *(f"{path} {cannot}" for path in self.unresolvable),
        ]


def build_prune_plan(
    tree: CardTree,
    managed: Mapping[str, FileEntry],
    protect: tuple[str, ...],
    table: UpcaseTable,
    device: str,
) -> PrunePlan:
    files = [
        (path, tree.file_size(path, collision_key(path.name, table)) or 0)
        for path in unmanaged_files(tree, managed, protect)
    ]
    return PrunePlan(files, list(tree.unresolvable), device)
