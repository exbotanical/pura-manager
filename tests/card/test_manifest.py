import json
from typing import TYPE_CHECKING

import pytest

from pura_manager.card.manifest import Deleted, Intent, ManifestStore, Restamped, Wrote
from pura_manager.runtime.errors import ManifestError
from tests.manifest_entries import audio, playlist

if TYPE_CHECKING:
    from pathlib import Path

UUID = "9C33-6BBD"


def _store(root: Path) -> ManifestStore:
    store = ManifestStore(root, UUID)
    _ = store.load()
    return store


def test_roundtrip(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(Intent(path="Music/a.flac", entry=audio(), previous=None), fsync=True)
    store.append(Wrote(path="Music/a.flac"), fsync=False)
    store.append(
        Restamped(path="_explaylist_data/L.m3u", entry=playlist()), fsync=False
    )
    store.compact()
    store.append(Deleted(path="_explaylist_data/L.m3u"), fsync=False)
    loaded = ManifestStore(tmp_path, UUID).load()
    assert (loaded.manifest.generation, loaded.manifest.files, loaded.pending) == (
        1,
        {"Music/a.flac": audio()},
        [],
    )


def test_pending_intent_keeps_the_previous_entry(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(Restamped(path="Music/a.flac", entry=audio("old")), fsync=False)
    intent = Intent(path="Music/a.flac", entry=audio("new"), previous=audio("old"))
    store.append(intent, fsync=True)
    loaded = ManifestStore(tmp_path, UUID).load()
    assert (loaded.manifest.files, [p.entry for p in loaded.pending]) == (
        {"Music/a.flac": audio("old")},
        [audio("new")],
    )


def test_torn_final_line_ignored_and_trimmed(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(Restamped(path="a", entry=audio()), fsync=False)
    with store.journal_path.open("ab") as journal:
        _ = journal.write(b'{"op": "restamped", "gen')
    reloaded = _store(tmp_path)
    reloaded.append(Restamped(path="b", entry=audio()), fsync=False)
    assert sorted(ManifestStore(tmp_path, UUID).load().manifest.files) == ["a", "b"]


def test_invalid_middle_line_raises(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(Restamped(path="a", entry=audio()), fsync=False)
    with store.journal_path.open("ab") as journal:
        _ = journal.write(b"garbage\n")
    store.append(Restamped(path="b", entry=audio()), fsync=False)
    with pytest.raises(ManifestError):
        _ = ManifestStore(tmp_path, UUID).load()


def test_old_generation_record_ignored(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.compact()
    with store.journal_path.open("ab") as journal:
        record = Restamped(generation=0, seq=5, path="stale", entry=audio())
        _ = journal.write(record.model_dump_json().encode() + b"\n")
    assert ManifestStore(tmp_path, UUID).load().manifest.files == {}


def test_corrupt_manifest_with_a_valid_partial(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append(Restamped(path="a", entry=audio()), fsync=False)
    store.compact()
    _ = store.partial_path.write_bytes(store.manifest_path.read_bytes())
    _ = store.manifest_path.write_bytes(b'{"schema": 1, "gener')
    assert list(ManifestStore(tmp_path, UUID).load().manifest.files) == ["a"]


@pytest.mark.parametrize(
    "manifest",
    [
        {"schema": 2, "generation": 0, "card_uuid": UUID, "files": {}},
        {"schema": 1, "generation": 0, "card_uuid": "1234-ABCD", "files": {}},
        "not json",
    ],
    ids=["schema-2", "uuid-mismatch", "corrupt"],
)
def test_rejected(tmp_path: Path, manifest: object) -> None:
    store = ManifestStore(tmp_path, UUID)
    store.directory.mkdir()
    _ = store.manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ManifestError):
        _ = store.load()


def test_wrote_without_intent_raises(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(ManifestError):
        store.append(Wrote(path="a"), fsync=False)
