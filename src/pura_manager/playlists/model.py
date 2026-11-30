import shlex
from typing import Annotated, Self

from music_manager_runtime.config import FrozenModel
from pydantic import AfterValidator, Field, model_validator

from pura_manager.exfat.names import validate_component

PLAYLIST_SUFFIX = ".m3u"

type Text = Annotated[str, Field(min_length=1)]


def _playlist_name(name: str) -> str:
    if problems := validate_component(name + PLAYLIST_SUFFIX):
        message = f"{name + PLAYLIST_SUFFIX!r} is not a valid exFAT name: "
        raise ValueError(message + ", ".join(problems))
    return name


class TrackEntry(FrozenModel):
    artist: Text | None = None
    title: Text | None = None
    album: Text | None = None
    query: Text | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _one_specifier(self) -> Self:
        named = self.artist is not None and self.title is not None
        if named == (self.query is not None):
            message = "give either artist and title, or query"
            raise ValueError(message)
        if self.query is not None and self.album is not None:
            message = "album narrows only an artist and title"
            raise ValueError(message)
        if not named and (self.artist is not None or self.title is not None):
            message = "artist and title go together"
            raise ValueError(message)
        return self

    def describe(self) -> str:
        if self.query is not None:
            return f"query {shlex.quote(self.query)}"
        album = "" if self.album is None else f" album {shlex.quote(self.album)}"
        artist = shlex.quote(self.artist or "")
        return f"artist {artist} title {shlex.quote(self.title or '')}{album}"


class PlaylistFile(FrozenModel):
    name: Annotated[str, Field(min_length=1), AfterValidator(_playlist_name)]
    description: str | None = None
    track: Annotated[tuple[TrackEntry, ...], Field(min_length=1)]
