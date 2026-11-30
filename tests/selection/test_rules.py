from dataclasses import dataclass
from pathlib import Path

import pytest
from music_manager_runtime.errors import UsageError

from pura_manager.errors import RuleError
from pura_manager.selection.rules import (
    AlbumRule,
    ArtistRule,
    PathRule,
    QueryRule,
    Rule,
    rule_from_specifiers,
)


@dataclass(frozen=True, slots=True)
class Given:
    artist: str | None = None
    album: str | None = None
    path: Path | None = None
    query: str | None = None
    exclude: bool = False


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (Given(artist="Steve Reich"), ArtistRule(artist="Steve Reich")),
        (Given(album="Drumming"), AlbumRule(album="Drumming")),
        (
            Given(artist="Steve Reich", album="Drumming", exclude=True),
            AlbumRule(album="Drumming", artist="Steve Reich", exclude=True),
        ),
        (Given(path=Path("/music/a/../b")), PathRule(path=Path("/music/b"))),
        (Given(query="genres:Jungle"), QueryRule(query="genres:Jungle")),
    ],
)
def test_builds_one_rule(given: Given, expected: Rule) -> None:
    rule = rule_from_specifiers(
        artist=given.artist,
        album=given.album,
        path=given.path,
        query=given.query,
        exclude=given.exclude,
    )
    assert rule == expected


@pytest.mark.parametrize(
    ("artist", "path", "query", "error"),
    [
        (None, None, None, UsageError),
        ("A", Path("/x"), None, UsageError),
        (None, Path("/x"), "album:a", UsageError),
        (None, None, "album::", RuleError),
    ],
)
def test_rejects(
    artist: str | None,
    path: Path | None,
    query: str | None,
    error: type[Exception],
) -> None:
    with pytest.raises(error):
        _ = rule_from_specifiers(
            artist=artist, album=None, path=path, query=query, exclude=False
        )


def test_describe_quotes_for_a_shell() -> None:
    rule = AlbumRule(album="Music for 18", artist="Steve Reich", exclude=True)
    assert rule.describe() == "--exclude --artist 'Steve Reich' --album 'Music for 18'"
