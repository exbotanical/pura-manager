from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from music_manager_runtime.fs import FileStamp

from pura_manager.playlists.genres import (
    CardAlbum,
    build_genre_playlists,
    playlist_path,
)
from pura_manager.playlists.model import PLAYLIST_SUFFIX
from pura_manager.reconcile.findings import Finding
from pura_manager.reconcile.paths import card_path

if TYPE_CHECKING:
    from collections.abc import Sequence

    from pura_manager.config.model import Settings
    from pura_manager.devices.device import Device
    from pura_manager.exfat.upcase import UpcaseTable
    from pura_manager.library.reader import LibraryReader
    from pura_manager.library.records import AlbumRecord, ItemRecord
    from pura_manager.playlists.loader import LoadedPlaylist
    from pura_manager.playlists.resolve import PlaylistResolver, Resolution
    from pura_manager.transform.art import ArtPolicy

COVER_NAMES = ("cover.jpg", "cover.jpeg", "cover.png")
CONVERTED_COVER = "cover.jpg"


@dataclass(frozen=True, slots=True)
class PlannedAudio:
    item: ItemRecord
    source: Path
    stamp: FileStamp
    genre: str | None


@dataclass(frozen=True, slots=True)
class PlannedArt:
    album: AlbumRecord
    source: Path
    stamp: FileStamp


@dataclass(frozen=True, slots=True)
class PlannedPlaylist:
    name: str
    data: bytes


type PlannedFile = PlannedAudio | PlannedArt | PlannedPlaylist


@dataclass
class WantedSet:
    """The files the card should hold, and what prevents planning the rest."""

    files: dict[PurePosixPath, PlannedFile] = field(
        default_factory=dict[PurePosixPath, PlannedFile]
    )
    findings: list[Finding] = field(default_factory=list[Finding])
    unresolved: list[Finding] = field(default_factory=list[Finding])
    albums: list[CardAlbum] = field(default_factory=list[CardAlbum])

    def add(self, path: PurePosixPath, planned: PlannedFile) -> None:
        if path in self.files:
            detail = "two library files map to this card path"
            self.findings.append(Finding("collision", str(path), detail))
            return
        self.files[path] = planned


@dataclass(frozen=True, slots=True)
class WantedInputs:
    selected: Sequence[AlbumRecord]
    playlists: Sequence[LoadedPlaylist]
    reader: LibraryReader
    resolver: PlaylistResolver


