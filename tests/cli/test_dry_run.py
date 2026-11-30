from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.testing import FLOCK_HOLDER, hold_lock

from pura_manager.cli.commands.prune import prune_unmanaged
from pura_manager.cli.commands.sync import sync
from pura_manager.cli.exit_codes import ExitCode
from tests.card_snapshot import snapshot
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from collections.abc import Callable

    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment
    from tests.cli.harness import Environment


@pytest.mark.parametrize(
    ("arguments", "last_line"),
    [
        pytest.param(
            ("select", "add", "--album", "Anticlines", "--dry-run"),
            "would add rule: --album Anticlines",
            id="select-add",
        ),
        pytest.param(
            ("select", "remove", "--artist", "Steve Reich", "--dry-run"),
            "would remove rule: --artist 'Steve Reich'",
            id="select-remove",
        ),
    ],
)
def test_no_write(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
    last_line: str,
) -> None:
    _ = environment.run(capsys, "select", "add", "--artist", "Steve Reich")
    before = environment.dirs.rules_file.read_bytes()
    result = environment.run(capsys, *arguments)
    assert (
        result.code,
        result.out.splitlines()[-1],
        environment.dirs.rules_file.read_bytes(),
    ) == (ExitCode.OK, last_line, before)


def _sync_dry_run(ctx: AppContext) -> object:
    return sync(dry_run=True, ctx=ctx)


def _prune_dry_run(ctx: AppContext) -> object:
    return prune_unmanaged(dry_run=True, ctx=ctx)


@pytest.mark.parametrize(
    "command",
    [
        pytest.param(_sync_dry_run, id="sync"),
        pytest.param(_prune_dry_run, id="prune-unmanaged"),
    ],
)
def test_card_unchanged(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    command: Callable[[AppContext], object],
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = (card_env.card / "loose.txt").write_bytes(b"mine")
    before = snapshot(card_env.card)
    holder = hold_lock(
        FLOCK_HOLDER,
        card_env.env.dirs.card_lock(CARD_UUID),
        "exclusive",
        card_env.env.root,
    )
    try:
        result = card_env.run(command)
    finally:
        _ = holder.release()
    assert (result.code, snapshot(card_env.card)) == (ExitCode.OK, before)


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def _prune(ctx: AppContext) -> object:
    return prune_unmanaged(ctx=ctx)


@pytest.mark.parametrize(
    "command",
    [pytest.param(_sync, id="sync"), pytest.param(_prune, id="prune-unmanaged")],
)
def test_declined_prompt(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    command: Callable[[AppContext], object],
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    _ = (card_env.card / "loose.txt").write_bytes(b"mine")
    before = snapshot(card_env.card)
    result = card_env.run(command, card_env.context(answer=False))
    assert (result.code, snapshot(card_env.card)) == (ExitCode.FAILURE, before)
