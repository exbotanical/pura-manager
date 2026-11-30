from dataclasses import dataclass
from typing import TYPE_CHECKING

from pura_manager.library.records import AllOf, FieldEquals
from pura_manager.runtime.errors import RuleError

if TYPE_CHECKING:
    from pura_manager.library.reader import LibraryReader
    from pura_manager.library.records import ItemRecord, Selector
    from pura_manager.playlists.model import PlaylistFile, TrackEntry


@dataclass(frozen=True, slots=True)
class Resolution:
    entry: TrackEntry
    items: tuple[ItemRecord, ...]
    error: str | None = None

    @property
    def item(self) -> ItemRecord | None:
        """Return the one matching item, or None when not exactly one matches."""
        return self.items[0] if len(self.items) == 1 else None


class PlaylistResolver:
    """Resolves each playlist entry to the library items it names."""

    def __init__(self, reader: LibraryReader) -> None:
        self._reader: LibraryReader = reader

    def resolve(self, entry: TrackEntry) -> Resolution:
        try:
            if entry.query is not None:
                items = self._reader.items_query(entry.query)
            else:
                items = self._reader.items(_selector(entry))
        except RuleError as error:
            return Resolution(entry, (), str(error))
        return Resolution(entry, tuple(items))

    def resolve_playlist(self, playlist: PlaylistFile) -> list[Resolution]:
        return [self.resolve(entry) for entry in playlist.track]


def _selector(entry: TrackEntry) -> Selector:
    parts: list[Selector] = [
        FieldEquals("artist", entry.artist or ""),
        FieldEquals("title", entry.title or ""),
    ]
    if entry.album is not None:
        parts.append(FieldEquals("album", entry.album))
    return AllOf(tuple(parts))
