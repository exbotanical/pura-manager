from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from music_manager_runtime.fs import sha256_file

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from pura_manager.card.manifest import FileEntry


@dataclass(frozen=True, slots=True)
class Mismatch:
    kind: Literal["missing", "size", "hash"]
    path: str


def verify_files(mount: Path, files: Mapping[str, FileEntry]) -> list[Mismatch]:
    """Re-read each managed file and compare it with its manifest entry."""
    mismatches: list[Mismatch] = []
    for path, entry in sorted(files.items()):
        card_file = mount / path
        try:
            size = card_file.stat().st_size
        except FileNotFoundError:
            mismatches.append(Mismatch("missing", path))
            continue
        if size != entry.card_size:
            mismatches.append(Mismatch("size", path))
        elif sha256_file(card_file).hex() != entry.card_sha256:
            mismatches.append(Mismatch("hash", path))
    return mismatches
