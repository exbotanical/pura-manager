from typing import TYPE_CHECKING

import pytest

from tests.beets_fixture import AlbumSpec, BeetsDatabase, TrackSpec, build_library

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

ALBUMS = (
    AlbumSpec(
        "Steve Reich",
        "Drumming",
        "music_archive/Steve Reich/Drumming (1971)",
        (TrackSpec("Part I", 1), TrackSpec("Part II", 2)),
        year=1971,
        genres=("American Minimalism", "Process Music"),
    ),
    AlbumSpec(
        "Lucrecia Dalt",
        "Anticlines",
        "Lucrecia Dalt/Anticlines (2018)",
        (TrackSpec("Helio Tanz", 10),),
        year=2018,
        genres=("Experimental",),
    ),
)


@pytest.fixture
def beets_db(tmp_path: Path) -> Iterator[BeetsDatabase]:
    built = build_library(tmp_path / "beets", ALBUMS)
    built.lock_down()
    yield built
    built.unlock()
