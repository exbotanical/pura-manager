import tomllib
from dataclasses import dataclass
from functools import cached_property
from importlib.resources import files
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, ClassVar, Literal, Protocol

from music_manager_runtime.errors import (
    AppError,
    ConfigError,
    DependencyError,
    LockHeldError,
)
from music_manager_runtime.lock import Flock
from pydantic import TypeAdapter
from rich.filesize import decimal

from pura_manager.adapters.beets_library import open_library
from pura_manager.card.manifest import LoadedManifest, ManifestStore
from pura_manager.card.scan import CardScanner, CardTree
from pura_manager.errors import CardError
from pura_manager.exfat.names import collision_key
from pura_manager.exfat.upcase import UpcaseTable
from pura_manager.reconcile.checks import fsck_advice
from pura_manager.reconcile.plan import unmanaged_files
from pura_manager.sync.session import free_bytes

if TYPE_CHECKING:
    import os
    from collections.abc import Callable
    from pathlib import Path

    from music_manager_runtime.dependencies import DependencyReport

    from pura_manager.card.identity import MountedCard
    from pura_manager.config.model import Settings
    from pura_manager.dirs import PuraManagerDirs
    from pura_manager.tools import Tool

TESTED_RESOURCE = "tested.toml"
# Why the card cannot be located: no such card, or lsblk is unusable.
CARD_PROBLEMS = (CardError, DependencyError)
type CardProblem = CardError | DependencyError
_TESTED = TypeAdapter[dict[str, str]](dict[str, str])

type Status = Literal["ok", "warn", "fail", "skipped"]


@dataclass(frozen=True, slots=True)
class ProbeResult:
    status: Status
    detail: str


@dataclass
class DoctorFacts:
    """What the probes inspect; each fact is gathered once, when first needed."""

    loaded: Settings | ConfigError
    dirs: PuraManagerDirs
    dependencies: DependencyReport[Tool]
    version_of: Callable[[str], str]
    locate: Callable[[], MountedCard]
    lstat: Callable[[Path], os.stat_result]

    @property
    def settings(self) -> Settings | None:
        return None if isinstance(self.loaded, ConfigError) else self.loaded

    @cached_property
    def card(self) -> MountedCard | CardProblem:
        try:
            return self.locate()
        except CARD_PROBLEMS as error:
            return error

    @cached_property
    def table(self) -> UpcaseTable:
        return UpcaseTable.load()

    @cached_property
    def tree(self) -> CardTree:
        card = self.card
        if isinstance(card, CARD_PROBLEMS):
            raise card
        return CardScanner(self.table, self.lstat).scan(card.mount)

    @cached_property
    def manifest(self) -> LoadedManifest:
        card = self.card
        if isinstance(card, CARD_PROBLEMS):
            raise card
        return ManifestStore(card.mount, card.uuid).load()


class Probe(Protocol):
    name: ClassVar[str]

    def run(self, facts: DoctorFacts) -> ProbeResult: ...


SKIPPED_CONFIG = ProbeResult("skipped", "the config is not valid")


class ConfigProbe:
    name: ClassVar[str] = "config"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        if isinstance(facts.loaded, ConfigError):
            return ProbeResult("fail", "; ".join(str(facts.loaded).splitlines()))
        return ProbeResult("ok", "valid")


class ToolsProbe:
    name: ClassVar[str] = "tools"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        report = facts.dependencies
        detail = "; ".join(status.describe() for status in report.statuses)
        return ProbeResult("fail" if report.failures else "ok", detail)


class VersionsProbe:
    name: ClassVar[str] = "versions"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        text = files("pura_manager.doctor").joinpath(TESTED_RESOURCE).read_text()
        tested = _TESTED.validate_python(tomllib.loads(text))
        found = {name: facts.version_of(name) for name in tested}
        if differ := [
            f"{n} {found[n]} (tested {v})" for n, v in tested.items() if found[n] != v
        ]:
            return ProbeResult("warn", ", ".join(differ))
        return ProbeResult("ok", ", ".join(f"{n} {v}" for n, v in found.items()))


class LibraryProbe:
    name: ClassVar[str] = "library"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        settings = facts.settings
        if settings is None:
            return SKIPPED_CONFIG
        try:
            with open_library(settings.library) as reader:
                counts = reader.counts()
        except LockHeldError as error:
            return ProbeResult("warn", str(error))
        except AppError as error:
            return ProbeResult("fail", str(error))
        totals = f"{counts.albums} albums, {counts.items} items"
        return ProbeResult("ok", f"{settings.library.database}: {totals}")


