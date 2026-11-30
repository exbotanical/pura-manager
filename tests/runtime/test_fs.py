import hashlib
from typing import TYPE_CHECKING

from pura_manager.runtime.fs import FileStamp, atomic_write, sha256_file

if TYPE_CHECKING:
    from pathlib import Path


def test_atomic_write_replaces(tmp_path: Path) -> None:
    target = tmp_path / "rules.toml"
    _ = target.write_bytes(b"old")
    atomic_write(target, b"new")
    assert ([path.name for path in tmp_path.iterdir()], target.read_bytes()) == (
        ["rules.toml"],
        b"new",
    )


def test_sha256_and_stamp(tmp_path: Path) -> None:
    path = tmp_path / "a"
    _ = path.write_bytes(b"abc")
    stamp = FileStamp.of(path)
    assert (sha256_file(path), stamp.size) == (hashlib.sha256(b"abc").hexdigest(), 3)
