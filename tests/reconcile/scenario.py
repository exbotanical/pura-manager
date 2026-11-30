from dataclasses import dataclass
from typing import TYPE_CHECKING

from music_manager_runtime.fs import sha256_file

from pura_manager.card.scan import CardScanner
from pura_manager.devices.registry import device_for
from pura_manager.exfat.upcase import UpcaseTable
from pura_manager.playlists.resolve import PlaylistResolver
from pura_manager.reconcile.plan import PlanInputs, SyncPlan, build_plan
from pura_manager.reconcile.wanted import WantedBuilder, WantedInputs, WantedSet
from pura_manager.transform.art import ArtPolicy
from pura_manager.transform.version import transform_version
from tests.fakes import FakeAlbum, FakeLibraryReader, make_settings

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from pura_manager.card.manifest import FileEntry
    from pura_manager.config.model import Settings
    from pura_manager.devices.device import Device
    from pura_manager.library.records import AlbumRecord
    from pura_manager.playlists.loader import LoadedPlaylist

TABLE = UpcaseTable.load()
DEVICE = "/dev/sda1"
PLENTY = 10**12


@dataclass(frozen=True, slots=True)
class Scenario:
    """A library directory with real source files, a card directory, and settings."""

    music: Path
    card: Path
    settings: Settings

    @classmethod
    def create(cls, root: Path, *extra: str) -> Scenario:
        music = root / "Music"
        card = root / "card"
        music.mkdir(parents=True)
        card.mkdir()
        return cls(music, card, make_settings(root / "config", *extra, music=music))

    @property
    def device(self) -> Device:
        return device_for(self.settings.device.model)

    def album(self, fake: FakeAlbum) -> AlbumRecord:
        record = fake.record()
        for item in record.items:
            item.path.parent.mkdir(parents=True, exist_ok=True)
            _ = item.path.write_bytes(f"audio {item.title}".encode())
        return record

    def wanted(
        self,
        selected: Sequence[AlbumRecord],
        playlists: Sequence[LoadedPlaylist] = (),
        library: Sequence[AlbumRecord] = (),
    ) -> WantedSet:
        reader = FakeLibraryReader([*selected, *library])
        device = self.device
        policy = ArtPolicy(self.settings.transform, device.converted_art_modes)
        builder = WantedBuilder(self.settings, policy, TABLE, device)
        return builder.build(
            WantedInputs(selected, playlists, reader, PlaylistResolver(reader))
        )

    def plan(
        self,
        wanted: WantedSet,
        managed: Mapping[str, FileEntry],
        free_bytes: int = PLENTY,
    ) -> SyncPlan:
        return build_plan(
            PlanInputs(
                wanted=wanted,
                managed=managed,
                tree=CardScanner(TABLE).scan(self.card),
                version=transform_version(self.settings.transform),
                hasher=sha256_file,
                table=TABLE,
                device=DEVICE,
                free_bytes=free_bytes,
                protect=self.settings.card.protect,
                player=self.device,
            )
        )
