import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import beets
from beets import plugins
from beets.library import Item

from pura_manager.adapters.beets_library import ClosableLibrary

if TYPE_CHECKING:
    from collections.abc import Sequence

FIXTURES = Path(__file__).parent / "fixtures/audio"
FIXTURE_FILES = {
    "MP3": "mp3.mp3",
    "WAVE": "wave.wav",
    "FLAC": "flac.flac",
    "AAC": "aac.m4a",
    "ALAC": "alac.m4a",
}
READ_ONLY_FILE = 0o444
READ_ONLY_DIRECTORY = 0o555
WRITABLE_DIRECTORY = 0o755


@dataclass(frozen=True, slots=True)
class TrackSpec:
    title: str
    track: int
    disc: int = 1
    artist: str | None = None
    format: str = "FLAC"
    extension: str = "flac"


@dataclass(frozen=True, slots=True)
class AlbumSpec:
    albumartist: str
    album: str
    folder: str
    tracks: Sequence[TrackSpec]
    year: int = 2000
    genres: Sequence[str] = ()


@dataclass(frozen=True, slots=True)
class BeetsDatabase:
    """A beets library database in a temporary directory, made read-only."""

    root: Path
    database: Path
    music: Path

    def lock_down(self) -> None:
        self.database.chmod(READ_ONLY_FILE)
        self.root.chmod(READ_ONLY_DIRECTORY)

    def unlock(self) -> None:
        self.root.chmod(WRITABLE_DIRECTORY)
        self.database.chmod(0o644)


def configure_beets() -> None:
    beets.config.clear()
    beets.config.read(user=False, defaults=True)
    beets.config.set(
        {
            "plugins": ["types"],
            "pluginpath": [],
            "types": {"missing": "int"},
            "create_backup_before_migrations": False,
        }
    )
    plugins.load_plugins()


def build_library(
    root: Path,
    albums: Sequence[AlbumSpec],
    *,
    write_files: bool = False,
    real_audio: bool = False,
) -> BeetsDatabase:
    """Create ``root/library.db`` holding ``albums`` with music in ``root/Music``.

    ``write_files`` writes each item as a few bytes of text; ``real_audio`` copies
    the audio fixture of the item's format.
    """
    configure_beets()
    root.mkdir(parents=True, exist_ok=True)
    music = root / "Music"
    database = root / "library.db"
    library = ClosableLibrary(database, str(music))
    for spec in albums:
        paths = [track_path(music, spec, track) for track in spec.tracks]
        for path, track in zip(paths, spec.tracks, strict=True):
            if write_files or real_audio:
                path.parent.mkdir(parents=True, exist_ok=True)
            if real_audio:
                _ = shutil.copyfile(FIXTURES / FIXTURE_FILES[track.format], path)
            elif write_files:
                _ = path.write_bytes(f"audio {track.title}".encode())
        items = [
            _item(path, spec, track)
            for path, track in zip(paths, spec.tracks, strict=True)
        ]
        added = library.add_album(items)
        added.genres = list(spec.genres)
        added.store(inherit=True)
        for item in added.items():
            item["missing"] = 1
            item.store()
    library.close()
    return BeetsDatabase(root, database, music)


def track_path(music: Path, spec: AlbumSpec, track: TrackSpec) -> Path:
    return music / spec.folder / f"{track.track:02} {track.title}.{track.extension}"


def _item(path: Path, spec: AlbumSpec, track: TrackSpec) -> Item:
    return Item(
        path=os.fsencode(path),
        title=track.title,
        track=track.track,
        disc=track.disc,
        artist=track.artist or spec.albumartist,
        albumartist=spec.albumartist,
        album=spec.album,
        year=spec.year,
        genres=list(spec.genres),
        format=track.format,
    )
