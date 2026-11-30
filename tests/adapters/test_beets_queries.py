from typing import TYPE_CHECKING

import pytest

from pura_manager.adapters.beets_library import open_library
from pura_manager.adapters.beets_queries import validate_query_words
from pura_manager.library.records import (
    AllOf,
    FieldEquals,
    ItemsUnder,
    QueryWords,
    Selector,
)
from pura_manager.runtime.errors import RuleError
from tests.adapters.test_beets_library import library_settings

if TYPE_CHECKING:
    from pathlib import Path

    from tests.beets_fixture import BeetsDatabase


@pytest.mark.parametrize("text", ["", "album:", "album::", "album:'open", "   "])
def test_rejects(text: str) -> None:
    with pytest.raises(RuleError):
        _ = validate_query_words(text)


def test_splits_like_a_shell() -> None:
    assert validate_query_words("album:'Music for 18' year:1976") == (
        "album:Music for 18",
        "year:1976",
    )


@pytest.mark.parametrize(
    ("selector", "albums"),
    [
        (FieldEquals("albumartist", "Steve Reich"), ["Drumming"]),
        (FieldEquals("albumartist", "steve reich"), []),
        (FieldEquals("albumartist", "Steve"), []),
        (
            AllOf(
                (FieldEquals("albumartist", "Steve Reich"), FieldEquals("album", "x"))
            ),
            [],
        ),
        (
            AllOf(
                (
                    FieldEquals("albumartist", "Steve Reich"),
                    FieldEquals("album", "Drumming"),
                )
            ),
            ["Drumming"],
        ),
        (QueryWords(("genres:Experimental",)), ["Anticlines"]),
    ],
)
def test_albums_by_selector(
    beets_db: BeetsDatabase, tmp_path: Path, selector: Selector, albums: list[str]
) -> None:
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        found = [album.album for album in reader.albums(selector)]
    assert found == albums


def test_items_under_selects_albums_and_items(
    beets_db: BeetsDatabase, tmp_path: Path
) -> None:
    folder = beets_db.music / "music_archive/Steve Reich"
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader:
        albums = [album.album for album in reader.albums(ItemsUnder(folder))]
        items = [item.title for item in reader.items(ItemsUnder(folder))]
        titled = reader.items(
            AllOf(
                (
                    FieldEquals("artist", "Lucrecia Dalt"),
                    FieldEquals("title", "Helio Tanz"),
                )
            )
        )
    assert (albums, items, [item.track for item in titled]) == (
        ["Drumming"],
        ["Part I", "Part II"],
        [10],
    )


def test_beets_parse_error_raises_rule_error(
    beets_db: BeetsDatabase, tmp_path: Path
) -> None:
    settings = library_settings(beets_db.database, beets_db.music, tmp_path)
    with open_library(settings) as reader, pytest.raises(RuleError):
        _ = reader.items_query("year:abc..def")
