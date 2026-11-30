from typing import TYPE_CHECKING

import pytest

from pura_manager.runtime.errors import RulesError
from pura_manager.selection.rules import AlbumRule, ArtistRule, QueryRule
from pura_manager.selection.store import RuleStore

if TYPE_CHECKING:
    from pathlib import Path

HAND_WRITTEN = """# my rules
schema = 1

[[rule]]
kind = "artist"  # the composer
artist = "Steve Reich"
"""


def test_roundtrip_keeps_comments(tmp_path: Path) -> None:
    path = tmp_path / "rules.toml"
    _ = path.write_text(HAND_WRITTEN)
    store = RuleStore(path)
    store.add(QueryRule(query="genres:Jungle", exclude=True))
    added = path.read_text()
    removed = store.remove(QueryRule(query="genres:Jungle", exclude=True))
    assert (
        added.startswith(HAND_WRITTEN),
        store.load().rule,
        removed,
        path.read_text().startswith(HAND_WRITTEN),
    ) == (True, (ArtistRule(artist="Steve Reich"),), 1, True)


def test_first_add_creates_the_file(tmp_path: Path) -> None:
    store = RuleStore(tmp_path / "data/rules.toml")
    rule = AlbumRule(album="Drumming", artist="Steve Reich")
    store.add(rule)
    assert (store.load().rule, store.remove(ArtistRule(artist="x"))) == ((rule,), 0)


def test_missing_file_is_empty(tmp_path: Path) -> None:
    store = RuleStore(tmp_path / "absent.toml")
    assert (store.load().rule, store.remove(ArtistRule(artist="x"))) == ((), 0)


@pytest.mark.parametrize(
    "text",
    [
        "schema = 2\n",
        "rule = []\n",
        'schema = 1\n[[rule]]\nkind = "genre"\ngenre = "x"\n',
        "schema = 1\nrule = 3\n",
        "schema = [\n",
    ],
)
def test_invalid_file_raises(tmp_path: Path, text: str) -> None:
    path = tmp_path / "rules.toml"
    _ = path.write_text(text)
    with pytest.raises(RulesError):
        _ = RuleStore(path).load()
