from typing import TYPE_CHECKING

import pytest
from music_manager_runtime.testing import RecordedRunner, Recording, fake_tools

from pura_manager.cli.commands.eject import eject
from pura_manager.cli.commands.status import status
from pura_manager.cli.exit_codes import ExitCode
from tests.cli.card_harness import lsblk_recording
from tests.fakes import VERSION_RECORDINGS

if TYPE_CHECKING:
    from tests.cli.card_harness import CardEnvironment
    from tests.cli.harness import Environment

OLD_UDISKS = (
    ("*/udisksctl", "info", "-p", "Manager"),
    Recording(stdout=b"    Version:                    2.1.2\n"),
)


def test_a_card_command_refuses_without_lsblk(
    card_env: CardEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", fake_tools(card_env.env.root / "empty", ()))
    result = card_env.run(lambda ctx: status(ctx=ctx))
    assert (result.code, result.err) == (
        ExitCode.FAILURE,
        "pura-manager: lsblk: not installed\n",
    )


def test_eject_refuses_an_unsupported_udisksctl(card_env: CardEnvironment) -> None:
    ctx = card_env.context()
    ctx.runner = RecordedRunner(
        [OLD_UDISKS, *VERSION_RECORDINGS, lsblk_recording(card_env.card)]
    )
    result = card_env.run(lambda context: eject(ctx=context), ctx)
    assert (result.code, result.err) == (
        ExitCode.FAILURE,
        "pura-manager: udisksctl: version 2.1.2 is outside >=2.1.3\n",
    )


@pytest.mark.parametrize("command", [("select", "list"), ("playlist", "list")])
def test_library_commands_run_no_external_program(
    environment: Environment,
    capsys: pytest.CaptureFixture[str],
    command: tuple[str, ...],
) -> None:
    assert environment.run(capsys, *command).code == ExitCode.OK
