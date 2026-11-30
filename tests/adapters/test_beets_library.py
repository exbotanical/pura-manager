import hashlib
import shutil
import sqlite3
from contextlib import closing
from typing import TYPE_CHECKING, override

import pytest
from beets.dbcore.db import DBAccessError
from beets.library import Item

from pura_manager.adapters.beets_library import (
    BeetsLibraryReader,
    ReadOnlyLibrary,
    open_library,
)
from pura_manager.config.model import LibrarySettings
from pura_manager.library.records import LibraryCounts, QueryWords
from pura_manager.runtime.errors import LibrarySchemaError
from tests.fakes import MUSIC, FakeAlbum, FakeLibraryReader

if TYPE_CHECKING:
    from pathlib import Path

    from tests.beets_fixture import BeetsDatabase


def library_settings(database: Path, music: Path, state: Path) -> LibrarySettings:
    return LibrarySettings(
        database=database,
        directory=music,
        archive_subfolder="music_archive",
        field_types={"missing": "int"},
        manager_lock=state / "mutate.lock",
    )


def _fingerprint(beets_db: BeetsDatabase) -> tuple[str, int, list[str]]:
    data = beets_db.database.read_bytes()
    return (
        hashlib.sha256(data).hexdigest(),
        beets_db.database.stat().st_mtime_ns,
        sorted(path.name for path in beets_db.root.iterdir()),
    )


def test_constructs_on_read_only_connection(
    beets_db: BeetsDatabase, tmp_path: Path
) -> None:
    before = _fingerprint(beets_db)
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        albums = reader.albums(QueryWords(("genres:Process",)))
    assert ([album.album for album in albums], _fingerprint(beets_db)) == (
        ["Drumming"],
        before,
    )


def test_write_raises(beets_db: BeetsDatabase) -> None:
    library = ReadOnlyLibrary(beets_db.database, str(beets_db.music))
    try:
        with pytest.raises((sqlite3.OperationalError, DBAccessError)):
            _ = library.add(Item(title="new"))
    finally:
        library.close()


@pytest.mark.parametrize(
    "damage",
    [
        "DELETE FROM migrations WHERE name = 'relative_path' AND table_name = 'items'",
        "ALTER TABLE items DROP COLUMN composers",
        "DROP INDEX idx_item_album_id",
    ],
)
def test_precheck_rejects(beets_db: BeetsDatabase, tmp_path: Path, damage: str) -> None:
    copy = tmp_path / "copy/library.db"
    copy.parent.mkdir()
    _ = shutil.copyfile(beets_db.database, copy)
    with closing(sqlite3.connect(copy)) as conn, conn:
        _ = conn.execute(damage)
    damaged = hashlib.sha256(copy.read_bytes()).hexdigest()
    settings = library_settings(copy, beets_db.music, tmp_path)
    with pytest.raises(LibrarySchemaError), open_library(settings):
        pass
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == damaged


def test_user_config_not_read(
    beets_db: BeetsDatabase, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    beets_dir = tmp_path / "beetsdir"
    beets_dir.mkdir()
    _ = (beets_dir / "config.yaml").write_text(
        "include: [secrets.yaml]\nsort_album: year+\n"
    )
    secrets = beets_dir / "secrets.yaml"
    _ = secrets.write_text("discogs:\n  user_token: x\n")
    secrets.chmod(0)
    monkeypatch.setenv("BEETSDIR", str(beets_dir))
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        albums = reader.albums(QueryWords(("year:1900..",)))
    secrets.chmod(0o600)
    assert [album.album for album in albums] == ["Anticlines", "Drumming"]


def test_missing_is_integer(beets_db: BeetsDatabase, tmp_path: Path) -> None:
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        matched = reader.items_query("missing:1..")
        unmatched = reader.items_query("missing:2..")
    assert (len(matched), unmatched) == (3, [])


def test_records_carry_paths_and_genres(
    beets_db: BeetsDatabase, tmp_path: Path
) -> None:
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        album = reader.albums(QueryWords(("album:Drumming",)))[0]
        same = reader.album(album.id)
        absent = reader.album(999)
    first = album.items[0]
    assert (
        album.genres,
        first.path,
        first.format,
        (first.disc, first.track),
        same == album,
        absent,
    ) == (
        ("American Minimalism", "Process Music"),
        beets_db.music / "music_archive/Steve Reich/Drumming (1971)/01 Part I.flac",
        "FLAC",
        (1, 1),
        True,
        None,
    )


def test_missing_database_raises(tmp_path: Path) -> None:
    settings = library_settings(tmp_path / "absent.db", tmp_path / "Music", tmp_path)
    with pytest.raises(LibrarySchemaError), open_library(settings):
        pass


class TracingLibrary(ReadOnlyLibrary):
    """Records every SQL statement that its connections run."""

    statements: list[str]

    def __init__(self, path: Path, directory: str) -> None:
        self.statements = []
        super().__init__(path, directory)

    @override
    def _create_connection(self) -> sqlite3.Connection:
        conn = super()._create_connection()
        conn.set_trace_callback(self.statements.append)
        return conn


def test_counts_run_one_query(beets_db: BeetsDatabase) -> None:
    library = TracingLibrary(beets_db.database, str(beets_db.music))
    try:
        library.statements.clear()
        counts = BeetsLibraryReader(library).counts()
        selects = [
            s for s in library.statements if s.lstrip().upper().startswith("SELECT")
        ]
    finally:
        library.close()
    assert (counts, len(selects)) == (LibraryCounts(albums=2, items=3), 1)


def test_fake_reader_counts() -> None:
    reader = FakeLibraryReader(
        [FakeAlbum(1, "A", "One", MUSIC / "A", ("x", "y")).record()]
    )
    assert reader.counts() == LibraryCounts(albums=1, items=2)
