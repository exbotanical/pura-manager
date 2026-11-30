import logging
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, override
from urllib.parse import quote

import beets
from beets import plugins
from beets.dbcore.query import ParsingError, PathQuery
from beets.library import Album, Item, Library

from pura_manager.adapters.beets_queries import compile_selector, validate_query_words
from pura_manager.library.records import (
    AlbumRecord,
    ItemRecord,
    ItemsUnder,
    LibraryCounts,
    QueryWords,
    Selector,
)
from pura_manager.runtime.errors import LibrarySchemaError, RuleError
from pura_manager.runtime.lock import Flock

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Sequence

    from pura_manager.config.model import LibrarySettings

log = logging.getLogger(__name__)

MEMORY_DATABASE = ":memory:"
# Each query yields (kind, name, detail) rows of one schema entry kind.
SCHEMA_OBJECTS = (
    "SELECT type, name, tbl_name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
)
SCHEMA_COLUMNS = (
    "SELECT 'column', m.name, p.name FROM sqlite_master AS m"
    " JOIN pragma_table_info(m.name) AS p WHERE m.type = 'table'"
)
COUNT_QUERY = "SELECT (SELECT COUNT(*) FROM albums), (SELECT COUNT(*) FROM items)"
SCHEMA_MIGRATIONS = "SELECT 'migration', name, table_name FROM migrations"

type SchemaEntry = tuple[str, str, str]

SQLITE_DQS_MINIMUM = (3, 29, 0)
# sqlite3 takes these flags as positional-only booleans.
DISABLED = False
ENABLED = True


def read_only_uri(path: Path) -> str:
    return f"file:{quote(os.fsdecode(path))}?mode=ro"


def prepare_beets_config(settings: LibrarySettings) -> None:
    """Configure beets from its defaults alone, so no user file is read."""
    beets.config.clear()
    beets.config.read(user=False, defaults=True)
    beets.config.set(
        {
            "plugins": ["types"],
            "pluginpath": [],
            "types": dict(settings.field_types),
            "create_backup_before_migrations": False,
        }
    )
    plugins.load_plugins()


class ClosableLibrary(Library):
    def close(self) -> None:
        self._close()


class ReadOnlyLibrary(ClosableLibrary):
    """A beets library whose every SQLite connection is opened ``mode=ro``."""

    @override
    def _create_connection(self) -> sqlite3.Connection:
        # Database._create_connection with a read-only URI.
        conn = sqlite3.connect(
            read_only_uri(self.path),
            uri=True,
            timeout=self.timeout,
            check_same_thread=False,
        )
        if sqlite3.sqlite_version_info >= SQLITE_DQS_MINIMUM:
            _ = conn.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DDL, DISABLED)
            _ = conn.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, DISABLED)
        self.add_functions(conn)
        if self.supports_extensions:
            conn.enable_load_extension(ENABLED)
            for path in self._extensions:
                conn.load_extension(path)
        conn.row_factory = sqlite3.Row
        return conn


def check_schema(database: Path) -> None:
    """Raise ``LibrarySchemaError`` unless beets can open ``database`` unchanged.

    Opening writes whatever a library that beets creates has and ``database``
    lacks: a migration, a column, a table, or an index. ``prepare_beets_config``
    runs first, so the reference library makes no backup.
    """
    reference = ClosableLibrary(MEMORY_DATABASE, set_music_dir=False)
    try:
        with reference.transaction() as transaction:
            required = _schema(transaction.query)
    finally:
        reference.close()
    try:
        with closing(sqlite3.connect(read_only_uri(database), uri=True)) as conn:
            present = _schema(lambda sql: conn.execute(sql).fetchall())
    except sqlite3.Error as error:
        message = f"cannot read the beets library {database}: {error}"
        raise LibrarySchemaError(message) from None
    if missing := sorted(required - present):
        rendered = ", ".join(" ".join(entry) for entry in missing)
        message = f"opening {database} would add {rendered}; run beet once"
        raise LibrarySchemaError(message)


