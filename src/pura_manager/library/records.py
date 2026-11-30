from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True, slots=True)
class ItemRecord:
    id: int
    album_id: int | None
    path: Path
    format: str
    artist: str
    title: str
    album: str
    disc: int
    track: int
    genres: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AlbumRecord:
    id: int
    albumartist: str
    album: str
    year: int
    genres: tuple[str, ...]
    artpath: Path | None
    items: tuple[ItemRecord, ...]


@dataclass(frozen=True, slots=True)
class LibraryCounts:
    albums: int
    items: int


type SelectorField = Literal["albumartist", "album", "artist", "title"]


@dataclass(frozen=True, slots=True)
class FieldEquals:
    """Selects by the exact, case-sensitive value of a field."""

    field: SelectorField
    value: str


@dataclass(frozen=True, slots=True)
class AllOf:
    parts: tuple[Selector, ...]


@dataclass(frozen=True, slots=True)
class ItemsUnder:
    """Selects the items in ``path`` or below it, and the albums that have one."""

    path: Path


@dataclass(frozen=True, slots=True)
class QueryWords:
    """A query in the library's own syntax, split into words."""

    words: tuple[str, ...]


type Selector = FieldEquals | AllOf | ItemsUnder | QueryWords
