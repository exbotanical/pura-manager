import pytest

from pura_manager.playlists.model import TrackEntry
from pura_manager.playlists.resolve import PlaylistResolver
from tests.fakes import MUSIC, FakeAlbum, FakeLibraryReader

READER = FakeLibraryReader(
    [
        FakeAlbum(
            1, "Steve Reich", "Drumming", MUSIC / "a", ("Part I", "Part II")
        ).record(),
        FakeAlbum(2, "Steve Reich", "Live", MUSIC / "b", ("Part I",)).record(),
    ]
)


@pytest.mark.parametrize(
    ("entry", "count", "resolved"),
    [
        (TrackEntry(artist="Steve Reich", title="Part III"), 0, False),
        (TrackEntry(artist="Steve Reich", title="Part II"), 1, True),
        (TrackEntry(artist="steve reich", title="part ii"), 0, False),
        (TrackEntry(artist="Steve Reich", title="Part I"), 2, False),
        (TrackEntry(artist="Steve Reich", title="Part I", album="Live"), 1, True),
        (TrackEntry(query='title:"Part II"'), 1, True),
    ],
)
def test_resolve(entry: TrackEntry, count: int, *, resolved: bool) -> None:
    resolution = PlaylistResolver(READER).resolve(entry)
    assert (len(resolution.items), resolution.item is not None) == (count, resolved)
