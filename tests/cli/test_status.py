from typing import TYPE_CHECKING

from pura_manager.cli.commands.status import status
from pura_manager.cli.commands.sync import sync
from pura_manager.runtime.errors import ExitCode
from tests.cli.card_harness import make_card_environment

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from tests.cli.card_harness import CardEnvironment


def test_counts(card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = card_env.run(lambda ctx: sync(ctx=ctx))
    card_env.select(capsys, "--album", "Anticlines")
    card_env.select(capsys, "--album", "Music for 18 Musicians", "--exclude")
    _ = (card_env.card / "loose.txt").write_bytes(b"x")
    (card_env.card / "Music/Steve Reich/Drumming (1971)/01 Part I.flac").unlink()
    result = card_env.run(lambda ctx: status(ctx=ctx))
    lines = result.out.splitlines()
    assert (result.code, lines[0], lines[1].split(", "), lines[2:6]) == (
        ExitCode.OK,
        "adds: 2",
        [
            "updates: source 0",
            "transform 0",
            "genre 0",
            "content 1",
            "missing on card 1",
            "size drift 0",
        ],
        [
            "restamps: 0",
            "deletes: 1",
            "unmanaged files: 1",
            "findings: conflict 0, name 0, collision 0, unresolvable 0, playlist 0",
        ],
    )


def test_blocking_finding_exits_1(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    occupied = card_env.card / "Music/Steve Reich/Drumming (1971)/01 Part I.flac"
    occupied.parent.mkdir(parents=True)
    _ = occupied.write_bytes(b"theirs")
    result = card_env.run(lambda ctx: status(ctx=ctx))
    assert (result.code, result.out.splitlines()[-1].startswith("error: conflict")) == (
        ExitCode.FAILURE,
        True,
    )


def test_managed_file_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    card_env = make_card_environment(tmp_path, monkeypatch, "managed_file_warning = 4")
    card_env.select(capsys, "--artist", "Steve Reich")
    result = card_env.run(lambda ctx: status(ctx=ctx))
    assert "warning: 5 managed files exceed 4" in result.out.splitlines()
