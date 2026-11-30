from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pura_manager.library.records import (
        AlbumRecord,
        ItemRecord,
        LibraryCounts,
        Selector,
    )


class LibraryReader(Protocol):
    """Read access to the music library; no operation writes."""

    def albums(self, selector: Selector) -> list[AlbumRecord]: ...

    def items(self, selector: Selector) -> list[ItemRecord]: ...

    def items_query(self, text: str) -> list[ItemRecord]: ...

    def album(self, album_id: int) -> AlbumRecord | None: ...

    def counts(self) -> LibraryCounts: ...
