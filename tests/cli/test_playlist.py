from typing import TYPE_CHECKING

from pura_manager.cli.exit_codes import ExitCode

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.cli.harness import Environment

LATE_NIGHT = """name = "Late Night"

[[track]]
artist = "Lucrecia Dalt"
title = "Helio Tanz"

[[track]]
artist = "Steve Reich"
title = "Nothing"

[[track]]
query = "artist:Steve"
"""
GOOD = 'name = "Good"\n[[track]]\nquery = "title:Pulses"\n'


def _write(environment: Environment, **files: str) -> Path:
    directory = environment.dirs.playlists_dir
    directory.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        _ = (directory / f"{name}.toml").write_text(text)
    return directory


def test_check_reports_zero_and_several(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = _write(environment, late=LATE_NIGHT, good=GOOD)
    result = environment.run(capsys, "playlist", "check")
    late = directory / "late.toml"
    drumming = environment.beets.music / "music_archive/Steve Reich/Drumming (1971)"
    pulses = environment.beets.music / "Steve Reich/Music for 18 Musicians (1978)/01"
    assert (result.code, result.out.splitlines()) == (
        ExitCode.FAILURE,
        [
            f"{late}: track 2: no item matches artist 'Steve Reich' title Nothing",
            f"{late}: track 3: 3 items match query artist:Steve",
            f"  Steve Reich - Drumming - Part I ({drumming}/01 Part I.flac)",
            f"  Steve Reich - Drumming - Part II ({drumming}/02 Part II.flac)",
            f"  Steve Reich - Music for 18 Musicians - Pulses ({pulses} Pulses.flac)",
        ],
    )


def test_check_of_named_valid_file_exits_0(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = _write(environment, late=LATE_NIGHT, good=GOOD)
    result = environment.run(capsys, "playlist", "check", str(directory / "good.toml"))
    assert (result.code, result.out) == (ExitCode.OK, "")


def test_list_status(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = _write(environment, late=LATE_NIGHT, good=GOOD, bad='name = "Bad"\n')
    result = environment.run(capsys, "playlist", "list")
    assert result.out.splitlines() == [
        f"bad  {directory / 'bad.toml'}  invalid: track: Field required",
        f"Good  {directory / 'good.toml'}  1 track  1 resolved  ok",
        f"Late Night  {directory / 'late.toml'}  3 tracks  1 resolved  2 unresolved",
    ]


def test_check_reports_a_file_that_is_not_utf_8(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = environment.dirs.playlists_dir
    directory.mkdir(parents=True)
    latin_1 = directory / "latin-1.toml"
    _ = latin_1.write_bytes('name = "Café"\n'.encode("latin-1"))
    result = environment.run(capsys, "playlist", "check")
    assert (result.code, result.out.splitlines()) == (
        ExitCode.FAILURE,
        [f"{latin_1}: invalid: not UTF-8 text: invalid continuation byte at byte 11"],
    )


def test_duplicate_names_exit_1(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = _write(environment, one=GOOD, two=GOOD)
    assert environment.run(capsys, "playlist", "list").code == ExitCode.FAILURE