class LockProbe:
    name: ClassVar[str] = "locks"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        settings = facts.settings
        if settings is None:
            return SKIPPED_CONFIG
        locks = (
            Flock(facts.dirs.card_lock(settings.card.uuid), shared=False),
            Flock(settings.library.manager_lock, shared=True),
        )
        held: list[str] = []
        for lock in locks:
            try:
                with lock:
                    pass
            except LockHeldError:
                held.append(str(lock.path))
        if held:
            return ProbeResult("warn", f"held: {', '.join(held)}")
        return ProbeResult("ok", "free")


class CardProbe:
    name: ClassVar[str] = "card"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        if facts.settings is None:
            return SKIPPED_CONFIG
        card = facts.card
        if isinstance(card, CARD_PROBLEMS):
            return ProbeResult("warn", str(card))
        return ProbeResult("ok", f"exFAT UUID {card.uuid}: {card.describe()}")


class FreeSpaceProbe:
    name: ClassVar[str] = "free space"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        ready = _ready(facts)
        if isinstance(ready, ProbeResult):
            return ready
        return ProbeResult("ok", f"{decimal(free_bytes(ready.card.mount))} free")


class ManifestProbe:
    name: ClassVar[str] = "manifest"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        if isinstance(skipped := _ready(facts), ProbeResult):
            return skipped
        try:
            loaded = facts.manifest
        except AppError as error:
            return ProbeResult("fail", str(error))
        manifest = loaded.manifest
        detail = (
            f"schema 1, card {manifest.card_uuid}, generation {manifest.generation},"
            f" {len(manifest.files)} files"
        )
        if loaded.pending:
            return ProbeResult(
                "warn", f"{detail}; {len(loaded.pending)} pending; run sync"
            )
        return ProbeResult("ok", detail)


class PartialsProbe:
    name: ClassVar[str] = "partials"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        if isinstance(skipped := _ready(facts), ProbeResult):
            return skipped
        if partials := facts.tree.partials():
            return ProbeResult(
                "warn", f"{len(partials)} left; the next sync removes them"
            )
        return ProbeResult("ok", "none")


class DriftProbe:
    name: ClassVar[str] = "drift"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        ready = _ready(facts)
        if isinstance(ready, ProbeResult):
            return ready
        try:
            managed = facts.manifest.manifest.files
        except AppError as error:
            return ProbeResult("fail", str(error))
        tree = facts.tree
        drifted = [
            path
            for path, entry in managed.items()
            if _card_size(tree, PurePosixPath(path), facts.table) != entry.card_size
        ]
        unmanaged = len(unmanaged_files(tree, managed, ready.settings.card.protect))
        detail = (
            f"{len(drifted)} managed files missing or resized, {unmanaged} unmanaged"
        )
        return ProbeResult("warn" if drifted else "ok", detail)


class UnresolvableProbe:
    name: ClassVar[str] = "unresolvable"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        ready = _ready(facts)
        if isinstance(ready, ProbeResult):
            return ready
        if names := facts.tree.unresolvable:
            listed = ", ".join(map(str, names))
            return ProbeResult("warn", f"{listed}; {fsck_advice(ready.card.partition)}")
        return ProbeResult("ok", "none")


class FileCountProbe:
    name: ClassVar[str] = "file count"

    def run(self, facts: DoctorFacts) -> ProbeResult:
        ready = _ready(facts)
        if isinstance(ready, ProbeResult):
            return ready
        try:
            count = len(facts.manifest.manifest.files)
        except AppError as error:
            return ProbeResult("fail", str(error))
        limit = ready.settings.card.managed_file_warning
        if count > limit:
            return ProbeResult("warn", f"{count} managed files exceed {limit}")
        return ProbeResult("ok", f"{count} managed files")


PROBES: tuple[type[Probe], ...] = (
    ConfigProbe,
    ToolsProbe,
    VersionsProbe,
    LibraryProbe,
    LockProbe,
    CardProbe,
    FreeSpaceProbe,
    ManifestProbe,
    PartialsProbe,
    DriftProbe,
    UnresolvableProbe,
    FileCountProbe,
)


@dataclass(frozen=True, slots=True)
class Ready:
    settings: Settings
    card: MountedCard


def _ready(facts: DoctorFacts) -> Ready | ProbeResult:
    """Return the settings and the card, or the result of a probe that needs them."""
    settings = facts.settings
    if settings is None:
        return SKIPPED_CONFIG
    card = facts.card
    if isinstance(card, CARD_PROBLEMS):
        return ProbeResult("skipped", f"the card is not located: {card}")
    return Ready(settings, card)


def _card_size(tree: CardTree, path: PurePosixPath, table: UpcaseTable) -> int | None:
    return tree.file_size(path, collision_key(path.name, table))