class WantedBuilder:
    """Computes the wanted card files from the selection and the playlists."""

    def __init__(
        self,
        settings: Settings,
        policy: ArtPolicy,
        table: UpcaseTable,
        device: Device,
    ) -> None:
        self._settings: Settings = settings
        self._policy: ArtPolicy = policy
        self._table: UpcaseTable = table
        self._device: Device = device

    def build(self, inputs: WantedInputs) -> WantedSet:
        wanted = WantedSet()
        playlists = self._resolve_playlists(inputs, wanted)
        wanted.albums = self._card_albums(inputs, playlists, wanted)
        for card_album in wanted.albums:
            self._add_album(card_album, wanted)
        for name, items in playlists:
            self._add_playlist(name, items, wanted)
        genres = build_genre_playlists(
            wanted.albums, self._card_path_of, self._settings, self._table, self._device
        )
        for playlist in genres.playlists:
            wanted.add(
                playlist.card_path, PlannedPlaylist(playlist.name, playlist.data)
            )
        return wanted

    def _resolve_playlists(
        self, inputs: WantedInputs, wanted: WantedSet
    ) -> list[tuple[str, list[ItemRecord]]]:
        resolved: list[tuple[str, list[ItemRecord]]] = []
        for loaded in inputs.playlists:
            if loaded.playlist is None:
                detail = f"invalid: {loaded.error}"
                wanted.unresolved.append(Finding("playlist", str(loaded.path), detail))
                continue
            items: list[ItemRecord] = []
            for number, resolution in enumerate(
                inputs.resolver.resolve_playlist(loaded.playlist), start=1
            ):
                if resolution.item is None:
                    wanted.unresolved.append(_unresolved(loaded, number, resolution))
                else:
                    items.append(resolution.item)
            resolved.append((loaded.playlist.name, items))
        return resolved

    def _card_albums(
        self,
        inputs: WantedInputs,
        playlists: Sequence[tuple[str, list[ItemRecord]]],
        wanted: WantedSet,
    ) -> list[CardAlbum]:
        albums: dict[int, AlbumRecord] = {album.id: album for album in inputs.selected}
        items: dict[int, dict[int, ItemRecord]] = {
            album.id: {item.id: item for item in album.items}
            for album in inputs.selected
        }
        singletons: dict[int, ItemRecord] = {}
        for _, tracks in playlists:
            for track in tracks:
                if track.album_id is None:
                    singletons[track.id] = track
                    continue
                if track.album_id not in albums:
                    album = inputs.reader.album(track.album_id)
                    if album is None:
                        wanted.findings.append(
                            Finding(
                                "library", str(track.path), "the item's album is gone"
                            )
                        )
                        continue
                    albums[album.id] = album
                    items[album.id] = {}
                items[track.album_id][track.id] = track
        for item in singletons.values():
            self._add_audio(item, wanted)
        return [CardAlbum(albums[key], tuple(items[key].values())) for key in albums]

    def _add_album(self, card_album: CardAlbum, wanted: WantedSet) -> None:
        for item in card_album.items:
            self._add_audio(item, wanted)
        first = card_album.items[0] if card_album.items else None
        if first is None:
            return
        art = self._art_source(card_album.album, first)
        folder = card_path(first.path, self._settings)
        if art is None or folder is None:
            return
        stamp = _stamp(art, wanted)
        if stamp is None:
            return
        name = self._cover_name(art)
        wanted.add(folder.parent / name, PlannedArt(card_album.album, art, stamp))

    def _add_audio(self, item: ItemRecord, wanted: WantedSet) -> None:
        path = card_path(item.path, self._settings)
        if path is None:
            detail = f"outside the library directory {self._settings.library.directory}"
            wanted.findings.append(Finding("path", str(item.path), detail))
            return
        stamp = _stamp(item.path, wanted)
        if stamp is None:
            return
        genre = self._device.card_genre(item.genres)
        wanted.add(path, PlannedAudio(item, item.path, stamp, genre))

    def _add_playlist(
        self, name: str, items: Sequence[ItemRecord], wanted: WantedSet
    ) -> None:
        paths = [path for item in items if (path := self._card_path_of(item))]
        card = playlist_path(self._settings, name)
        # A playlist is shown under the name of its file.
        shown = card.name.removesuffix(PLAYLIST_SUFFIX)
        wanted.add(card, PlannedPlaylist(shown, self._device.render_playlist(paths)))

    def _art_source(self, album: AlbumRecord, first: ItemRecord) -> Path | None:
        if album.artpath is not None and album.artpath.is_file():
            return album.artpath
        candidates = (first.path.parent / name for name in COVER_NAMES)
        return next((path for path in candidates if path.is_file()), None)

    def _cover_name(self, art: Path) -> str:
        if self._policy.needs_conversion(art.read_bytes()):
            return CONVERTED_COVER
        return f"cover{art.suffix.lower()}"

    def _card_path_of(self, item: ItemRecord) -> PurePosixPath | None:
        return card_path(item.path, self._settings)


def _unresolved(loaded: LoadedPlaylist, number: int, resolution: Resolution) -> Finding:
    entry = resolution.entry.describe()
    detail = f"track {number} ({entry}) matches {len(resolution.items)} items"
    return Finding("playlist", str(loaded.path), detail)


def _stamp(path: Path, wanted: WantedSet) -> FileStamp | None:
    try:
        return FileStamp.of(path)
    except FileNotFoundError:
        wanted.findings.append(Finding("source", str(path), "the file is missing"))
        return None
