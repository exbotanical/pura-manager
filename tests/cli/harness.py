import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.testing import fake_tools

from pura_manager.cli.main import main
from pura_manager.dirs import APP_NAME, PuraManagerDirs
from tests.beets_fixture import AlbumSpec, BeetsDatabase, TrackSpec, build_library

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

CARD_UUID = "9C33-6BBD"
ALBUMS = (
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
        (TrackSpec("Pulses", 1),),
        year=1978,
        genres=("American Minimalism",),
    ),
    AlbumSpec(
        "Lucrecia Dalt",
        "Anticlines",
        "Lucrecia Dalt/Anticlines (2018)",
        (TrackSpec("Helio Tanz", 10),),
        year=2018,
        genres=("Experimental",),
    ),
)


@dataclass(frozen=True, slots=True)
class Result:
    code: object
    out: str
    err: str


@dataclass(frozen=True, slots=True)
class Environment:
    """A beets library, XDG directories, and a config file, all under tmp_path."""

    root: Path
    beets: BeetsDatabase
    config: Path
    dirs: PuraManagerDirs

    def run(self, capsys: pytest.CaptureFixture[str], *arguments: str) -> Result:
        _ = capsys.readouterr()
        with pytest.raises(SystemExit) as raised:
            main(["--config", str(self.config), *arguments])
        captured = capsys.readouterr()
        return Result(raised.value.code, captured.out, captured.err)


def make_environment(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *extra: str,
    albums: Sequence[AlbumSpec] = ALBUMS,
    real_audio: bool = False,
) -> Environment:
    for variable in (
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_CACHE_HOME",
        "XDG_STATE_HOME",
    ):
        monkeypatch.setenv(variable, str(root / variable.lower()))
    # No external program is on PATH unless a test provides it.
    monkeypatch.setenv("PATH", fake_tools(root / "no-tools", ()))
    beets = build_library(
        root / "beets", albums, write_files=True, real_audio=real_audio
    )
    config = root / "config.toml"
    lines = [
        "[library]",
        f'database = "{beets.database}"',
        f'directory = "{beets.music}"',
        f'manager_lock = "{root / "beets-manager/mutate.lock"}"',
        "[card]",
        f'uuid = "{CARD_UUID}"',
        *extra,
        "[resources]",
        f"nice = {os.getpriority(os.PRIO_PROCESS, 0)}",
        'io_class = "none"',
    ]
    _ = config.write_text("\n".join(lines) + "\n")
    return Environment(root, beets, config, PuraManagerDirs.for_app(APP_NAME))
