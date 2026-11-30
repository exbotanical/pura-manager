import os
from pathlib import Path, PurePosixPath

from pura_manager.card.scan import CardScanner, Entry
from pura_manager.exfat.names import collision_key
from pura_manager.exfat.upcase import UpcaseTable

TABLE = UpcaseTable.load()


def _card(root: Path) -> None:
    (root / "Music/A").mkdir(parents=True)
    (root / "_explaylist_data").mkdir()
    (root / ".pura-manager").mkdir()
    _ = (root / "Music/A/01.flac").write_bytes(b"abc")
    _ = (root / "Music/A/02.flac.pura-manager.partial").write_bytes(b"x")
    _ = (root / ".pura-manager/manifest.json.pura-manager.partial").write_bytes(b"{}")
    _ = (root / "_explaylist_data/Playlist1.m3u").write_bytes(b"A:\\x\r\n")


def test_unresolvable_recorded(tmp_path: Path) -> None:
    _card(tmp_path)

    def lstat(path: Path) -> os.stat_result:
        if path.name == "_explaylist_data":
            raise FileNotFoundError(path)
        return os.lstat(path)

    tree = CardScanner(TABLE, lstat).scan(tmp_path)
    root = tree.entries(PurePosixPath())
    assert (
        tree.unresolvable,
        root[collision_key("_EXPLAYLIST_DATA", TABLE)],
        PurePosixPath("_explaylist_data") in tree.directories,
    ) == (
        [PurePosixPath("_explaylist_data")],
        Entry("_explaylist_data", "unresolvable", 0),
        False,
    )


def test_partials_listed(tmp_path: Path) -> None:
    _card(tmp_path)
    tree = CardScanner(TABLE).scan(tmp_path)
    assert (tree.partials(), list(tree.files())) == (
        [PurePosixPath("Music/A/02.flac.pura-manager.partial")],
        [
            PurePosixPath("Music/A/01.flac"),
            PurePosixPath("Music/A/02.flac.pura-manager.partial"),
            PurePosixPath("_explaylist_data/Playlist1.m3u"),
        ],
    )


def test_file_size_by_key(tmp_path: Path) -> None:
    _card(tmp_path)
    tree = CardScanner(TABLE).scan(tmp_path)
    path = PurePosixPath("Music/A/01.FLAC")
    assert (
        tree.file_size(path, collision_key(path.name, TABLE)),
        tree.file_size(PurePosixPath("Music/A"), collision_key("A", TABLE)),
    ) == (3, None)
