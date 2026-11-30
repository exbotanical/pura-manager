import json
import signal
from pathlib import Path, PurePath, PurePosixPath
from typing import override

import pytest
from music_manager_runtime.errors import AbortedError
from music_manager_runtime.progress import ProgressState
from music_manager_runtime.signals import ShutdownController

from pura_manager.card.manifest import ManifestStore
from pura_manager.card.writer import CardWriter
from tests.manifest_entries import audio

UUID = "9C33-6BBD"
TARGET = PurePosixPath("Music/A/B/01 One.flac")


class CountingProgress(ProgressState):
    """Records each flushed chunk with the file then in progress."""

    def __init__(self) -> None:
        super().__init__()
        self.chunks: list[tuple[int, PurePath | None]] = []

    @override
    def flushed(self, nbytes: int) -> None:
        super().flushed(nbytes)
        self.chunks.append((nbytes, self.snapshot().oldest))


def _writer(
    card: Path, shutdown: ShutdownController, progress: ProgressState
) -> tuple[CardWriter, ManifestStore]:
    store = ManifestStore(card, UUID)
    _ = store.load()
    return CardWriter(card, store, shutdown, progress, 4096), store


def _source(tmp_path: Path, size: int) -> Path:
    source = tmp_path / "staged"
    _ = source.write_bytes(bytes(range(256)) * (size // 256))
    return source


def test_writes_and_journals(tmp_path: Path) -> None:
    card = tmp_path / "card"
    card.mkdir()
    writer, store = _writer(card, ShutdownController(lambda _: None), ProgressState())
    source = _source(tmp_path, 10240)
    writer.write(source, TARGET, audio(), None)
    ops = [
        json.loads(line)["op"] for line in store.journal_path.read_text().splitlines()
    ]
    assert (
        (card / TARGET).read_bytes() == source.read_bytes(),
        ops,
        sorted(path.name for path in (card / TARGET).parent.iterdir()),
        dict(store.files),
    ) == (True, ["intent", "wrote"], ["01 One.flac"], {str(TARGET): audio()})


def test_abort_removes_partial(tmp_path: Path) -> None:
    card = tmp_path / "card"
    card.mkdir()
    shutdown = ShutdownController(lambda _: None)
    shutdown.receive(signal.SIGINT)
    shutdown.receive(signal.SIGINT)
    writer, store = _writer(card, shutdown, ProgressState())
    with pytest.raises(AbortedError):
        writer.write(_source(tmp_path, 10240), TARGET, audio(), None)
    assert (list((card / TARGET).parent.iterdir()), dict(store.files)) == ([], {})


def test_progress_counts_flushed_bytes(tmp_path: Path) -> None:
    card = tmp_path / "card"
    card.mkdir()
    progress = CountingProgress()
    writer, _ = _writer(card, ShutdownController(lambda _: None), progress)
    writer.write(_source(tmp_path, 10240), TARGET, audio(), None)
    after = progress.snapshot()
    assert (progress.chunks, after.files_done, after.oldest) == (
        [(4096, TARGET), (4096, TARGET), (2048, TARGET)],
        1,
        None,
    )


def test_delete_removes_emptied_parents(tmp_path: Path) -> None:
    card = tmp_path / "card"
    card.mkdir()
    writer, store = _writer(card, ShutdownController(lambda _: None), ProgressState())
    writer.write(_source(tmp_path, 256), TARGET, audio(), None)
    other = PurePosixPath("Music/A/keep.flac")
    _ = (card / other).write_bytes(b"x")
    writer.delete(TARGET, PurePosixPath("Music"))
    assert (
        sorted(p.name for p in (card / "Music/A").iterdir()),
        dict(store.files),
    ) == (
        ["keep.flac"],
        {},
    )
