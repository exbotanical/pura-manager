import hashlib
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.fs import FileStamp

from pura_manager.config.model import TransformSettings
from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura
from pura_manager.transform.art import ArtPolicy
from pura_manager.transform.stage import (
    ArtTransform,
    AudioTransform,
    SkippedFile,
    StagedFile,
    Stager,
    StageRequest,
)
from tests.transform.media import copy_fixture, jpeg, seed

if TYPE_CHECKING:
    from pathlib import Path

POLICY = ArtPolicy(
    TransformSettings(art_max_px=1000, art_jpeg_quality=90),
    ShanlingM0Pura.converted_art_modes,
)


@dataclass
class Unchanged:
    seen: list[str] = field(default_factory=list[str])

    def apply(self, path: Path) -> bool:
        self.seen.append(path.name)
        return False


def test_audio_is_staged_and_retagged(tmp_path: Path) -> None:
    source = copy_fixture("FLAC", tmp_path)
    seed(source, "FLAC", ["Jungle", "Drum & Bass"], [])
    original = hashlib.sha256(source.read_bytes()).hexdigest()
    stager = Stager(tmp_path / "staging", 1024)
    request = StageRequest(
        1, source, "a.flac", AudioTransform("FLAC", "Jungle", POLICY)
    )
    staged = stager.stage(request)
    assert isinstance(staged, StagedFile)
    assert (
        staged.path.name,
        staged.source_sha256,
        staged.card_sha256 == hashlib.sha256(staged.path.read_bytes()).hexdigest(),
        staged.card_sha256 != original,
        staged.size == staged.path.stat().st_size,
        hashlib.sha256(source.read_bytes()).hexdigest(),
    ) == ("1-a.flac", original, True, True, True, original)


def test_unchanged_copy_keeps_the_source_digest(tmp_path: Path) -> None:
    source = tmp_path / "cover.jpg"
    _ = source.write_bytes(jpeg((300, 300)))
    staged = Stager(tmp_path / "staging", 64).stage(
        StageRequest(2, source, "cover.jpg", ArtTransform(POLICY))
    )
    assert isinstance(staged, StagedFile)
    assert staged.card_sha256 == staged.source_sha256


BEFORE = FileStamp(size=4096, mtime_ns=1, inode=10, device=1)


@pytest.mark.parametrize(
    "after",
    [
        FileStamp(size=4100, mtime_ns=2, inode=10, device=1),
        FileStamp(size=4096, mtime_ns=1, inode=11, device=1),
    ],
    ids=["rewritten", "replaced"],
)
def test_source_change_detected(tmp_path: Path, after: FileStamp) -> None:
    source = tmp_path / "a.flac"
    _ = source.write_bytes(b"x" * 4096)
    stamps = iter([BEFORE, after])
    stager = Stager(tmp_path / "staging", 1024, lambda _: next(stamps))
    result = stager.stage(StageRequest(1, source, "a.flac", Unchanged()))
    assert (
        isinstance(result, SkippedFile),
        list((tmp_path / "staging").iterdir()),
    ) == (
        True,
        [],
    )


def test_missing_source_is_skipped(tmp_path: Path) -> None:
    stager = Stager(tmp_path / "staging", 1024)
    result = stager.stage(StageRequest(1, tmp_path / "absent", "a", Unchanged()))
    assert isinstance(result, SkippedFile)


def test_at_most_two_staged(tmp_path: Path) -> None:
    sources: list[Path] = []
    for number in range(8):
        source = tmp_path / f"{number}.bin"
        _ = source.write_bytes(bytes([number]) * 100)
        sources.append(source)
    staging = tmp_path / "staging"
    stager = Stager(staging, 64)
    requests = [StageRequest(n, s, s.name, Unchanged()) for n, s in enumerate(sources)]
    waiting: list[int] = []
    for result in stager.stage_all(requests, workers=4):
        assert isinstance(result, StagedFile)
        _ = threading.Event().wait(0.02)
        waiting.append(len(list(staging.iterdir())) - 1)
        result.path.unlink()
    assert (len(waiting), max(waiting) <= 2) == (8, True)
