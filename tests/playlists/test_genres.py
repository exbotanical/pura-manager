from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import pytest

from pura_manager.devices.shanling_m0_pura import ShanlingM0Pura
from pura_manager.exfat.upcase import UpcaseTable
from pura_manager.playlists.genres import CardAlbum, build_genre_playlists
from tests.fakes import MUSIC, FakeAlbum, make_settings

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pura_manager.library.records import ItemRecord

TABLE = UpcaseTable.load()


def _card(fake: FakeAlbum) -> CardAlbum:
    record = fake.record()
    return CardAlbum(record, record.items)


def _path(item: ItemRecord) -> PurePosixPath:
    return PurePosixPath("Music", item.path.relative_to(MUSIC))


def _build(
    tmp_path: Path, albums: Sequence[CardAlbum], *extra: str
) -> dict[str, list[str]]:
    settings = make_settings(tmp_path, *extra)
    built = build_genre_playlists(albums, _path, settings, TABLE, ShanlingM0Pura())
    return {
        str(playlist.card_path): playlist.data.decode().splitlines()
        for playlist in built.playlists
    }


def test_min_albums_drops_a_small_genre(tmp_path: Path) -> None:
    albums = [
        _card(FakeAlbum(1, "B", "One", MUSIC / "B/One", genres=("Jungle", "Ambient"))),
        _card(FakeAlbum(2, "A", "Two", MUSIC / "A/Two", genres=("Jungle",))),
    ]
    built = _build(tmp_path, albums, "[playlists]", "genre_min_albums = 2")
    assert built == {
        "_explaylist_data/Genre - Jungle.m3u": [
            "A:\\Music\\A\\Two\\01 One.flac",
            "A:\\Music\\B\\One\\01 One.flac",
        ]
    }


def test_album_then_disc_and_track_order(tmp_path: Path) -> None:
    record = FakeAlbum(1, "a", "x", MUSIC / "a/x", ("t1", "t2"), genres=("G",)).record()
    first, second = record.items
    items = (replace(first, disc=2, track=1), replace(second, disc=1, track=2))
    other = _card(FakeAlbum(2, "B", "y", MUSIC / "B/y", genres=("G",)))
    built = _build(tmp_path, [other, CardAlbum(record, items)])
    assert built["_explaylist_data/Genre - G.m3u"] == [
        "A:\\Music\\a\\x\\02 t2.flac",
        "A:\\Music\\a\\x\\01 t1.flac",
        "A:\\Music\\B\\y\\01 One.flac",
    ]


@pytest.mark.parametrize(
    ("genres", "expected"),
    [
        (
            ("Drone", "Process Music"),
            ["Genre - Drone.m3u", "Genre - Process Music.m3u"],
        ),
        (("Hip-Hop/Rap",), ["Genre - Hip-Hop\uff0fRap.m3u"]),
        (("Trailing.",), ["Genre - Trailing\uff0e.m3u"]),
    ],
)
def test_names(tmp_path: Path, genres: tuple[str, ...], expected: list[str]) -> None:
    albums = [_card(FakeAlbum(1, "A", "One", MUSIC / "A/One", genres=genres))]
    assert [Path(path).name for path in _build(tmp_path, albums)] == expected


def test_case_distinct_genres_collide(tmp_path: Path) -> None:
    albums = [
        _card(FakeAlbum(1, "A", "One", MUSIC / "A/One", genres=("Jungle",))),
        _card(FakeAlbum(2, "B", "Two", MUSIC / "B/Two", genres=("jungle",))),
    ]
    settings = make_settings(tmp_path)
    built = build_genre_playlists(albums, _path, settings, TABLE, ShanlingM0Pura())
    assert built.collisions == [("Genre - Jungle", "Genre - jungle")]
