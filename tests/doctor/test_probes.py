import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.dependencies import inspect_programs
from music_manager_runtime.errors import ConfigError, DependencyError
from music_manager_runtime.testing import (
    FLOCK_HOLDER,
    RecordedRunner,
    Recording,
    fake_tools,
    hold_lock,
)

from pura_manager.card.identity import MountedCard
from pura_manager.card.manifest import Intent, ManifestStore, Restamped
from pura_manager.dirs import PuraManagerDirs
from pura_manager.doctor.probes import (
    PROBES,
    CardProbe,
    ConfigProbe,
    DoctorFacts,
    DriftProbe,
    FileCountProbe,
    FreeSpaceProbe,
    LibraryProbe,
    LockProbe,
    ManifestProbe,
    PartialsProbe,
    Probe,
    ProbeResult,
    ToolsProbe,
    UnresolvableProbe,
    VersionsProbe,
)
from pura_manager.errors import CardError
from pura_manager.tools import PROGRAMS
from tests.beets_fixture import AlbumSpec, TrackSpec, build_library
from tests.fakes import VERSION_RECORDINGS, make_settings
from tests.manifest_entries import audio

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pura_manager.config.model import Settings

UUID = "9C33-6BBD"
TESTED = {"beets": "2.14.1", "mutagen": "1.48.1", "pillow": "13.0.0"}
UNREADABLE_LSBLK = (
    ("*/lsblk", "--version"),
    Recording(stdout=b"lsblk from util-linux\n"),
)


@dataclass
class World:
    """A temporary card, library, and directories that each case adjusts."""

    root: Path
    settings: Settings | ConfigError
    card_found: bool = True
    lsblk_usable: bool = True
    tools: list[str] = field(default_factory=lambda: ["lsblk", "udisksctl"])
    recordings: tuple[tuple[tuple[str, ...], Recording], ...] = VERSION_RECORDINGS
    versions: dict[str, str] = field(default_factory=lambda: dict(TESTED))
    unresolvable: set[str] = field(default_factory=set[str])

    @property
    def card(self) -> Path:
        return self.root / "card"

    def facts(self) -> DoctorFacts:
        dirs = PuraManagerDirs(
            *(self.root / name for name in ("c", "d", "k", "s", "l"))
        )
        return DoctorFacts(
            loaded=self.settings,
            dirs=dirs,
            dependencies=inspect_programs(
                PROGRAMS,
                RecordedRunner(self.recordings),
                fake_tools(self.root / "bin", self.tools),
            ),
            version_of=self.versions.__getitem__,
            locate=self._locate,
            lstat=self._lstat,
        )

    def store(self) -> ManifestStore:
        store = ManifestStore(self.card, UUID)
        _ = store.load()
        return store

    def _locate(self) -> MountedCard:
        if not self.lsblk_usable:
            raise DependencyError(["lsblk: version 2.36 is outside >=2.37"])
        if not self.card_found:
            message = "no filesystem has UUID 9C33-6BBD"
            raise CardError(message)
        return MountedCard("/dev/sda1", "/dev/sda", self.card, UUID, "usb", "", "")

    def _lstat(self, path: Path) -> os.stat_result:
        if path.name in self.unresolvable:
            raise FileNotFoundError(path)
        return os.lstat(path)


def _world(root: Path, *extra: str) -> World:
    beets = build_library(
        root / "beets",
        [AlbumSpec("A", "One", "A/One", (TrackSpec("t", 1),))],
    )
    settings = make_settings(
        root / "config", *extra, music=beets.music, database=beets.database
    )
    world = World(root, settings)
    world.card.mkdir()
    return world


def _managed_file(world: World) -> None:
    store = world.store()
    _ = (world.card / "a.flac").write_bytes(b"0123456789")
    store.append(Restamped(path="a.flac", entry=audio()), fsync=False)
    store.compact()


def _no_change(_world: World) -> None:
    pass


def _bad_config(world: World) -> None:
    world.settings = ConfigError("card.uuid: Field required")


def _no_card(world: World) -> None:
    world.card_found = False


def _unusable_lsblk(world: World) -> None:
    world.lsblk_usable = False


def _missing_tool(world: World) -> None:
    world.tools.remove("udisksctl")


def _unreadable_lsblk_version(world: World) -> None:
    world.recordings = (UNREADABLE_LSBLK, *VERSION_RECORDINGS)


def _old_beets(world: World) -> None:
    world.versions["beets"] = "2.13.0"


def _missing_database(world: World) -> None:
    (world.root / "beets/library.db").unlink()


def _pending(world: World) -> None:
    world.store().append(
        Intent(path="b.flac", entry=audio(), previous=None), fsync=True
    )


def _corrupt_manifest(world: World) -> None:
    (world.card / ".pura-manager").mkdir(exist_ok=True)
    _ = (world.card / ".pura-manager/manifest.json").write_text("{")


def _partial(world: World) -> None:
    _ = (world.card / "c.flac.pura-manager.partial").write_bytes(b"x")


