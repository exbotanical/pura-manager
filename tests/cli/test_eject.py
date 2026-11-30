from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.testing import FLOCK_HOLDER, hold_lock

from pura_manager.cli.commands.eject import eject
from pura_manager.cli.exit_codes import ExitCode
from tests.cli.harness import CARD_UUID

if TYPE_CHECKING:
    from pura_manager.cli.context import AppContext
    from tests.cli.card_harness import CardEnvironment


def _eject(ctx: AppContext) -> object:
    return eject(ctx=ctx)


def test_lock_held_refused(card_env: CardEnvironment) -> None:
    lock = card_env.env.dirs.card_lock(CARD_UUID)
    holder = hold_lock(FLOCK_HOLDER, lock, "exclusive", card_env.env.root)
    try:
        result = card_env.run(_eject)
    finally:
        _ = holder.release()
    assert result.code == ExitCode.FAILURE


@pytest.mark.parametrize(
    ("code", "expected"), [(0, ExitCode.OK), (1, ExitCode.FAILURE)]
)
def test_exit_code_follows_unmount(
    card_env: CardEnvironment, code: int, expected: ExitCode
) -> None:
    ctx = card_env.context()
    ctx.runner = card_env.runner_with(
        (("*/udisksctl", "unmount", "-b", "/dev/sda1"), code),
        (("*/udisksctl", "power-off", "-b", "/dev/sda"), 0),
    )
    ctx.read_stat = lambda _: "0 0 0 0 0 0 0 0 0 0 0\n"
    assert card_env.run(_eject, ctx).code == expected
