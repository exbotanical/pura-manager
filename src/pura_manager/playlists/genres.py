from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pura_manager.exfat.names import collision_key, map_component
from pura_manager.playlists.model import PLAYLIST_SUFFIX
from pura_manager.reconcile.paths import card_components

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import PurePosixPath

    from pura_manager.config.model import Settings
    from pura_manager.devices.device import Device
    from pura_manager.exfat.upcase import UpcaseTable
    from pura_manager.library.records import AlbumRecord, ItemRecord

# FULLWIDTH FULL STOP, which the beets config also puts in place of a trailing
# dot, because exFAT drops a trailing dot from a name.
TRAILING_DOT_REPLACEMENT = "\uff0e"


@dataclass(frozen=True, slots=True)
class CardAlbum:
    """An album and those of its items that the card holds."""

    album: AlbumRecord
    items: tuple[ItemRecord, ...]


@dataclass(frozen=True, slots=True)
class RenderedPlaylist:
    name: str
    card_path: PurePosixPath
    data: bytes


@dataclass(frozen=True, slots=True)
class GenrePlaylists:
    playlists: list[RenderedPlaylist]
    # Groups of playlist names that the card cannot hold side by side.
    collisions: list[tuple[str, ...]]


def playlist_path(settings: Settings, name: str) -> PurePosixPath:
    return card_components(settings, settings.card.playlist_dir, name + PLAYLIST_SUFFIX)


def genre_playlist_name(genre: str, settings: Settings) -> str:
    name = settings.playlists.genre_name.format(genre=genre)
    name = map_component(name, settings.names.replace).rstrip(" ")
    if name.endswith("."):
        name = name[:-1] + TRAILING_DOT_REPLACEMENT
    return name


def build_genre_playlists(
    albums: Sequence[CardAlbum],
    card_path_of: Callable[[ItemRecord], PurePosixPath | None],
    settings: Settings,
    table: UpcaseTable,
    device: Device,
) -> GenrePlaylists:
    """Return one playlist per genre that enough card albums have."""
    by_genre: defaultdict[str, list[CardAlbum]] = defaultdict(list)
    for card_album in sorted(albums, key=_album_order):
        for genre in dict.fromkeys(card_album.album.genres):
            by_genre[genre].append(card_album)
    playlists = [
        _render(genre, members, card_path_of, settings, device)
        for genre, members in sorted(by_genre.items())
        if len(members) >= settings.playlists.genre_min_albums
    ]
    return GenrePlaylists(playlists, _collisions(playlists, table))


def _render(
    genre: str,
    members: Sequence[CardAlbum],
    card_path_of: Callable[[ItemRecord], PurePosixPath | None],
    settings: Settings,
    device: Device,
) -> RenderedPlaylist:
    tracks = [
        path
        for member in members
        for item in sorted(member.items, key=lambda item: (item.disc, item.track))
        if (path := card_path_of(item)) is not None
    ]
    name = genre_playlist_name(genre, settings)
    path = playlist_path(settings, name)
    return RenderedPlaylist(name, path, device.render_playlist(tracks))


def _collisions(
    playlists: Sequence[RenderedPlaylist], table: UpcaseTable
) -> list[tuple[str, ...]]:
    by_key: Mapping[tuple[int, ...], list[str]] = defaultdict(list)
    for playlist in playlists:
        by_key[collision_key(playlist.card_path.name, table)].append(playlist.name)
    return [tuple(names) for names in by_key.values() if len(names) > 1]


def _album_order(card_album: CardAlbum) -> tuple[str, str, int]:
    album = card_album.album
    return (album.albumartist.casefold(), album.album.casefold(), album.id)
