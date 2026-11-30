import os
import stat
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Literal

from pura_manager.exfat.names import collision_key

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from pura_manager.exfat.upcase import UpcaseTable

STATE_DIR = ".pura-manager"
PARTIAL_SUFFIX = ".pura-manager.partial"
ROOT = PurePosixPath()

type EntryKind = Literal["file", "dir", "other", "unresolvable"]
type CollisionKey = tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Entry:
    name: str
    kind: EntryKind
    size: int


@dataclass
class CardTree:
    """The entries of each card directory, keyed by exFAT collision key."""

    directories: dict[PurePosixPath, dict[CollisionKey, Entry]] = field(
        default_factory=dict[PurePosixPath, dict[CollisionKey, Entry]]
    )
    unresolvable: list[PurePosixPath] = field(default_factory=list[PurePosixPath])

    def entries(self, directory: PurePosixPath) -> Mapping[CollisionKey, Entry]:
        return self.directories.get(directory, {})

    def files(self) -> Iterator[PurePosixPath]:
        for directory, entries in sorted(self.directories.items()):
            for entry in entries.values():
                if entry.kind == "file":
                    yield directory / entry.name

    def entries_under(
        self, directory: PurePosixPath
    ) -> Iterator[tuple[PurePosixPath, Entry]]:
        """Yield every entry in ``directory`` and below it, with its path."""
        for listed, entries in sorted(self.directories.items()):
            if listed.is_relative_to(directory):
                for entry in entries.values():
                    yield listed / entry.name, entry

    def file_size(self, path: PurePosixPath, key: CollisionKey) -> int | None:
        entry = self.entries(path.parent).get(key)
        return entry.size if entry is not None and entry.kind == "file" else None

    def forget(self, path: PurePosixPath, key: CollisionKey) -> None:
        """Drop ``path`` from the tree, as recovery removes it before planning."""
        _ = self.directories.get(path.parent, {}).pop(key, None)

    def partials(self) -> list[PurePosixPath]:
        return [path for path in self.files() if path.name.endswith(PARTIAL_SUFFIX)]


class CardScanner:
    """Lists every card entry; the tool's state directory is not descended."""

    def __init__(
        self,
        table: UpcaseTable,
        lstat: Callable[[Path], os.stat_result] = os.lstat,
    ) -> None:
        self._table: UpcaseTable = table
        self._lstat: Callable[[Path], os.stat_result] = lstat

    def scan(self, root: Path) -> CardTree:
        tree = CardTree()
        pending = [ROOT]
        while pending:
            relative = pending.pop()
            entries: dict[CollisionKey, Entry] = {}
            tree.directories[relative] = entries
            with os.scandir(root / relative) as listing:
                names = sorted(entry.name for entry in listing)
            for name in names:
                entry = self._entry(root / relative / name, name)
                entries[collision_key(name, self._table)] = entry
                if entry.kind == "unresolvable":
                    tree.unresolvable.append(relative / name)
                elif entry.kind == "dir" and relative / name != PurePosixPath(
                    STATE_DIR
                ):
                    pending.append(relative / name)
        return tree

    def _entry(self, path: Path, name: str) -> Entry:
        try:
            status = self._lstat(path)
        except FileNotFoundError:
            # readdir lists the name, but the exFAT driver cannot look it up.
            return Entry(name, "unresolvable", 0)
        if stat.S_ISDIR(status.st_mode):
            return Entry(name, "dir", 0)
        if stat.S_ISREG(status.st_mode):
            return Entry(name, "file", status.st_size)
        return Entry(name, "other", status.st_size)
