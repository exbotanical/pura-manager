import shlex
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pura_manager.cli.commands import playlist as playlist_command
from pura_manager.cli.exit_codes import ExitCode
from tests.beets_fixture import AlbumSpec, TrackSpec
from tests.cli.harness import make_environment

if TYPE_CHECKING:
    from tests.cli.harness import Environment


@pytest.mark.parametrize(
    "arguments",
    [
        ("select", "add", "--bogus"),
        ("select", "add"),
        ("select", "add", "--artist", "A", "--path", "/music"),
        ("--bogus", "select", "list"),
        ("nonexistent",),
    ],
)
def test_usage_errors_exit_2(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
) -> None:
    assert environment.run(capsys, *arguments).code == ExitCode.USAGE


def test_invalid_config_exits_2(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = environment.config.write_text("[card]\nuuid = 'lower-case'\n")
    assert environment.run(capsys, "select", "list").code == ExitCode.USAGE


def _fail_unexpectedly(*_: object) -> None:
    message = "no handler expects this"
    raise RuntimeError(message)


def test_an_unexpected_error_is_logged_with_its_traceback(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(playlist_command, "load_playlists", _fail_unexpectedly)
    result = environment.run(capsys, "playlist", "check")
    log_file = environment.dirs.log_file
    notice = f"unexpected RuntimeError; its traceback is in {log_file}"
    text = log_file.read_text()
    assert (
        result.code,
        "Traceback (most recent call last):" in text,
        "RuntimeError: no handler expects this" in text,
        "exit 1 after" in text,
        result.err.splitlines(),
    ) == (
        ExitCode.FAILURE,
        True,
        True,
        True,
        [f"pura-manager: {notice}"],
    )


# Folder names that start with, or contain, JSON brackets; "Album" is the control.
FOLDER_NAMES = [
    "Album",
    "{Artist} - Album",
    "[2001] Album",
    "{}",
    "[]",
    '{"a": 1}',
    "a {b} c",
]
WRITTEN_AS = pytest.mark.parametrize(
    "absolute", [False, True], ids=["relative", "absolute"]
)


def _argument(path: Path, working_directory: Path, *, absolute: bool) -> str:
    return str(path if absolute else path.relative_to(working_directory))


@WRITTEN_AS
@pytest.mark.parametrize("name", FOLDER_NAMES)
def test_config_is_read_from_the_folder_as_written(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    *,
    absolute: bool,
) -> None:
    monkeypatch.chdir(environment.root)
    folder = environment.root / name
    folder.mkdir()
    config = environment.config.rename(folder / environment.config.name)
    argument = _argument(config, environment.root, absolute=absolute)
    moved = replace(environment, config=Path(argument))
    assert moved.run(capsys, "select", "list").code == ExitCode.OK


@WRITTEN_AS
@pytest.mark.parametrize("name", FOLDER_NAMES)
def test_select_takes_the_path_as_written(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    *,
    absolute: bool,
) -> None:
    album = AlbumSpec("Artist", "Album", f"{name}/Album", (TrackSpec("Track", 1),))
    environment = make_environment(tmp_path, monkeypatch, albums=(album,))
    music = environment.beets.music
    monkeypatch.chdir(music)
    argument = _argument(music / name, music, absolute=absolute)
    added = environment.run(capsys, "select", "add", "--path", argument)
    removed = environment.run(capsys, "select", "remove", "--path", argument)
    rule = shlex.join(["--path", str(music / name)])
    assert (
        added.code,
        added.out.splitlines()[-1],
        removed.code,
        removed.out.splitlines()[-1],
    ) == (ExitCode.OK, f"added rule: {rule}", ExitCode.OK, f"removed rule: {rule}")


@WRITTEN_AS
@pytest.mark.parametrize("name", FOLDER_NAMES)
def test_playlist_check_reads_the_file_as_written(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    *,
    absolute: bool,
) -> None:
    monkeypatch.chdir(environment.root)
    folder = environment.root / name
    folder.mkdir()
    playlist = folder / "missing.toml"
    track = '[[track]]\nartist = "Nobody"\ntitle = "Nothing"\n'
    _ = playlist.write_text(f'name = "Missing"\n{track}')
    argument = _argument(playlist, environment.root, absolute=absolute)
    result = environment.run(capsys, "playlist", "check", argument)
    assert (result.code, result.out.splitlines()) == (
        ExitCode.FAILURE,
        [f"{argument}: track 1: no item matches artist Nobody title Nothing"],
    )
