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
    "arguments",
    [
        pytest.param(("select", "add", "--artist", "Steve Reich"), id="select-add"),
        pytest.param(
            ("select", "remove", "--artist", "Steve Reich"), id="select-remove"
        ),
    ],
)
def test_lock_held(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
) -> None:
    lock_file = environment.dirs.card_lock(CARD_UUID)
    holder = hold_lock(FLOCK_HOLDER, lock_file, "exclusive", environment.root)
    try:
        result = environment.run(capsys, *arguments)
    finally:
        _ = holder.release()
    assert (result.code, environment.dirs.rules_file.exists()) == (
        ExitCode.FAILURE,
        False,
    )


def _sync(ctx: AppContext) -> object:
    return sync(ctx=ctx)


def _prune(ctx: AppContext) -> object:
    return prune_unmanaged(ctx=ctx)


@pytest.mark.parametrize(
    "command",
    [pytest.param(_sync, id="sync"), pytest.param(_prune, id="prune-unmanaged")],
)
def test_card_lock_held(
    card_env: CardEnvironment,
    capsys: pytest.CaptureFixture[str],
    command: Callable[[AppContext], object],
) -> None:
    card_env.select(capsys, "--artist", "Steve Reich")
    lock_file = card_env.env.dirs.card_lock(CARD_UUID)
    holder = hold_lock(FLOCK_HOLDER, lock_file, "exclusive", card_env.env.root)
    try:
        result = card_env.run(command)
    finally:
        _ = holder.release()
    assert (result.code, snapshot(card_env.card)) == (ExitCode.FAILURE, {})
