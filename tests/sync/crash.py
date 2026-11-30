from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from pura_manager.card.manifest import ManifestStore

if TYPE_CHECKING:
    import pytest

    from pura_manager.card.manifest import JournalRecord


class SimulatedCrash(SystemExit):
    pass


@dataclass
class CrashAfter:
    """Ends the process at the k-th card journal append, rename, unlink, or rmdir.

    Every later one of those operations fails as well, as a process killed at
    that point performs none of them.
    """

    card: Path
    crash_at: int | None
    count: int = 0
    crashed: bool = False

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        rename = Path.rename
        replace = Path.replace
        unlink = Path.unlink
        rmdir = Path.rmdir
        append = ManifestStore.append

        def counted_rename(path: Path, target: Path) -> Path:
            self._step(path)
            return rename(path, target)

        def counted_replace(path: Path, target: Path) -> Path:
            self._step(path)
            return replace(path, target)

        def counted_unlink(path: Path, *, missing_ok: bool = False) -> None:
            self._step(path)
            unlink(path, missing_ok=missing_ok)

        def counted_rmdir(path: Path) -> None:
            self._step(path)
            rmdir(path)

        def counted_append(
            store: ManifestStore, record: JournalRecord, *, fsync: bool
        ) -> None:
            self._step(store.journal_path)
            append(store, record, fsync=fsync)

        monkeypatch.setattr(Path, "rename", counted_rename)
        monkeypatch.setattr(Path, "replace", counted_replace)
        monkeypatch.setattr(Path, "unlink", counted_unlink)
        monkeypatch.setattr(Path, "rmdir", counted_rmdir)
        monkeypatch.setattr(ManifestStore, "append", counted_append)

    def _step(self, path: Path) -> None:
        if not path.is_relative_to(self.card):
            return
        if self.crashed or self.count == self.crash_at:
            self.crashed = True
            raise SimulatedCrash(1)
        self.count += 1
