from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.fs import FileStamp, sha256_file

from pura_manager.card.manifest import AudioEntry, PlaylistEntry
from pura_manager.digests import sha256_bytes
from pura_manager.playlists.loader import LoadedPlaylist
from pura_manager.playlists.model import PlaylistFile, TrackEntry
from pura_manager.reconcile.wanted import PlannedPlaylist
from pura_manager.transform.version import transform_version
from tests.fakes import FakeAlbum
from tests.reconcile.scenario import Scenario

if TYPE_CHECKING:
    from pura_manager.card.manifest import FileEntry
    from pura_manager.library.records import AlbumRecord

TRACK = "Music/A/One/01 One.flac"
CARD_BYTES = b"card copy"


def _setup(tmp_path: Path) -> tuple[Scenario, AlbumRecord, AudioEntry]:
    scenario = Scenario.create(tmp_path)
    record = scenario.album(
        FakeAlbum(1, "A", "One", scenario.music / "A/One", genres=("Jungle",))
    )
    source = record.items[0].path
    stamp = FileStamp.of(source)
    card_file = scenario.card / TRACK
    card_file.parent.mkdir(parents=True)
    _ = card_file.write_bytes(CARD_BYTES)
    entry = AudioEntry(
        source=str(source),
        source_size=stamp.size,
        source_mtime_ns=stamp.mtime_ns,
        source_sha256=sha256_file(source).hex(),
        genre="Jungle",
        transform_version=transform_version(scenario.settings.transform),
        card_size=len(CARD_BYTES),
        card_sha256=sha256_bytes(CARD_BYTES),
    )
    return scenario, record, entry


def _playlist_entry(scenario: Scenario, record: AlbumRecord) -> tuple[str, FileEntry]:
    path = PurePosixPath("_explaylist_data/Genre - Jungle.m3u")
    planned = scenario.wanted([record]).files[path]
    assert isinstance(planned, PlannedPlaylist)
    card_file = scenario.card / path
    card_file.parent.mkdir(exist_ok=True)
    _ = card_file.write_bytes(planned.data)
    entry = PlaylistEntry(
        playlist=planned.name,
        card_size=len(planned.data),
        card_sha256=sha256_bytes(planned.data),
    )
    return str(path), entry


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({}, []),
        ({"transform_version": "0:old"}, ["write (transform)"]),
        ({"source": "/old/path.flac"}, ["write (source)"]),
        ({"source_size": 1, "source_sha256": "other"}, ["write (source)"]),
        ({"source_mtime_ns": 1}, ["restamp"]),
        ({"genre": None}, ["write (genre)"]),
        ({"card_size": 99}, ["write (size drift)"]),
        ({"missing": True}, ["write (missing on card)"]),
        ({"absent": True, "missing": True}, ["write (add)"]),
    ],
    ids=[
        "unchanged",
        "transform",
        "source-path",
        "source-content",
        "restamp",
        "genre",
        "size-drift",
        "missing-on-card",
        "add",
    ],
)
def test_diff_rules(
    tmp_path: Path, change: dict[str, object], expected: list[str]
) -> None:
    scenario, record, entry = _setup(tmp_path)
    if change.pop("missing", False):
        (scenario.card / TRACK).unlink()
    managed: dict[str, FileEntry] = dict([_playlist_entry(scenario, record)])
    if not change.pop("absent", False):
        managed[TRACK] = entry.model_copy(update=change)
    plan = scenario.plan(scenario.wanted([record]), managed)
    observed = [f"write ({write.reason})" for write in plan.writes] + [
        "restamp" for _ in plan.restamps
    ]
    assert (observed, plan.deletes, plan.playlist_writes, plan.blocking) == (
        expected,
        [],
        [],
        [],
    )


def test_restamp_records_the_new_stamp(tmp_path: Path) -> None:
    scenario, record, entry = _setup(tmp_path)
    managed: dict[str, FileEntry] = {
        TRACK: entry.model_copy(update={"source_mtime_ns": 1})
    }
    plan = scenario.plan(scenario.wanted([record]), managed)
    assert [restamp.entry for restamp in plan.restamps] == [entry]


def test_unchanged_playlist_not_rewritten(tmp_path: Path) -> None:
    scenario, record, entry = _setup(tmp_path)
    path, playlist = _playlist_entry(scenario, record)
    plan = scenario.plan(scenario.wanted([record]), {TRACK: entry, path: playlist})
    changed = playlist.model_copy(update={"card_sha256": "other"})
    rewritten = scenario.plan(scenario.wanted([record]), {TRACK: entry, path: changed})
    assert (
        plan.playlist_writes,
        [str(write.path) for write in rewritten.playlist_writes],
        [write.reason for write in rewritten.playlist_writes],
    ) == ([], [path], ["content"])


def test_departed_genre_deleted(tmp_path: Path) -> None:
    scenario, record, entry = _setup(tmp_path)
    old = PlaylistEntry(playlist="Genre - Old", card_size=4, card_sha256="x")
    managed: dict[str, FileEntry] = {
        TRACK: entry,
        "_explaylist_data/Genre - Old.m3u": old,
        "Music/Gone/01.flac": entry,
    }
    plan = scenario.plan(scenario.wanted([record]), managed)
    assert (
        [str(delete.path) for delete in plan.deletes],
        plan.bytes_freed,
        plan.describe()[:2],
    ) == (
        ["Music/Gone/01.flac", "_explaylist_data/Genre - Old.m3u"],
        len(CARD_BYTES) + 4,
        ["delete Music/Gone/01.flac", "delete _explaylist_data/Genre - Old.m3u"],
    )


def test_playlist_only_track_folder(tmp_path: Path) -> None:
    scenario = Scenario.create(tmp_path)
    other = scenario.album(
        FakeAlbum(2, "B", "Two", scenario.music / "B/Two", ("x", "y"))
    )
    playlist = LoadedPlaylist(
        Path("/p/mix.toml"),
        PlaylistFile(name="Mix", track=(TrackEntry(artist="B", title="y"),)),
        None,
    )
    plan = scenario.plan(scenario.wanted([], [playlist], library=[other]), {})
    assert (
        [str(write.path) for write in plan.writes],
        [str(write.path) for write in plan.playlist_writes],
    ) == (["Music/B/Two/02 y.flac"], ["_explaylist_data/Mix.m3u"])


def test_unmanaged_excludes_protected_and_state(tmp_path: Path) -> None:
    scenario, record, entry = _setup(tmp_path)
    for name in (
        "System Volume Information/x",
        ".Trash-1000/y",
        ".pura-manager/z",
        "loose.txt",
    ):
        path = scenario.card / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_bytes(b"1")
    plan = scenario.plan(scenario.wanted([record]), {TRACK: entry})
    assert [str(path) for path in plan.unmanaged] == ["loose.txt"]