class BeetsLibraryReader:
    """A ``LibraryReader`` over one read-only beets library."""

    def __init__(self, library: ReadOnlyLibrary) -> None:
        self._library: ReadOnlyLibrary = library

    def albums(self, selector: Selector) -> list[AlbumRecord]:
        with self._library.music_dir_context(), _rejected_queries():
            match selector:
                case ItemsUnder(path=path):
                    query = PathQuery("path", os.fsencode(path))
                    ids = dict.fromkeys(
                        item.album_id for item in self._library.items(query)
                    )
                    found = (self._library.get_album(i) for i in ids if i)
                    albums = [album for album in found if album is not None]
                case QueryWords(words=words):
                    albums = list(self._library.albums(list(words)))
                case _:
                    albums = list(self._library.albums(compile_selector(selector)))
            return [_album_record(album) for album in albums]

    def items(self, selector: Selector) -> list[ItemRecord]:
        with self._library.music_dir_context(), _rejected_queries():
            if isinstance(selector, QueryWords):
                found = self._library.items(list(selector.words))
            else:
                found = self._library.items(compile_selector(selector))
            return [_item_record(item) for item in found]

    def items_query(self, text: str) -> list[ItemRecord]:
        return self.items(QueryWords(validate_query_words(text)))

    def counts(self) -> LibraryCounts:
        with self._library.transaction() as transaction:
            row = transaction.query(COUNT_QUERY)[0]
        return LibraryCounts(albums=int(row[0]), items=int(row[1]))

    def album(self, album_id: int) -> AlbumRecord | None:
        with self._library.music_dir_context():
            album = self._library.get_album(album_id)
            return None if album is None else _album_record(album)


@contextmanager
def open_library(settings: LibrarySettings) -> Generator[BeetsLibraryReader]:
    """Open the beets library read-only while sharing beets-manager's lock."""
    with Flock(settings.manager_lock, shared=True):
        prepare_beets_config(settings)
        check_schema(settings.database)
        try:
            library = ReadOnlyLibrary(settings.database, str(settings.directory))
        except sqlite3.Error as error:
            message = f"cannot open the beets library {settings.database}: {error}"
            raise LibrarySchemaError(message) from None
        log.info("opened %s read-only", settings.database)
        try:
            yield BeetsLibraryReader(library)
        finally:
            library.close()


def _schema(query: Callable[[str], Sequence[Sequence[object]]]) -> set[SchemaEntry]:
    entries = (
        *query(SCHEMA_OBJECTS),
        *query(SCHEMA_COLUMNS),
        *query(SCHEMA_MIGRATIONS),
    )
    return {(str(kind), str(name), str(detail)) for kind, name, detail in entries}


@contextmanager
def _rejected_queries() -> Generator[None]:
    try:
        yield
    except ParsingError as error:
        message = f"beets rejected the query: {error}"
        raise RuleError(message) from None


def _album_record(album: Album) -> AlbumRecord:
    return AlbumRecord(
        id=_id(album.id),
        albumartist=str(album.albumartist),
        album=str(album.album),
        year=int(album.year),
        genres=tuple(str(genre) for genre in album.genres),
        artpath=_path(album.artpath),
        items=tuple(_item_record(item) for item in album.items()),
    )


def _item_record(item: Item) -> ItemRecord:
    path = _path(item.path)
    if path is None:
        message = f"beets item {item.id} has no path"
        raise LibrarySchemaError(message)
    return ItemRecord(
        id=_id(item.id),
        album_id=None if item.album_id is None else int(item.album_id),
        path=path,
        format=str(item.format),
        artist=str(item.artist),
        title=str(item.title),
        album=str(item.album),
        disc=int(item.disc or 0),
        track=int(item.track or 0),
        genres=tuple(str(genre) for genre in item.genres),
    )


def _id(value: int | None) -> int:
    if value is None:
        message = "beets returned a record without an id"
        raise LibrarySchemaError(message)
    return value


def _path(value: bytes | None) -> Path | None:
    return Path(os.fsdecode(value)) if value else None
