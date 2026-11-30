import errno
import logging
from io import StringIO
from typing import TYPE_CHECKING

from music_manager_runtime.progress import ProgressState

from pura_manager.cli.commands.sync import sync
from pura_manager.cli.context import AppContext
from pura_manager.cli.exit_codes import ExitCode
from pura_manager.cli.render import safe_to_eject
from tests.card_snapshot import snapshot

if TYPE_CHECKING:
    import pytest

    from tests.cli.card_harness import CardEnvironment


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def test_deletes_precede_writes(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    card_env.select(capsys, "--album", "Drumming")
    _ = card_env.run(_sync)
    card_env.select(capsys, "--album", "Drumming", "--exclude")
    card_env.select(capsys, "--album", "Anticlines")
    caplog.set_level(logging.INFO, logger="pura_manager.card.writer")
    caplog.clear()
    _ = card_env.run(_sync)
    actions = [
        record.getMessage().split(" ", 1)[0]
        for record in caplog.records
        if record.name == "pura_manager.card.writer"
        and record.getMessage().startswith(("deleted", "wrote"))
    ]
    first_write = actions.index("wrote")
    assert (actions[:first_write], set(actions[first_write:])) == (
        ["deleted"] * 4,
        {"wrote"},
    )


def test_safe_line_after_syncfs(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--album", "Anticlines")
    seen: list[str] = []
    ctx = card_env.context()

    def record(_descriptor: int) -> None:
        stream = ctx.output.file
        seen.append(stream.getvalue() if isinstance(stream, StringIO) else "")

    ctx.syncfs = record
    result = card_env.run(_sync, ctx)
    safe = safe_to_eject(card_env.card)
    assert (result.out.splitlines()[-1], len(seen), safe in seen[0]) == (
        safe,
        1,
        False,
    )


def test_syncfs_error_exits_1_without_safe_line(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--album", "Anticlines")

    def failing(_descriptor: int) -> None:
        raise OSError(errno.EIO, "I/O error")

    result = card_env.run(_sync, card_env.context(sync_filesystem=failing))
    assert (result.code, safe_to_eject(card_env.card) in result.out) == (
        ExitCode.FAILURE,
        False,
    )


def test_declined_writes_nothing(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    result = card_env.run(_sync, card_env.context(answer=False))
    assert (result.code, result.out.splitlines()[-1], snapshot(card_env.card)) == (
        ExitCode.FAILURE,
        "nothing written",
        {},
    )


def test_conflict_writes_nothing(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    occupied_name = "Music/Steve Reich/Drumming (1971)/02 Part II.flac"
    occupied = card_env.card / occupied_name
    detail = f"the card has untracked file {occupied_name}"
    occupied.parent.mkdir(parents=True)
    _ = occupied.write_bytes(b"theirs")
    before = snapshot(card_env.card)
    result = card_env.run(_sync)
    assert (result.code, result.out.splitlines(), snapshot(card_env.card)) == (
        ExitCode.FAILURE,
        [f"error: conflict: {occupied_name}: {detail}"],
        before,
    )


def test_up_to_date_card_asks_nothing(
    card_env: CardEnvironment, capsys: pytest.CaptureFixture[str]
) -> None:
    card_env.select(capsys, "--album", "Anticlines")
    _ = card_env.run(_sync)
    result = card_env.run(_sync, card_env.context(answer=False))
    assert (result.code, result.out.splitlines()[-1]) == (
        ExitCode.OK,
        "the card is up to date",
    )


def test_written_bytes_equal_the_planned_total(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    card_env.select(capsys, "--album", "Anticlines")
    state = ProgressState()

    def progress(_ctx: AppContext) -> ProgressState:
        return state

    monkeypatch.setattr(AppContext, "progress", progress)
    result = card_env.run(_sync)
    after = state.snapshot()
    assert (result.code, after.bytes_done, after.files_done) == (
        ExitCode.OK,
        after.bytes_total,
        after.files_total,
    )
