from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pura_manager.runtime.errors import RuleError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Sequence
    from pathlib import Path

    from pura_manager.library.reader import LibraryReader
    from pura_manager.library.records import AlbumRecord
    from pura_manager.selection.rules import Rule
    from pura_manager.selection.store import RuleStore


def file_size(path: Path) -> int:
    """Return the size of ``path``, or 0 when it is missing."""
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


@dataclass(frozen=True, slots=True)
class Totals:
    albums: int
    tracks: int
    bytes: int


@dataclass(frozen=True, slots=True)
class SelectionChange:
    kind: Literal["add", "remove"]
    rule: Rule
    matched: tuple[AlbumRecord, ...]
    rule_totals: Totals
    selection_totals: Totals


@dataclass(frozen=True, slots=True)
class RuleMatches:
    rule: Rule
    albums: tuple[AlbumRecord, ...]
    totals: Totals


class SelectionService:
    """Evaluates the selection rules against the library and edits the rules file."""

    def __init__(
        self,
        reader: LibraryReader,
        store: RuleStore,
        size_of: Callable[[Path], int] = file_size,
    ) -> None:
        self._reader: LibraryReader = reader
        self._store: RuleStore = store
        self._size_of: Callable[[Path], int] = size_of

    def matches(self, rule: Rule) -> list[AlbumRecord]:
        return self._reader.albums(rule.selector())

    def rules(self) -> list[RuleMatches]:
        return [self._rule_matches(rule) for rule in self._store.load().rule]

    def selected_albums(self) -> list[AlbumRecord]:
        return self._select(self._store.load().rule)

    def album_size(self, album: AlbumRecord) -> int:
        return sum(self._size_of(item.path) for item in album.items)

    def totals(self, albums: Iterable[AlbumRecord]) -> Totals:
        counted = list(albums)
        return Totals(
            len(counted),
            sum(len(album.items) for album in counted),
            sum(map(self.album_size, counted)),
        )

    def preview_add(self, rule: Rule) -> SelectionChange:
        rules = self._store.load().rule
        if rule in rules:
            message = f"the rule {rule.describe()} exists"
            raise RuleError(message)
        matched = self._rule_matches(rule)
        if not matched.albums:
            message = f"the rule {rule.describe()} matches no album"
            raise RuleError(message)
        selection = self._select((*rules, rule))
        return SelectionChange(
            "add", rule, matched.albums, matched.totals, self.totals(selection)
        )

    def preview_remove(self, rule: Rule) -> SelectionChange:
        rules = self._store.load().rule
        if rule not in rules:
            message = f"no rule {rule.describe()}"
            raise RuleError(message)
        matched = self._rule_matches(rule)
        selection = self._select([kept for kept in rules if kept != rule])
        return SelectionChange(
            "remove", rule, matched.albums, matched.totals, self.totals(selection)
        )

    def apply(self, change: SelectionChange) -> None:
        if change.kind == "add":
            self._store.add(change.rule)
        else:
            _ = self._store.remove(change.rule)

    def _rule_matches(self, rule: Rule) -> RuleMatches:
        albums = tuple(self.matches(rule))
        return RuleMatches(rule, albums, self.totals(albums))

    def _select(self, rules: Sequence[Rule]) -> list[AlbumRecord]:
        included: dict[int, AlbumRecord] = {}
        excluded: set[int] = set()
        for rule in rules:
            for album in self.matches(rule):
                if rule.exclude:
                    excluded.add(album.id)
                else:
                    _ = included.setdefault(album.id, album)
        kept = [
            album for album_id, album in included.items() if album_id not in excluded
        ]
        return sorted(kept, key=_album_order)


def _album_order(album: AlbumRecord) -> tuple[str, str, int]:
    return (album.albumartist.casefold(), album.album.casefold(), album.id)
