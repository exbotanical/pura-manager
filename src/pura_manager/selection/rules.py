import os
import shlex
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Annotated, Literal, override

from music_manager_runtime.config import AbsolutePath, FrozenModel
from music_manager_runtime.errors import UsageError
from pydantic import Field

from pura_manager.adapters.beets_queries import validate_query_words
from pura_manager.library.records import AllOf, FieldEquals, ItemsUnder, QueryWords
from pura_manager.library.records import Selector as LibrarySelector

type Text = Annotated[str, Field(min_length=1)]


class BaseRule(FrozenModel, ABC):
    """Selects albums by a stored criterion, so later imports join its selection."""

    exclude: bool = False

    @abstractmethod
    def selector(self) -> LibrarySelector: ...

    @abstractmethod
    def options(self) -> list[str]:
        """Return the select add options that build this rule."""

    def describe(self) -> str:
        return shlex.join([*(["--exclude"] if self.exclude else []), *self.options()])


class ArtistRule(BaseRule):
    kind: Literal["artist"] = "artist"
    artist: Text

    @override
    def selector(self) -> LibrarySelector:
        return FieldEquals("albumartist", self.artist)

    @override
    def options(self) -> list[str]:
        return ["--artist", self.artist]


class AlbumRule(BaseRule):
    kind: Literal["album"] = "album"
    album: Text
    artist: Text | None = None

    @override
    def selector(self) -> LibrarySelector:
        album = FieldEquals("album", self.album)
        if self.artist is None:
            return album
        return AllOf((FieldEquals("albumartist", self.artist), album))

    @override
    def options(self) -> list[str]:
        artist = [] if self.artist is None else ["--artist", self.artist]
        return [*artist, "--album", self.album]


class PathRule(BaseRule):
    kind: Literal["path"] = "path"
    path: AbsolutePath

    @override
    def selector(self) -> LibrarySelector:
        return ItemsUnder(self.path)

    @override
    def options(self) -> list[str]:
        return ["--path", str(self.path)]


class QueryRule(BaseRule):
    kind: Literal["query"] = "query"
    query: Text

    @override
    def selector(self) -> LibrarySelector:
        return QueryWords(validate_query_words(self.query))

    @override
    def options(self) -> list[str]:
        return ["--query", self.query]


type Rule = Annotated[
    ArtistRule | AlbumRule | PathRule | QueryRule, Field(discriminator="kind")
]


class RulesFile(FrozenModel):
    schema_: Annotated[Literal[1], Field(alias="schema")]
    rule: tuple[Rule, ...] = ()


def rule_from_specifiers(
    *,
    artist: str | None,
    album: str | None,
    path: Path | None,
    query: str | None,
    exclude: bool,
) -> Rule:
    """Build the one rule that the select add and remove options describe."""
    given = [name for name, value in _specifiers(artist, album, path, query) if value]
    match given:
        case ["artist"] if artist:
            return ArtistRule(artist=artist, exclude=exclude)
        case ["album"] | ["artist", "album"] if album:
            return AlbumRule(album=album, artist=artist or None, exclude=exclude)
        case ["path"] if path:
            absolute = Path(os.path.normpath(path.expanduser().absolute()))
            return PathRule(path=absolute, exclude=exclude)
        case ["query"] if query:
            _ = validate_query_words(query)
            return QueryRule(query=query, exclude=exclude)
        case []:
            message = "give --artist, --album, --path, or --query"
            raise UsageError(message)
        case _:
            message = f"these options do not combine: {', '.join(given)}"
            raise UsageError(message)


def _specifiers(
    artist: str | None, album: str | None, path: Path | None, query: str | None
) -> tuple[tuple[str, object], ...]:
    return (("artist", artist), ("album", album), ("path", path), ("query", query))
