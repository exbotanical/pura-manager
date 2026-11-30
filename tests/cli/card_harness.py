import json
import os
from dataclasses import dataclass
from io import StringIO
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from music_manager_runtime.signals import ShutdownController
from music_manager_runtime.testing import RecordedRunner, Recording, fake_tools
from rich.console import Console

from pura_manager.adapters.kernel import syncfs
from pura_manager.card.identity import LSBLK_ARGUMENTS
from pura_manager.card.manifest import Deleted, ManifestStore, Restamped
from pura_manager.cli.context import AppContext
from pura_manager.cli.main import invoker
from pura_manager.config.loader import load_settings
from tests.beets_fixture import AlbumSpec, TrackSpec
from tests.cli.harness import CARD_UUID, Environment, Result, make_environment
from tests.fakes import VERSION_RECORDINGS

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    import pytest

PARTITION = "/dev/sda1"
DEVICE = os.makedev(8, 1)
CARD_ALBUMS = (
    AlbumSpec(
        "Steve Reich",
        "Drumming",
        "music_archive/Steve Reich/Drumming (1971)",
        (TrackSpec("Part I", 1), TrackSpec("Part II", 2)),
        year=1971,
        genres=("American Minimalism", "Process Music"),
    ),
    AlbumSpec(
        "Steve Reich",
        "Music for 18 Musicians",
        "Steve Reich/Music for 18 Musicians (1978)",
        (TrackSpec("Pulses", 1, format="MP3", extension="mp3"),),
        year=1978,
        genres=("American Minimalism",),
    ),
    AlbumSpec(
        "Lucrecia Dalt",
        "Anticlines",
        "Lucrecia Dalt/Anticlines (2018)",
        (TrackSpec("Helio Tanz", 10, format="AAC", extension="m4a"),),
        year=2018,
        genres=("Experimental",),
    ),
)


def lsblk_recording(card: Path) -> tuple[tuple[str, ...], Recording]:
    devices = {
        "blockdevices": [
            {"path": "/dev/sda", "maj:min": "8:0", "tran": "usb", "model": "Reader"},
            {
                "path": PARTITION,
                "pkname": "sda",
                "maj:min": "8:1",
                "fstype": "exfat",
                "uuid": CARD_UUID,
                "mountpoints": [str(card)],
            },
        ]
    }
    return (
        ("*/lsblk", *LSBLK_ARGUMENTS),
        Recording(stdout=json.dumps(devices).encode()),
    )


@dataclass(frozen=True, slots=True)
class CardEnvironment:
    """An ``Environment`` with a card directory that lsblk reports as mounted."""

    env: Environment
    card: Path

    def context(
        self,
        *,
        answer: bool = True,
        sync_filesystem: Callable[[int], None] = syncfs,
        shutdown: ShutdownController | None = None,
    ) -> AppContext:
        return AppContext(
            loaded=load_settings(self.env.config),
            dirs=self.env.dirs,
            runner=self.runner_with(),
            shutdown=shutdown or ShutdownController(lambda _: None),
            quiet=True,
            output=Console(file=StringIO(), soft_wrap=True, width=200),
            notices=Console(file=StringIO(), soft_wrap=True, width=200),
            ask=lambda _console, _question: answer,
            stat_device=lambda _: DEVICE,
            syncfs=sync_filesystem,
        )

    def runner_with(self, *commands: tuple[tuple[str, ...], int]) -> RecordedRunner:
        """Return a runner that answers lsblk and each command with its status."""
        recordings = [(argv, Recording(returncode=code)) for argv, code in commands]
        return RecordedRunner(
            [*VERSION_RECORDINGS, lsblk_recording(self.card), *recordings]
        )

    def run(
        self, command: Callable[[AppContext], object], context: AppContext | None = None
    ) -> Result:
        ctx = context or self.context()
        with ctx:
            code = invoker(ctx).invoke(lambda: command(ctx), ["test"])
        return Result(code, _text(ctx.output), _text(ctx.notices))

    def select(self, capsys: pytest.CaptureFixture[str], *arguments: str) -> None:
        result = self.env.run(capsys, "select", "add", *arguments)
        assert result.code == 0, result.err


def _text(console: Console) -> str:
    stream = console.file
    return stream.getvalue() if isinstance(stream, StringIO) else ""


def make_card_environment(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *extra: str,
    albums: Sequence[AlbumSpec] = CARD_ALBUMS,
) -> CardEnvironment:
    env = make_environment(root, monkeypatch, *extra, albums=albums, real_audio=True)
    card = root / "card"
    card.mkdir()
    monkeypatch.setenv("PATH", fake_tools(root / "bin", ("lsblk", "udisksctl")))
    return CardEnvironment(env, card)


def rename_on_card(card_env: CardEnvironment, old: str, new: str) -> None:
    """Rename a card directory and its manifest entries, as an older sync made them."""
    store = ManifestStore(card_env.card, CARD_UUID)
    _ = store.load()
    _ = (card_env.card / old).rename(card_env.card / new)
    for path, entry in list(store.files.items()):
        if PurePosixPath(path).is_relative_to(old):
            moved = str(new / PurePosixPath(path).relative_to(old))
            store.append(Restamped(path=moved, entry=entry), fsync=False)
            store.append(Deleted(path=path), fsync=False)
    store.compact()
