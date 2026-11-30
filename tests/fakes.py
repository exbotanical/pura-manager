import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from music_manager_runtime.testing import Recording

from pura_manager.config.loader import load_settings
from pura_manager.library.records import (
    AlbumRecord,
    AllOf,
    FieldEquals,
    ItemRecord,
    ItemsUnder,
    LibraryCounts,
    QueryWords,
    Selector,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pura_manager.config.model import Settings

MUSIC = Path("/library/Music")
# What supported versions of lsblk and udisksctl print when asked for them.
VERSION_RECORDINGS = (
    (("*/lsblk", "--version"), Recording(stdout=b"lsblk from util-linux 2.41.2\n")),
    (
        ("*/udisksctl", "info", "-p", "Manager"),
        Recording(stdout=b"    Version:                    2.10.1\n"),
    ),
)


@dataclass(frozen=True, slots=True)
class FakeAlbum:
    """The fields of an album record, with defaults, and the tracks it holds."""

    id: int
    albumartist: str
    album: str
    folder: Path
    tracks: Sequence[str] = ("One",)
    year: int = 2000
    genres: tuple[str, ...] = ()
    artpath: Path | None = None
    extension: str = "flac"
    file_format: str = "FLAC"

    def record(self) -> AlbumRecord:
        items = tuple(
            ItemRecord(
                id=self.id * 100 + number,
                album_id=self.id,
                path=self.folder / f"{number:02} {name}.{self.extension}",
                format=self.file_format,
                artist=self.albumartist,
                title=name,
                album=self.album,
                disc=1,
                track=number,
                genres=self.genres,
            )
            for number, name in enumerate(self.tracks, start=1)
        )
        return AlbumRecord(
            id=self.id,
            albumartist=self.albumartist,
            album=self.album,
            year=self.year,
            genres=self.genres,
            artpath=self.artpath,
            items=items,
        )


@dataclass(frozen=True, slots=True)
class FakeLibraryReader:
    """Evaluates selectors over fixed records, as the beets adapter would."""

    records: Sequence[AlbumRecord]

    def albums(self, selector: Selector) -> list[AlbumRecord]:
        return [
            record
            for record in self.records
            if any(_matches(selector, record, entry) for entry in record.items)
        ]

    def items(self, selector: Selector) -> list[ItemRecord]:
        return [
            entry
            for record in self.records
            for entry in record.items
            if _matches(selector, record, entry)
        ]

    def items_query(self, text: str) -> list[ItemRecord]:
        return self.items(QueryWords(tuple(shlex.split(text))))

    def counts(self) -> LibraryCounts:
        items = sum(len(record.items) for record in self.records)
        return LibraryCounts(albums=len(self.records), items=items)

    def album(self, album_id: int) -> AlbumRecord | None:
        return next((record for record in self.records if record.id == album_id), None)


def _field(name: str, record: AlbumRecord, entry: ItemRecord) -> str:
    values = {
        "albumartist": record.albumartist,
        "album": entry.album,
        "artist": entry.artist,
        "title": entry.title,
        "path": str(entry.path),
    }
    return values[name]


def _matches(selector: Selector, record: AlbumRecord, entry: ItemRecord) -> bool:
    match selector:
        case FieldEquals(field=name, value=value):
            return _field(name, record, entry) == value
        case AllOf(parts=parts):
            return all(_matches(part, record, entry) for part in parts)
        case ItemsUnder(path=path):
            return entry.path.is_relative_to(path)
        case QueryWords(words=words):
            return all(_word_matches(word, record, entry) for word in words)


def _word_matches(word: str, record: AlbumRecord, entry: ItemRecord) -> bool:
    name, _, value = word.partition(":")
    if name == "genres":
        return any(value.casefold() in genre.casefold() for genre in record.genres)
    return value.casefold() in _field(name, record, entry).casefold()


def make_settings(
    root: Path, *extra: str, music: Path = MUSIC, database: Path | None = None
) -> Settings:
    """Load settings with the card UUID and ``extra`` TOML lines set."""
    config = root / "settings.toml"
    root.mkdir(parents=True, exist_ok=True)
    lines = [
        "[library]",
        f'database = "{database or root / "library.db"}"',
        f'directory = "{music}"',
        f'manager_lock = "{root / "mutate.lock"}"',
        "[card]",
        'uuid = "9C33-6BBD"',
        *extra,
    ]
    _ = config.write_text("\n".join(lines) + "\n")
    return load_settings(config)