def _drift(world: World) -> None:
    _managed_file(world)
    _ = (world.card / "a.flac").write_bytes(b"short")


def _unresolvable(world: World) -> None:
    (world.card / "_explaylist_data").mkdir()
    world.unresolvable.add("_explaylist_data")


def _over_limit(world: World) -> None:
    _managed_file(world)
    settings = world.settings
    assert not isinstance(settings, ConfigError)
    card = settings.card.model_copy(update={"managed_file_warning": 0})
    world.settings = settings.model_copy(update={"card": card})


CASES: list[tuple[type[Probe], Callable[[World], None], str]] = [
    (ConfigProbe, _no_change, "ok"),
    (ConfigProbe, _bad_config, "fail"),
    (ToolsProbe, _no_change, "ok"),
    (ToolsProbe, _missing_tool, "fail"),
    (ToolsProbe, _unreadable_lsblk_version, "fail"),
    (VersionsProbe, _no_change, "ok"),
    (VersionsProbe, _old_beets, "warn"),
    (LibraryProbe, _no_change, "ok"),
    (LibraryProbe, _missing_database, "fail"),
    (LibraryProbe, _bad_config, "skipped"),
    (LockProbe, _no_change, "ok"),
    (LockProbe, _bad_config, "skipped"),
    (CardProbe, _no_change, "ok"),
    (CardProbe, _no_card, "warn"),
    (CardProbe, _unusable_lsblk, "warn"),
    (CardProbe, _bad_config, "skipped"),
    (FreeSpaceProbe, _no_change, "ok"),
    (FreeSpaceProbe, _no_card, "skipped"),
    (FreeSpaceProbe, _unusable_lsblk, "skipped"),
    (ManifestProbe, _managed_file, "ok"),
    (ManifestProbe, _pending, "warn"),
    (ManifestProbe, _corrupt_manifest, "fail"),
    (PartialsProbe, _no_change, "ok"),
    (PartialsProbe, _partial, "warn"),
    (DriftProbe, _managed_file, "ok"),
    (DriftProbe, _drift, "warn"),
    (DriftProbe, _corrupt_manifest, "fail"),
    (UnresolvableProbe, _no_change, "ok"),
    (UnresolvableProbe, _unresolvable, "warn"),
    (FileCountProbe, _managed_file, "ok"),
    (FileCountProbe, _over_limit, "warn"),
    (FileCountProbe, _corrupt_manifest, "fail"),
    (FileCountProbe, _no_card, "skipped"),
]


@pytest.mark.parametrize(
    ("probe", "arrange", "status"),
    CASES,
    ids=[f"{probe.name}-{arrange.__name__[1:]}" for probe, arrange, _ in CASES],
)
def test_probe(
    tmp_path: Path, probe: type[Probe], arrange: Callable[[World], None], status: str
) -> None:
    world = _world(tmp_path)
    arrange(world)
    assert probe().run(world.facts()).status == status


def test_tools_names_each_version_with_its_supported_range(tmp_path: Path) -> None:
    detail = ToolsProbe().run(_world(tmp_path).facts()).detail
    assert detail == (
        "lsblk 2.41.2 (supported >=2.37); udisksctl 2.10.1 (supported >=2.1.3)"
    )


def test_unresolvable(tmp_path: Path) -> None:
    world = _world(tmp_path)
    _unresolvable(world)
    detail = UnresolvableProbe().run(world.facts()).detail
    assert detail == (
        "_explaylist_data; run sudo fsck.exfat -y /dev/sda1 on the unmounted card"
    )


def test_lock_held(tmp_path: Path) -> None:
    world = _world(tmp_path)
    settings = world.settings
    assert not isinstance(settings, ConfigError)
    holder = hold_lock(
        FLOCK_HOLDER, settings.library.manager_lock, "exclusive", tmp_path
    )
    try:
        results = (LockProbe().run(world.facts()), LibraryProbe().run(world.facts()))
    finally:
        _ = holder.release()
    assert [result.status for result in results] == ["warn", "warn"]


CARD_PROBES = (
    FreeSpaceProbe,
    ManifestProbe,
    PartialsProbe,
    DriftProbe,
    UnresolvableProbe,
    FileCountProbe,
)


@pytest.mark.parametrize(
    ("arrange", "reason"),
    [
        (_no_card, "no filesystem has UUID 9C33-6BBD"),
        (_unusable_lsblk, "lsblk: version 2.36 is outside >=2.37"),
    ],
    ids=["no-card", "unusable-lsblk"],
)
def test_probes_that_need_the_card_skip_with_the_reason(
    tmp_path: Path, arrange: Callable[[World], None], reason: str
) -> None:
    world = _world(tmp_path)
    arrange(world)
    facts = world.facts()
    results = {probe.name: probe().run(facts) for probe in CARD_PROBES}
    skipped = ProbeResult("skipped", f"the card is not located: {reason}")
    assert results == {probe.name: skipped for probe in CARD_PROBES}


def test_every_probe_has_a_case() -> None:
    assert {probe for probe, _, _ in CASES} == set(PROBES)
