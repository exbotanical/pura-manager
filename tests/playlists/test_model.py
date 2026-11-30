import pytest
from pydantic import ValidationError

from pura_manager.playlists.model import PlaylistFile, TrackEntry


@pytest.mark.parametrize(
    "fields",
    [
        {"artist": "A", "title": "T", "query": "mb_trackid:1"},
        {"album": "Drumming"},
        {"artist": "A"},
        {"artist": "A", "query": "x:y"},
        {"query": "x:y", "album": "Z"},
        {},
    ],
)
def test_invalid_entry(fields: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        _ = TrackEntry.model_validate(fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"artist": "A", "title": "T"},
        {"artist": "A", "title": "T", "album": "B", "note": "n"},
        {"query": "mb_trackid:1"},
    ],
)
def test_valid_entry(fields: dict[str, str]) -> None:
    assert TrackEntry.model_validate(fields).note == fields.get("note")


@pytest.mark.parametrize(
    "data",
    [
        {"name": "Late Night", "track": []},
        {"name": " Late Night", "track": [{"query": "a:b"}]},
        {"name": "a:b", "track": [{"query": "a:b"}]},
        {"name": "", "track": [{"query": "a:b"}]},
    ],
)
def test_invalid_playlist(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _ = PlaylistFile.model_validate(data)
