from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from music_manager_runtime.fs import sha256_file

from pura_manager.exfat.names import collision_key

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from pura_manager.card.manifest import FileEntry, Intent
    from pura_manager.card.scan import CardTree
    from pura_manager.exfat.upcase import UpcaseTable


@dataclass(frozen=True, slots=True)
class KeepNew:
    """The rename ran: the card file is the one the intent describes."""

    path: str
    entry: FileEntry


@dataclass(frozen=True, slots=True)
class KeepPrevious:
    """The rename did not run: the card file is the one it would have replaced."""

    path: str
    entry: FileEntry


@dataclass(frozen=True, slots=True)
class Drop:
    """No file is at the path; its manifest entry goes."""

    path: str


@dataclass(frozen=True, slots=True)
class RemoveFile:
    """The file matches neither entry; it and its manifest entry go."""

    path: str


type Resolution = KeepNew | KeepPrevious | Drop | RemoveFile


def resolve_intents(
    pending: Sequence[Intent], sha256_of: Callable[[str], str | None]
) -> list[Resolution]:
    """Decide each pending intent by the SHA-256 of the file now at its path.

    ``sha256_of`` returns None for a path with no file.
    """
    return [_resolve(intent, sha256_of(intent.path)) for intent in pending]


def _resolve(intent: Intent, digest: str | None) -> Resolution:
    if digest is None:
        return Drop(intent.path)
    if digest == intent.entry.card_sha256:
        return KeepNew(intent.path, intent.entry)
    if intent.previous is not None and digest == intent.previous.card_sha256:
        return KeepPrevious(intent.path, intent.previous)
    return RemoveFile(intent.path)


@dataclass(frozen=True, slots=True)
class RecoveryPlan:
    """What the next sync repairs first, and the manifest as it will then be."""

    resolutions: list[Resolution]
    partials: list[PurePosixPath]
    managed: dict[str, FileEntry]

    @property
    def empty(self) -> bool:
        return not self.resolutions and not self.partials


def card_sha256(card_root: Path) -> Callable[[str], str | None]:
    def digest(path: str) -> str | None:
        try:
            return sha256_file(card_root / path).hex()
        except FileNotFoundError:
            return None

    return digest


def plan_recovery(
    files: Mapping[str, FileEntry],
    pending: Sequence[Intent],
    tree: CardTree,
    sha256_of: Callable[[str], str | None],
    table: UpcaseTable,
) -> RecoveryPlan:
    """Resolve the pending intents and drop what recovery removes from ``tree``."""
    resolutions = resolve_intents(pending, sha256_of)
    managed = dict(files)
    for resolution in resolutions:
        match resolution:
            case KeepNew(path=path, entry=entry) | KeepPrevious(path=path, entry=entry):
                managed[path] = entry
            case Drop(path=path):
                _ = managed.pop(path, None)
            case RemoveFile(path=path):
                _ = managed.pop(path, None)
                removed = PurePosixPath(path)
                tree.forget(removed, collision_key(removed.name, table))
    partials = tree.partials()
    for partial in partials:
        tree.forget(partial, collision_key(partial.name, table))
    return RecoveryPlan(resolutions, partials, managed)
