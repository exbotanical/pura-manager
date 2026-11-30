from typing import TYPE_CHECKING

import pytest

from pura_manager.runtime.errors import RuleError
from pura_manager.selection.rules import AlbumRule, ArtistRule, PathRule, QueryRule
from pura_manager.selection.service import SelectionService, Totals
from pura_manager.selection.store import RuleStore
from tests.fakes import MUSIC, FakeAlbum, FakeLibraryReader

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pura_manager.selection.rules import Rule

RECORDS = tuple(
    fake.record()
    for fake in (
        FakeAlbum(
            1,
            "Steve Reich",
            "Drumming",
            MUSIC / "Steve Reich/Drumming",
            ("A", "B"),
            genres=("Process Music",),
        ),
        FakeAlbum(2, "Steve Reich", "Different Trains", MUSIC / "Steve Reich/Trains"),
        FakeAlbum(
            3, "Goldie", "Timeless", MUSIC / "Goldie/Timeless", genres=("Jungle",)
        ),
    )
)


def _service(tmp_path: Path) -> SelectionService:
    return SelectionService(
        FakeLibraryReader(RECORDS), RuleStore(tmp_path / "rules.toml"), lambda _: 10
    )


@pytest.mark.parametrize(
    ("rules", "expected"),
    [
        ((ArtistRule(artist="Steve Reich"),), ["Different Trains", "Drumming"]),
        ((ArtistRule(artist="steve reich"),), []),
        (
            (
                ArtistRule(artist="Steve Reich"),
                AlbumRule(album="Drumming", exclude=True),
            ),
            ["Different Trains"],
        ),
        (
            (
                AlbumRule(album="Drumming", exclude=True),
                ArtistRule(artist="Steve Reich"),
            ),
            ["Different Trains"],
        ),
        (
            (PathRule(path=MUSIC / "Goldie"), QueryRule(query="genres:jungle")),
            ["Timeless"],
        ),
        ((QueryRule(query="genres:Jungle", exclude=True),), []),
    ],
)
def test_include_minus_exclude(
    tmp_path: Path, rules: tuple[Rule, ...], expected: list[str]
) -> None:
    store = RuleStore(tmp_path / "rules.toml")
    for rule in rules:
        store.add(rule)
    selected = _service(tmp_path).selected_albums()
    assert [record.album for record in selected] == expected


def test_preview_add_totals(tmp_path: Path) -> None:
    service = _service(tmp_path)
    service.apply(service.preview_add(ArtistRule(artist="Goldie")))
    change = service.preview_add(ArtistRule(artist="Steve Reich"))
    assert (change.rule_totals, change.selection_totals) == (
        Totals(2, 3, 30),
        Totals(3, 4, 40),
    )


def _add_nobody(service: SelectionService) -> object:
    return service.preview_add(ArtistRule(artist="Nobody"))


def _add_goldie(service: SelectionService) -> object:
    return service.preview_add(ArtistRule(artist="Goldie"))


def _remove_goldie(service: SelectionService) -> object:
    return service.preview_remove(ArtistRule(artist="Goldie"))


@pytest.mark.parametrize(
    ("existing", "action"),
    [
        ((), _add_nobody),
        ((ArtistRule(artist="Goldie"),), _add_goldie),
        ((), _remove_goldie),
    ],
    ids=["no-album", "duplicate", "absent"],
)
def test_refused(
    tmp_path: Path,
    existing: tuple[Rule, ...],
    action: Callable[[SelectionService], object],
) -> None:
    store = RuleStore(tmp_path / "rules.toml")
    for rule in existing:
        store.add(rule)
    with pytest.raises(RuleError):
        _ = action(_service(tmp_path))


def test_remove_applies(tmp_path: Path) -> None:
    service = _service(tmp_path)
    service.apply(service.preview_add(ArtistRule(artist="Goldie")))
    change = service.preview_remove(ArtistRule(artist="Goldie"))
    service.apply(change)
    assert (change.matched[0].album, service.selected_albums()) == ("Timeless", [])
