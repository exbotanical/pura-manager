import os
from typing import TYPE_CHECKING

from pura_manager.cli.commands.prune import prune_unmanaged
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.exit_codes import ExitCode
from tests.card_snapshot import snapshot

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment

UNMANAGED = ("Music/Other/song.mp3", "loose.txt")
PROTECTED = ("System Volume Information/IndexerVolumeGuid", ".Trash-1000/files/x")


def _prune(ctx: AppContext) -> object:
    return prune_unmanaged(ctx=ctx)


def _prune_dry_run(ctx: AppContext) -> object:
    return prune_unmanaged(dry_run=True, ctx=ctx)


def _card(card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]) -> None:
    card_env.select(capsys, "--album", "Anticlines")
    assert card_env.run(lambda ctx: sync(ctx=ctx)).code == ExitCode.OK
    for name in (*UNMANAGED, *PROTECTED):
        path = card_env.card / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_bytes(b"12345")


def _files(card_env: CardEnvironment) -> list[str]:
    return sorted(
        str(path.relative_to(card_env.card))
        for path in card_env.card.rglob("*")
        if path.is_file() and ".pura-manager" not in path.parts
    )


def test_lists_unmanaged_only(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _card(card_env, capsys)
    managed = [
        name for name in _files(card_env) if name not in (*UNMANAGED, *PROTECTED)
    ]
    result = card_env.run(_prune)
    assert (result.code, result.out.splitlines(), _files(card_env)) == (
        ExitCode.OK,
        [
            "loose.txt  5 bytes",
            "Music/Other/song.mp3  5 bytes",
            "unmanaged: 2 files, 10 bytes",
            "deleted 2 files",
        ],
        sorted([*managed, *PROTECTED]),
    )


def test_emptied_directories_removed(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _card(card_env, capsys)
    _ = card_env.run(_prune)
    assert (card_env.card / "Music/Other").exists() is False


def test_protect_globs(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _card(card_env, capsys)
    result = card_env.run(_prune_dry_run)
    assert not any(name in result.out for name in PROTECTED)


def test_declined_deletes_nothing(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _card(card_env, capsys)
    before = snapshot(card_env.card)
    result = card_env.run(_prune, card_env.context(answer=False))
    assert (result.code, result.out.splitlines()[-1], snapshot(card_env.card)) == (
        ExitCode.FAILURE,
        "nothing deleted",
        before,
    )


def test_dry_run(card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]) -> None:
    _card(card_env, capsys)
    before = snapshot(card_env.card)
    result = card_env.run(_prune_dry_run)
    assert (result.code, snapshot(card_env.card)) == (ExitCode.OK, before)


def test_unresolvable_listed_not_deleted(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    _card(card_env, capsys)
    (card_env.card / "_explaylist_data/Playlist1.m3u").parent.mkdir(exist_ok=True)
    _ = (card_env.card / "_explaylist_data/Playlist1.m3u").write_bytes(b"A:\\x\r\n")

    def lstat(path: Path) -> os.stat_result:
        if path.name == "Playlist1.m3u":
            raise FileNotFoundError(path)
        return os.lstat(path)

    ctx = card_env.context()
    ctx.lstat = lstat
    result = card_env.run(_prune_dry_run, ctx)
    advice = "run sudo fsck.exfat -y /dev/sda1 on the unmounted card"
    assert result.out.splitlines()[-1] == (
        f"_explaylist_data/Playlist1.m3u (cannot delete; {advice})"
    )
