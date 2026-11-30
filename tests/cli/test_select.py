from typing import TYPE_CHECKING

import pytest

from pura_manager.runtime.errors import ExitCode

if TYPE_CHECKING:
    from tests.cli.harness import Environment


def test_add_prints_matches_and_totals(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    result = environment.run(capsys, "select", "add", "--artist", "Steve Reich")
    assert (result.code, result.out.splitlines()) == (
        ExitCode.OK,
        [
            "Steve Reich - Drumming (1971)  2 tracks  25 bytes",
            "Steve Reich - Music for 18 Musicians (1978)  1 track  12 bytes",
            "rule: 2 albums, 3 tracks, 37 bytes",
            "selection: 2 albums, 3 tracks, 37 bytes",
            "added rule: --artist 'Steve Reich'",
        ],
    )


def test_exclude_and_list(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = environment.run(capsys, "select", "add", "--artist", "Steve Reich")
    _ = environment.run(capsys, "select", "add", "--query", "genres:Experimental")
    excluded = environment.run(
        capsys, "select", "add", "--album", "Drumming", "--exclude"
    )
    listed = environment.run(capsys, "select", "list")
    assert (excluded.out.splitlines()[-2], listed.out.splitlines()) == (
        "selection: 2 albums, 2 tracks, 28 bytes",
        [
            "--artist 'Steve Reich'",
            "  Steve Reich - Drumming (1971)  2 tracks  25 bytes",
            "  Steve Reich - Music for 18 Musicians (1978)  1 track  12 bytes",
            "  rule: 2 albums, 3 tracks, 37 bytes",
            "--query genres:Experimental",
            "  Lucrecia Dalt - Anticlines (2018)  1 track  16 bytes",
            "  rule: 1 album, 1 track, 16 bytes",
            "--exclude --album Drumming",
            "  Steve Reich - Drumming (1971)  2 tracks  25 bytes",
            "  rule: 1 album, 2 tracks, 25 bytes",
            "selection: 2 albums, 2 tracks, 28 bytes",
        ],
    )


def test_remove_prints_the_new_totals(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    _ = environment.run(capsys, "select", "add", "--artist", "Steve Reich")
    _ = environment.run(
        capsys,
        "select",
        "add",
        "--path",
        str(environment.beets.music / "Lucrecia Dalt"),
    )
    result = environment.run(capsys, "select", "remove", "--artist", "Steve Reich")
    assert result.out.splitlines()[-2:] == [
        "selection: 1 album, 1 track, 16 bytes",
        "removed rule: --artist 'Steve Reich'",
    ]


@pytest.mark.parametrize("artist", ["Nobody", "steve reich"])
def test_rule_matching_no_album_is_refused(
    environment: Environment, capsys: pytest.CaptureFixture[str], artist: str
) -> None:
    result = environment.run(capsys, "select", "add", "--artist", artist)
    assert (result.code, environment.dirs.rules_file.exists()) == (
        ExitCode.FAILURE,
        False,
    )


def test_list_marks_a_rule_without_albums(
    environment: Environment, capsys: pytest.CaptureFixture[str]
) -> None:
    environment.dirs.rules_file.parent.mkdir(parents=True)
    _ = environment.dirs.rules_file.write_text(
        'schema = 1\n[[rule]]\nkind = "artist"\nartist = "Gone"\n'
    )
    result = environment.run(capsys, "select", "list")
    assert result.out.splitlines()[:2] == ["--artist Gone", "  (matches no album)"]
